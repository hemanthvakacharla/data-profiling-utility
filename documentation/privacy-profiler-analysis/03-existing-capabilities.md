# 03 — Existing Capabilities

> Business + technical view of what the workspace **actually does today**. Everything here is **[V]** verified unless marked **[A]**.

## 1. Overall purpose

- **Project A (Capital One DataProfiler):** a general-purpose Python library to *load any tabular/text data with one command, profile it (schema + rich statistics), and detect sensitive entities (PII/NPI) using pre-trained ML + regex models*. Distributed on PyPI; used as a building block in other pipelines/reports.
- **Project B (VQ8 Data Profiler):** an internal, Dockerized web app for *profiling large pipe-delimited CSV/TXT files with exact (non-approximate) metrics, candidate-key/duplicate detection, and lightweight healthcare PHI flagging*, exposed via FastAPI + a React UI. The `.env.example` explicitly states "PHI data expected."

## 2. Primary business use cases

| Use case | A | B |
|---|---|---|
| Ad-hoc data understanding / schema discovery | ✅ | ✅ |
| Sensitive-data (PII/NPI) detection via ML | ✅ | ❌ (regex flags only) |
| Healthcare PHI flagging (NPI/ICD/CPT) | ❌ | ✅ (regex) |
| Data-quality metrics (exact stats, dup detection) | ✅ (approx via HLL) | ✅ (exact via SQLite) |
| Candidate-key suggestion | ❌ | ✅ |
| Monitoring / drift (popmon integration) | ✅ (example) | ❌ |
| Great Expectations integration | ✅ (example) | ❌ |
| Web UI for non-coders | ❌ | ✅ |

## 3. Supported data sources & formats

| | Project A | Project B |
|---|---|---|
| **Sources** | local file, StringIO/BytesIO, in-memory (DataFrame/list/dict/nx.Graph), HTTP(S) URL (1 GB cap), **Amazon S3** (boto3) | HTTP upload (single-shot or chunked ≤10 GB) |
| **File formats** | CSV/TXT, JSON, Parquet, AVRO, plain text, attributed-edge-list CSV (graph) | pipe/comma/tab/semicolon-delimited CSV/TXT, `.gz` |
| **Table types** | any pandas-loadable tabular + unstructured text + graph | delimited flat files only |
| **SQL / warehouse / lakehouse** | **none** | **none** |
| **Spark / Fabric / Databricks** | **none** | **none** |

## 4. Existing profiling capabilities (Project A — the richer one)

Per-column (verified fields): `data_type`, `data_type_representation`, `null_count`, `null_ratio`, `sample_size`; numeric: min, max, sum, mean, median, mode, MAD, variance, stddev, skewness, kurtosis, num_zeros, num_negatives, histogram, quantiles, psi, precision; categorical: unique_count, unique_ratio, categories, gini_impurity, unalikeability, categorical_count, chi2; datetime: min, max, detected formats; text: vocab + length stats; order: ascending/descending/random. Global: column_count, row_count, row_has_null_ratio, row_is_null_ratio, unique_row_ratio, duplicate_row_count, correlation_matrix, chi2_matrix, profile_schema, times. **Missing: Shannon entropy.**

