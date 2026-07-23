# 01 — Codebase Inventory

> Legend: **[V]** verified by reading source · **[A]** assumption/inference · Reusability = High / Med / Low for the proposed PHI/PII utility.

## 0. Critical framing — this workspace holds TWO unrelated projects

The folder name "DataProfiler" is misleading. There are **two separate codebases** stacked in one directory, with independent git history, docs, CI, and licensing:

| # | Root path | Project | What it is | Uses the other? |
|---|---|---|---|---|
| **A** | `dataprofiler/`, `examples/`, `_docs/`, root `.github/` | **Capital One DataProfiler** (Apache-2.0, PyPI) | Python **ML library** for data profiling + **sensitive-data (PII/NPI) entity labeling** (pandas + TensorFlow/Keras) | — |
| **B** | `data-profiler-main/` | **VQ8 Data Profiler** (VisiQuate) | **FastAPI + React web app** profiling large pipe-delimited CSV/TXT files; healthcare-oriented; hand-rolled profiling | **No** — does **not** import the Capital One library **[V]** |

**Neither project uses Microsoft Fabric, Azure, Databricks, Synapse, Snowflake, or PySpark.** A repo-wide grep found zero Spark/Fabric footprint; the only "azure" hits are two generic doc bullets **[V]**. The stack is pure single-node Python (pandas/numpy, TF/Keras) + FastAPI + React. **This directly contradicts the master-prompt premise of an "existing Fabric/PySpark enterprise framework."** All Fabric/PySpark targeting in the design docs is therefore **net-new build** on top of a pandas library, not an extension of existing Spark code.

## 1. Repo-wide statistics [V]

- 229 `.py`, 71 `.md`, 54 `.csv`, 45 `.txt`, 40 `.json`, 17 `.ipynb`, 12 `.tsx`, 6 `.ts`, plus fixtures (parquet/avro/json).
- Project A tests: ~90 files / 973 `test_` fns. Project B tests: ~52 files / 938 `test_` fns (api + tests, no frontend tests).
- CI: Project A → `test-package.yml` (pytest, cov≥80%), `publish-package.yml` (PyPI), `publish-docs.yml`. Project B → `ci.yml` (self-hosted, py3.10–3.12, cov≥85%, Bandit/pip-audit/Semgrep/Trivy, Docker→ghcr.io).

---

## 2. Project A — Capital One DataProfiler inventory

### 2.1 Core / package plumbing
| File/module | Purpose | Main units | Inputs | Outputs | Deps | Exec | Reuse | PHI/PII relevance | Risks |
|---|---|---|---|---|---|---|---|---|---|
| `dataprofiler/__init__.py` | Public API wiring; `set_seed`; `load_plugins()` at import **[V]** | `Data, Profiler, DataLabeler, Validator, graphs` | — | — | all subpkgs | library | High | Entry point for utility | Import-time plugin exec |
| `settings.py` | Entire config store = one global `_seed` **[V]** | `_seed` | — | — | — | lib | Low | — | No real config system |
| `dp_logging.py` | Library logger (`"DataProfiler"`, INFO, stdout) **[V]** | `get_logger`, `set_verbosity`, `get_child_logger` | — | logs | stdlib | lib | Med | No raw-value logging found | Global logger only |
| `rng_utils.py` | Deterministic RNG from `_seed`/`DATAPROFILER_SEED` **[V]** | `get_random_number_generator` | seed | `np.random.Generator` | numpy | lib | Med | Deterministic sampling | Only CSV path uses it (see gaps) |
| `plugins/` | Registration mechanism; execs every `.py` under dir; **no plugins shipped** **[V]** | `load_plugins`, `plugin_decorator`, `plugins_dict` | — | registry | stdlib | lib | Med | Extension hook for detectors | Dynamic code exec at import |

