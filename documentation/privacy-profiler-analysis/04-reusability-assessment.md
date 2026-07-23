# 04 — Reusability Assessment

> For each capability the PHI/PII utility needs: **reuse as-is / extend / refactor / do-not-reuse**, with the concrete source component and why. Source: verified inventory ([01](01-codebase-inventory.md)).

## 0. The central reuse decision

**Reuse Project A (`dataprofiler`) as the detection + profiling engine; do not rebuild it.** It already does the hard 80%: robust multi-format loading, rich column statistics, three complementary sensitive-data detectors (regex/CNN/column-name), per-label confidence, and clean extension seams. Project B contributes targeted assets (healthcare regexes, audit pattern, security primitives, DevSecOps templates). **Build net-new only the layers neither has: distributed execution (Fabric/PySpark), regulatory taxonomy, scoring, governance/review, and externalized versioned rules.**

The one caveat that shapes everything: Project A is **pandas + TF/Keras, single-node**. On Spark/Fabric it must run **per-partition inside `mapInPandas`/pandas-UDF**, or its lightweight regex/column-name detectors (pure `re`/rapidfuzz, no TF) must be **reimplemented as native Spark expressions**. See [07](07-proposed-solution-architecture.md).

## 1. Reuse matrix

| Capability needed | Best existing component | Verdict | What to reuse / change | Why |
|---|---|---|---|---|
| **Data-source connectivity** | A `data_readers/Data()`, `S3Helper`, `url_to_bytes` | **Extend** | Reuse for local/CSV/JSON/Parquet/AVRO/S3/URL. **Add** Fabric Lakehouse/Warehouse + Delta connectors (net-new). | Covers files & S3; no lakehouse/Delta/SQL exists |
| **Schema extraction** | A CSV header guessing, JSON dotted-key flatten, Parquet pyarrow schema | **Reuse as-is** (file path); **extend** for Delta/Lakehouse | Mature, handles nested JSON/AVRO | Schema logic is solid |
| **Column enumeration** | A `profile_schema`; B Pydantic `ColumnProfileResponse` | **Reuse as-is** | — | Already produced |
| **Sampling** | A reservoir (`data_utils.reservoir`, seeded) + `sample_nrows` | **Refactor** | Reuse CSV reservoir; **fix** unseeded Parquet/batch sampling; **add** stratified & partition-aware sampling for Spark | Determinism gap; no stratified/partition sampling |
| **Null analysis** | A `null_count`, `null_ratio`, `null_types` | **Reuse as-is** | — | Complete |
| **Distinct-value / cardinality** | A `unique_count`/`unique_ratio` + HLL; B exact SQLite `DistinctCounter` | **Reuse (choose per need)** | Use HLL (approx, cheap) at scale; exact only when required | Both exist; pick by cost |
| **Pattern detection (regex)** | A `RegexModel` (SSN/CC/email/phone/IP/…); B `quality_rules.py` (NPI/ICD/CPT) | **Extend + consolidate** | Harvest both pattern sets into versioned `rules/*.yaml`; **add** healthcare + intl patterns | Patterns are gold; scattered & unversioned |
| **Data-type inference** | A per-column type profilers; B `TypeInferrer` | **Reuse A; harvest B ideas** | A is richer & tested | A preferred; B's money/code types are extras |
| **Statistical profiling** | A `NumericStatsMixin`, `CategoricalColumn`, etc. | **Reuse as-is; extend** | **Add** Shannon entropy (missing) | Rich stats already; entropy gap |
| **ML entity recognition** | A `CharacterLevelCnnModel` + `.keras` | **Reuse; extend labels** | Reuse for general PII; **retrain/extend** for healthcare PHI entities (net-new labels) | No PHI entities in current model |
| **Column-name detection** | A `ColumnNameModel` (rapidfuzz) | **Extend** | Grow `true/false_positive_dict` + `label_mapping` from 3 → full synonym set in YAML | Purpose-built extension point; only 3 labels today |
| **Per-column confidence** | A `DataLabelerColumn.avg_predictions` + voting | **Reuse; wrap** | Feed into new scoring model as one factor | Confidence already emitted |
| **Metadata management** | A `ProfilerOptions` tree; B Pydantic models | **Reuse pattern; replace store** | **Add** metadata tables (Delta) — none exist | Options ≠ persistent metadata catalog |
| **Rule execution** | A resource-JSON + `BaseModel` registry; B `services/` classes | **Refactor** | Build a real rule engine loading versioned YAML | No externalized rule engine today |
| **Result persistence** | A `ProfileEncoder`/`Decoder` (JSON); B file-per-run | **Refactor** | **Add** Delta result tables + run_id lineage | No queryable result store |
| **Logging** | A `dp_logging`; B `audit.py` + `sanitize_for_logging` | **Reuse as-is** | Adopt B's PII-redacting audit pattern wholesale | Privacy-safe already |
| **Audit history** | B `AuditLogger` (hashes/counts) | **Reuse; extend** | **Add** classification history + rule-version stamping | Good base; not run-scoped for classifications |
| **Configuration mgmt** | A `_seed` global; B env vars | **Do-not-reuse (replace)** | Build layered config (notebook params + YAML + Key Vault) | No real config system exists |
| **Parallel execution** | — | **Do-not-reuse (build)** | Net-new: Spark table/column parallelism | None exists; both single-node |
| **Reporting** | A JSON+graphs; B HTML+React | **Reuse; extend** | Reuse HTML/JSON; **add** Power BI/dashboard on result tables | Good outputs; no privacy dashboards |
| **Alerting** | — | **Do-not-reuse (build)** | Net-new (Teams/Data Activator) | None exists |
| **Error handling** | A per-column try/except; B `services/errors.py` + global handler | **Reuse patterns** | Adopt B's `ErrorCode` catalog | Solid patterns |
| **Test automation** | A pytest (973) + CI; B pytest (938) + security scans | **Reuse as-is** | Reuse CI/pre-commit/Bandit-Semgrep-Trivy templates | Mature harness |
| **Security primitives** | B `utils/security.py` (sanitize/ReDoS/gzip-bomb) | **Reuse as-is** | Drop into utility unchanged | Battle-tested |