Project B computes overlapping stats via streaming (Welford variance, D'Agostino normality test), plus **exact distinct counts** (SQLite spill) and **hash-based exact duplicate detection** — capabilities A only approximates (HLL).

## 5. Existing sensitive-data / classification capabilities

### Project A — three detection engines (verified label sets)
- **Regex labeler** (`re`+numpy, no ML): `SSN, CREDIT_CARD, EMAIL_ADDRESS, PHONE_NUMBER, IPV4, IPV6, MAC_ADDRESS, UUID, URL, BAN, HASH_OR_KEY, ADDRESS, CITY, DATETIME, FLOAT, INTEGER, QUANTITY, ORDINAL`.
- **Char-level CNN NER** (TF/Keras, pre-trained `.keras`): the above **+ `PERSON, DRIVERS_LICENSE, US_STATE, DATE, TIME`**.
- **Column-name labeler** (rapidfuzz fuzzy): ships only `ssn, name, address` with 3 seed terms; **designed to be extended** via `true/false_positive_dict` + `label_mapping`.
- Output includes **per-label confidence** (`avg_predictions`, `data_label_representation`) and a **voting mechanism** (`top_k_voting`, `min_voting_prob`, `min_prob_differential`).

### Project B — home-grown regex PHI flags
`quality_rules.py`: `EMAIL, PHONE_US, SSN, ZIP5, ZIP+4, US_STATE, NPI (Luhn w/ 80840 prefix), ICD10_DX, ICD10_PCS, CPT`; emits `phi_risk_flags` (`potential_ssn/npi/email_pii/phone_pii`) only when a pattern exceeds **10% of non-null values**. Includes column entropy.

**Neither project provides:** healthcare PHI as ML entity types (MRN, member/subscriber ID, claim/encounter, diagnosis text, medication), a regulatory taxonomy, a privacy-risk score, cross-column quasi-identifier analysis, or a governance/review layer.

## 6. Metadata-driven behavior, rule engines, configuration

- **Project A:** behavior driven by `ProfilerOptions` (a rich, nested, per-inspector enable/disable tree) and the **resource JSONs** (`label_mapping.json`, `model_parameters.json`, regex patterns, fuzzy thresholds). There is **no external YAML/DB rules engine** — "rules" are the shipped model configs. Config store in code = a single `_seed` global.
- **Project B:** behavior driven by **env vars** and hard-coded regex constants in `quality_rules.py`. No externalized rule files.

**Verdict:** partial metadata-driven design (A's options tree + resource JSONs are a real, extensible surface), but **no versioned, externalized rule framework** exists.

## 7. Logging, auditing, exception handling

- **Project A:** central `dp_logging` logger; **no raw cell/row values logged** (verified — only counts/paths). Per-column try/except; optional-dep guards degrade gracefully. No audit trail of runs.
- **Project B:** `audit.py` `AuditLogger` stores **only hashes/counts/metadata, never cell values** (a genuinely good privacy pattern); `utils/security.py` provides `sanitize_for_logging` and production error sanitization. Global exception handler → generic 500. **Caveat:** column header names and filenames are logged/echoed.

## 8. Reporting / visualization

- **Project A:** `profile.report()` → structured JSON (compact/pretty); `reports/graphs.py` → matplotlib/seaborn histograms + missing-value matrix.
- **Project B:** JSON profile, CSV export (CSV-injection-sanitized), self-contained **HTML report**, and a **React dashboard** (file summary, error rollup, candidate keys, per-column profiles, PHI-risk badges).

## 9. Orchestration, deployment, environments

- **Orchestration:** none in either. No scheduler, DAG, queue, or checkpointing. Project B processes synchronously in-request.
- **Deployment:** A → PyPI wheel; B → Docker + docker-compose (non-root, healthchecks) → ghcr.io.
- **Environments:** A → seed/AWS env vars; B → `WORK_DIR`/`CORS_ORIGINS`/`MAX_UPLOAD_SIZE_GB` env; `.env.example`. No dev/test/prod isolation framework beyond env vars.

## 10. Test coverage & quality gates

- **Project A:** ~973 test functions across profilers/labelers/data_readers/validators/reports/plugins; CI enforces **≥80%** coverage; pre-commit (black/isort/flake8/mypy). Mature unit coverage.
- **Project B:** ~938 test functions (unit/integration/performance/security tiers, incl. `test_security.py`, large-file perf tests, e2e workflows); CI enforces **≥85%**; Bandit/pip-audit/Semgrep/Trivy. **Caveat:** Bandit failed to scan ~51% of files including all core service files (per `SECURITY_AUDIT_RESULTS.md`). **No frontend tests.**

## 11. Security controls (as-is)

| Control | A | B |
|---|---|---|
| No raw-value logging | ✅ | ✅ (hashes only) |
| Input sanitization (filename/path/ReDoS/gzip-bomb) | partial (URL SSL, 1GB cap) | ✅ (`utils/security.py`) |
| Authentication / authorization | n/a (library) | ❌ **none** |
| Rate limiting | n/a | ❌ (TODO) |
| Upload size cap | 1 GB (URL) | ⚠ chunked=10GB; single-shot=**uncapped in memory** |
| Secret management | AWS env creds only | env-driven, `.secrets.baseline` |
| Encryption / RBAC / row-level security on results | ❌ | ❌ |
| Container hardening | n/a | ✅ non-root, security headers |

## 12. Extensibility patterns (the reusable seams)

- **A:** `plugins/` registration; `BaseModel` auto-registration metaclass (drop-in new detector models); `ProfilerOptions` toggles; resource-JSON-driven regex/labels/thresholds; `add_new_model_to_data_labeler.ipynb` documents the extension path.
- **B:** modular `services/` (each detector/analyzer is a class); Pydantic response models; env config.

**Bottom line:** Project A is a **mature, well-tested, extensible PII/NPI detection + profiling library** with clean extension seams — the ideal reuse base. Project B contributes **healthcare regexes, exact-count analytics, a privacy-safe audit pattern, security-hardening primitives, and a UI/DevSecOps template**. What's missing across both is the entire **governance / scoring / regulatory / distributed-execution** layer the PHI/PII utility requires.