### 2.2 `data_readers/` — ingestion & sampling
| File | Purpose | Main units | Formats/sources | Sampling | Deps | Reuse | Notes |
|---|---|---|---|---|---|---|---|
| `data.py` | `Data(...)` **factory**, auto-detects type **[V]** | `Data` (`__new__`) | order: JSON→Graph→CSV→Parquet→AVRO→Text | — | — | **High** | Also handles URL/S3 |
| `csv_data.py` | CSV reader (heaviest); delimiter/header guessing **[V]** | `CSVData` | CSV/TXT | **reservoir (seeded)** via `sample_nrows` | pandas | **High** | Robust dialect detection |
| `json_data.py` | JSON reader; recursive flatten to dotted keys **[V]** | `JSONData` | JSON | — | pandas | High | Nested-schema extraction |
| `avro_data.py` | AVRO reader (subclass of JSON) **[V]** | `AVROData` | AVRO | — | fastavro | Med | — |
| `parquet_data.py` | Parquet reader **[V]** | `ParquetData` | Parquet | `random.sample` (**unseeded**) | pyarrow | **High** | Sampling non-deterministic |
| `text_data.py` | Unstructured catch-all (`is_match`=True) **[V]** | `TextData` | text | per-line | — | Med | Free-text path |
| `graph_data.py` | Attributed edge-list CSV → networkx **[V]** | `GraphData` | graph CSV | — | networkx | Low | Niche |
| `data_utils.py` | ~1050-line support lib: encoding detect, reservoir, S3Helper, url_to_bytes **[V]** | `S3Helper`, `detect_file_encoding`, `reservoir`, `read_csv_df` | — | Algorithm-L reservoir | chardet/charset-normalizer, boto3, requests | **High** | 1 GB URL cap; AWS env creds |
| `base_data.py` | Abstract `BaseData`; batch generator (`np.random.permutation`, **unseeded**) **[V]** | `BaseData` | — | batch iter | numpy | High | Attr-forwarding to underlying df |

**No SQL/JDBC/warehouse connector exists. Only remote sources are HTTP(S) and S3.** **[V]**

### 2.3 `profilers/` — statistical profiling
| File | Purpose | Key computed fields | Deps | Reuse | PHI/PII relevance |
|---|---|---|---|---|---|
| `profile_builder.py` | Top-level `Profiler`/`StructuredProfiler`/`UnstructuredProfiler` **[V]** | `global_stats` (column_count, row_count, null ratios, unique_row_ratio, duplicate_row_count, correlation_matrix, chi2_matrix, profile_schema); per-col `data_type`, `data_label`, `statistics` | numpy, pandas | **High** | Orchestrates labeler + stats per column |
| `numerical_column_stats.py` | `NumericStatsMixin` **[V]** | min, max, sum, mean, median, mode, MAD, variance, stddev, skewness, kurtosis, num_zeros, num_negatives, histogram, quantiles, psi | numpy, scipy | High | Type/stat consistency signals |
| `int_column_profile.py` / `float_column_profile.py` | `IntColumn` / `FloatColumn` (+precision) **[V]** | precision {min/max/mean/std} | numpy | High | Length/precision for IDs |
| `text_column_profile.py` | `TextColumn` — length stats + `vocab` **[V]** | vocab, length stats | numpy | High | Char composition |
| `categorical_column_profile.py` | `CategoricalColumn` **[V]** | is_match, unique_count, unique_ratio, categories, gini_impurity, unalikeability, categorical_count, chi2 | numpy, scipy | **High** | Cardinality/uniqueness signals |
| `datetime_column_profile.py` | `DateTimeColumn` **[V]** | min, max, detected formats | pandas | High | Date plausibility |
| `order_column_profile.py` | `OrderColumn` **[V]** | ascending/descending/random | numpy | Med | — |
| `data_labeler_column_profile.py` | **`DataLabelerColumn` — where NER meets profiler** **[V]** | `data_label`, `avg_predictions`, `data_label_representation` (normalized rank dist = **confidence**); voting: `top_k_voting`, `min_voting_prob`, `min_prob_differential` | numpy | **Very High** | Core PII confidence output |
| `column_profile_compilers.py` | Assemble per-col report `{data_type, statistics, data_label}` **[V]** | compilers | numpy | High | — |
| `profiler_options.py` | Granular enable/disable per inspector **[V]** | `DataLabelerOptions`, `HyperLogLogOptions`, `UniqueCountOptions`, `CategoricalOptions`, … | — | **High** | Metadata-first minimization hook |
| `unstructured_text_profile.py` | `TextProfiler` (vocab, words, entity counts) **[V]** | entity_counts/percentages | numpy | Med | Free-text PHI counts |
| `graph_profiler.py` | `GraphProfiler` **[V]** | graph metrics | scipy, numpy | Low | — |
| `json_encoder.py` / `json_decoder.py` | Serialize/reload profiles **[V]** | `ProfileEncoder` | numpy, pandas | High | Result persistence |

> **No Shannon entropy field exists in the profiler** (verified `grep entropy` empty). Gini impurity / unalikeability are the only "disorder" measures. Entropy is a **gap** for hash/token discrimination. **[V]**