## 2. Reuse-as-is (no/minimal change) — the fast wins

1. `dataprofiler.labelers.RegexModel` and its `resources/labelers/regex_model/model_parameters.json` patterns — the PII regex core, runnable **without TensorFlow**.
2. `dataprofiler.labelers.ColumnNameModel` — fuzzy column-name matching engine (just feed it more terms).
3. `DataLabelerColumn` confidence output (`avg_predictions`, voting thresholds).
4. `dataprofiler.data_readers` for file/S3/URL ingestion + encoding detection + reservoir sampling.
5. `dataprofiler.profilers` statistics (numeric/categorical/datetime/text) and `ProfilerOptions` toggles.
6. Project B `api/utils/security.py` primitives and `api/services/audit.py` PII-redaction pattern.
7. Project B `quality_rules.validate_npi_check_digit` (Luhn) — generalize for credit-card/routing.
8. Both CI/pre-commit/security-scan pipelines as DevSecOps templates.

## 3. Extend (reuse core, add capability)

- `ColumnNameModel` dictionaries → full PII+PHI synonym set (YAML).
- `RegexModel` patterns → + healthcare (MRN/member/claim), international phone/date, geo-coords.
- `CharacterLevelCnnModel` → retrain/extend with PHI entity labels (Phase 5; needs labeled data).
- Statistics → add Shannon entropy, char-composition, repetition ratio.
- Readers → Fabric Lakehouse/Warehouse + Delta connectors.
- Audit → classification history + rule/code/config version stamping.

## 4. Refactor before reuse

- **Sampling determinism:** unify Parquet/batch sampling onto `rng_utils` (seeded) for reproducibility.
- **Rule storage:** move regex/labels/thresholds out of shipped resource JSONs into **versioned external YAML** (`rules/*.yaml`) with a loader + schema validation.
- **Result persistence:** replace return-objects / file-per-run with **Delta result tables** keyed by `run_id`.
- **Project B duplication:** `pipeline.py` is bypassed by the inline `process_file`; consolidate before reusing any B orchestration.

## 5. Do-not-reuse (build net-new)

| Not reusable | Why | Build instead |
|---|---|---|
| Any Spark/Fabric execution | **None exists** — both single-node pandas | `orchestration/` on PySpark + `mapInPandas` |
| Config system | Just `_seed` global / env vars | Layered config (notebook params → YAML → Key Vault) |
| Regulatory taxonomy & mapping | Absent | `classifiers/` + `rules/regulations.yaml` |
| Confidence + privacy-risk scoring | Only raw ML confidence exists | `scoring/` transparent additive model |
| Cross-column quasi-identifier analysis | Absent | `detectors/cross_column.py` |
| Governance / review / overrides | Absent | `governance/` + review tables |
| Alerting / lineage / sensitivity labels | Absent | integrations (Phase 4) |
| Project B web app as the utility | Different stack, no auth, healthcare-CSV-specific, doesn't use the ML labeler | Fabric notebooks + reusable Python modules |

## 6. Reuse-driven build ratio (estimate) **[A]**

For the MVP (Phase 1), roughly **50–60% of detection/profiling logic is reusable** (regex + column-name + stats + confidence + readers + security primitives). The remaining **40–50%** is genuinely net-new: distributed execution wrapper, externalized rules, scoring, standard output/persistence, and secure Fabric orchestration. This ratio drops for later phases (governance, AI, dashboards) which are almost entirely net-new.