### 2.4 `labelers/` — sensitive-data detection (the crown jewel)
| File | Purpose | Labels / mechanism | Deps | Reuse | Notes |
|---|---|---|---|---|---|
| `data_labelers.py` | `DataLabeler` factory; `StructuredDataLabeler`/`UnstructuredDataLabeler` **[V]** | loads `structured_model`/`unstructured_model` | pandas | **Very High** | Public labeler API |
| `base_data_labeler.py` | Orchestrates preprocessor→model→postprocessor **[V]** | `predict`, `save/load_to_disk` | numpy, pandas | High | — |
| `regex_model.py` | **Pure `re`+numpy** regex labeler (no ML) **[V]** | SSN, CREDIT_CARD, EMAIL, PHONE(NANP), IPV4/6, MAC, UUID, URL, BAN(10–18 digit), HASH_OR_KEY, ADDRESS(50-state+ZIP), DATETIME, FLOAT, INT, QUANTITY, ORDINAL, CITY | numpy | **Very High** | Runs without TF — ideal for lightweight/Spark path |
| `character_level_cnn_model.py` | **TF/Keras char-CNN NER** **[V]** | + PERSON, DRIVERS_LICENSE, US_STATE, DATE, TIME (per-char softmax) | tensorflow, keras | **High** | Heavy dep; needs GPU/CPU; ships `.keras` weights |
| `column_name_model.py` | **rapidfuzz** fuzzy column-name matcher (no ML) **[V]** | only `ssn/name/address`; thresholds 85/50; extend via `true/false_positive_dict` | rapidfuzz | **Very High** | Directly extend for Layer-1 detection |
| `data_processing.py` | Pre/postprocessors (char encode, entity spans) **[V]** | `CharPreprocessor`, `RegexPostProcessor`, `ColumnNameModelPostprocessor` | tensorflow (lazy) | High | — |
| `base_model.py` | Abstract `BaseModel`, auto-registration metaclass **[V]** | plugin-style model registry | — | High | Add new detector models here |
| `labeler_utils.py` / `classification_report_utils.py` | F1/FBeta metrics, sklearn reports **[V]** | eval metrics | tensorflow, scipy, sklearn | Med | Training-time only |
| `resources/labelers/*/` | Shipped model configs + `.keras` weights + label_mapping JSONs **[V]** | see §PHI/PII requirements | — | **High** | Tune here, not in code |

### 2.5 `validators/` & `reports/`
| File | Purpose | Main units | Reuse | Notes |
|---|---|---|---|---|
| `validators/base_validators.py` | Config-driven range/list "known-anomaly" index flagging (pandas/dask) **[V]** | `Validator`, `is_in_range`, `is_in_list` | Low–Med | **Not** schema/format validation; `base_data_processor` from prompt does **not** exist |
| `reports/graphs.py` | matplotlib/seaborn: histograms, missing-value matrix **[V]** | `plot_histograms`, `plot_missing_values_matrix` | Med | Text `.report()` lives in profilers, not here |
| `reports/utils.py` | `require_module` guard for optional viz deps **[V]** | decorator | Med | — |

### 2.6 `examples/` (17 notebooks) **[V]**
`labeler.ipynb`, `column_name_labeler.ipynb`, `add_new_model_to_data_labeler.ipynb`, `structured_profilers.ipynb`, `unstructured_profilers.ipynb`, `data_readers.ipynb`, `merge_profile_list.ipynb`, `graph_data_demo.ipynb`, `popmon_dp_loader_example.ipynb`, `examples/great_expectations/*` (5), `examples/regex_labeler_from_scratch/*`. **Reuse: High** as design references for the utility's notebooks.

---

## 3. Project B — VQ8 Data Profiler inventory

### 3.1 API (`data-profiler-main/api/`)
| File | Purpose | Main units | Inputs | Outputs | Reuse | Notes |
|---|---|---|---|---|---|---|
| `app.py` | FastAPI app; CORS; size/security middleware **[V]** | `limit_request_size` (10MB, **exempts uploads**), `add_security_headers`, `/healthz` | HTTP | JSON | Med | `/docs` always on; rate-limit = TODO only |
| `routers/runs.py` | The single router; full run lifecycle **[V]** | `create_run`, `upload_file`, chunked upload, `get_profile`, `get_candidate_keys`, `confirm_keys`, `metrics.csv`, `report.html` | file | run artifacts | **High** | `process_file` runs **inline** in request (sync, blocks) |
| `services/ingest.py` (963 L) | Encoding/CRLF/delimiter/quoting detection + parser **[V]** | `UTF8Validator`, `CRLFDetector`, `DelimiterDetector`, `QuotingDetector`, `CSVParser` | file | parsed rows | High | Overlaps Project A CSV reader |
| `services/types.py` (727) | Type inference **[V]** | `TypeInferrer` (numeric/money/date/code/alpha/varchar/mixed) | col values | types | Med | Full-file, no sampling |
| `services/profile.py` (1168) | Streaming stats **[V]** | `NumericProfiler`, `StringProfiler`, `DateProfiler`, `MoneyProfiler`, `CodeProfiler` (Welford, D'Agostino) | col values | stats | Med | Overlaps Project A profiler |
| `services/distincts.py` (642) | **Exact** distinct via SQLite spill **[V]** | `DistinctCounter` | col values | distinct counts | Med | Contrast: Project A uses HLL (approx) |
| `services/keys.py` (490) | Candidate keys + hash dup detection **[V]** | `CandidateKeyAnalyzer` | cols | keys, dup groups | Med | — |
| `services/quality_rules.py` (265) | **Home-grown PHI/PII regex flags** **[V]** | EMAIL, PHONE, SSN, ZIP5/+4, US_STATE, **NPI(Luhn)**, ICD10_DX/PCS, CPT; entropy; `phi_risk_flags`; 10% gate; `validate_npi_check_digit` | col values | flags | **High** | Healthcare regexes to harvest |
| `services/audit.py` (505) | PII-redacting audit log (hashes/counts only) **[V]** | `AuditLogger`, `AuditEventType` | events | audit entries | **High** | Good privacy pattern to reuse |
| `services/report.py` (902) | Self-contained HTML report **[V]** | `generate_html_report` | profile | HTML | Med | — |
| `services/pipeline.py` (617) | Orchestrator — **but router bypasses it** (dead-ish path) **[V]** | `ProfilePipeline` | — | — | Low | Duplication/tech debt |
| `models/run.py` | Pydantic v2 schemas **[V]** | `RunCreate`, `ProfileResponse`, `ColumnProfileResponse`, chunked-upload models | — | — | High | Output schema reference |
| `storage/workspace.py` | File-based run persistence (JSON per run dir) **[V]** | `WorkspaceManager`, `RunMetadata` | — | files | Med | No DB (sqlalchemy unused); path-traversal guard |
| `utils/security.py` | `sanitize_filename`, `safe_gzip_decompress` (10GB), `safe_pattern_match` (ReDoS), `sanitize_for_logging`, `sanitize_error_message` **[V]** | — | — | — | **High** | Good hardening primitives to reuse |

### 3.2 Frontend (`data-profiler-main/web/`) **[V]**
React 19 / TS 5.9 / Vite 7 / Tailwind 4. Components: `UploadForm`, `RunStatus`, `RunHistory`, `FileSummary`, `ErrorRollup`, `CandidateKeys`, `ColumnTable` (renders **PHI Risk Flags** red badge), `ColumnCard`, `Downloads`, `Toast`. Single hook `useToast`. **No frontend tests. No ML labeling in UI** — it renders API-supplied `phi_risk_flags` only. Reuse: **Med** (review portal reference).

### 3.3 Deployment / CI / security tooling **[V]**
`Dockerfile.api`/`Dockerfile.web` (non-root, healthchecks), `docker-compose.yml`/`.dev.yml`, `scripts/cleanup-old-runs.sh` + `init-data.sh`, `ci.yml` (self-hosted, Bandit/pip-audit/Semgrep/Trivy → ghcr.io). `SECURITY_AUDIT_RESULTS.md` (2025-11-13, GOOD-with-limitations; **Bandit failed to scan 51% of files incl. all core files**), `security-bandit.json`, `.secrets.baseline`. Dozens of QA status markdowns. Reuse: **High** as DevSecOps templates.

---

## 4. Verified vs assumed — summary

- **Verified:** all file paths, class/function names, label sets, regex entities, profiler fields, dependency lists, the absence of Spark/Fabric/SQL, the no-auth finding in Project B, and the no-cross-use between A and B.
- **Assumptions/inference:** notebook contents inferred partly from names; determinism gaps in Parquet/batch sampling inferred from `random`/`np.random` global usage; the "pipeline.py is dead path" inference (router re-implements the flow inline).
- **Not invented:** no Fabric/PySpark/warehouse capability was attributed to the codebase because none exists.
