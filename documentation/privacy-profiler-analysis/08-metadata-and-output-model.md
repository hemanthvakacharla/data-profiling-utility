# 08 — Metadata & Output Model

> Notebook parameters, sampling/data-minimization strategy, metadata tables, scoring model, and the standard output schema. Delta tables in a Fabric Lakehouse; portable to Databricks/local.

## 1. Notebook input parameters

| Parameter | Req/Opt/Env | Default | Notes |
|---|---|---|---|
| `source_type` | **Required** | — | `lakehouse\|warehouse\|delta\|csv\|json\|parquet\|s3\|url` |
| `workspace_name` | Env | current | Fabric workspace |
| `lakehouse_name` / `warehouse_name` / `database_name` | Opt (one per source_type) | — | scope root |
| `schema_name` | Opt | all | — |
| `table_name` / `table_pattern` | Opt | all | glob/regex; `table_name` wins |
| `column_pattern` | Opt | all | limit columns |
| `classification_scope` | Opt | `pii,phi` | which taxonomies to run |
| `sample_strategy` | Opt | `random` | `random\|stratified\|partition\|deterministic` |
| `sample_size` | Opt | 10000 | rows per table cap |
| `sample_percentage` | Opt | — | alt to `sample_size` |
| `minimum_match_percentage` | Opt | 0.10 | value-match gate (matches VQ8's 10% **[V]**) |
| `confidence_threshold` | Opt | 50 | min to persist as candidate |
| `privacy_risk_threshold` | Opt | 50 | alert threshold |
| `include_column_name_analysis` | Opt | true | Layer 1 |
| `include_value_analysis` | Opt | true | Layers 2/3/5 (needs data access) |
| `include_semantic_analysis` | Opt | false | Layer 4 (rules; ML/LLM gated) |
| `include_cross_column_analysis` | Opt | true | Layer 6 |
| `write_detailed_evidence` | Opt | false | store masked evidence rows |
| `mask_evidence_values` | Env | **true** | **cannot be disabled without explicit auth** |
| `output_table` | Opt | `privacy_column_result` | target Delta table |
| `run_id` | Auto | uuid | lineage key |
| `environment` | Env | `dev` | dev/test/prod isolation |
| `rules_version` | Opt | latest | pin for reproducibility |
| `allow_external_ai` | Env | **false** | gate for any external model call |

**Rule:** `mask_evidence_values`, `environment`, `allow_external_ai`, and secret locations are **environment-controlled**, not free notebook params, so a user cannot accidentally weaken privacy.

## 2. Sampling & data-minimization strategy (privacy-by-design)

Ordered so most runs never read values:

1. **Metadata-first:** enumerate schema; run Layer-1 column-name analysis with **zero value access**. If `include_value_analysis=false`, stop here.
2. **Sample only when required:** value layers read a **capped sample** (`sample_size`/`sample_percentage`), never the full table by default.
3. **Sampling modes:** random (default), **stratified** (by partition/category for rare-value coverage), **partition-aware** (read N per partition — avoids full scan), **deterministic** (seeded via `rng_utils` for reproducibility).
4. **Driver-collection cap:** hard limit on rows brought to the driver; detectors run distributed. No unrestricted `collect()`/`toPandas()` (enforced in `security/`, see [09](09-security-and-privacy-design.md)).
5. **No raw-value export/logging:** evidence is masked/hashed; logs carry counts/rule-ids only.

**Trade-off balance:**
| Lever | ↑ accuracy | ↑ cost/runtime | ↑ privacy exposure | Guidance |
|---|---|---|---|---|
| Larger sample | ✅ (fewer FN) | ✅ | ✅ | 10k rows is a good default; raise for rare PHI |
| Value analysis on | ✅ | ✅ | ✅ | On for confirmation; off for cheap discovery sweeps |
| ML/semantic on | ✅ (fewer FN) | ✅✅ | ✅ | Gate behind sampling; Phase 5 |
| Higher match % gate | ↓ FP | — | — | Raise to cut false positives on look-alikes |
| Stratified sampling | ✅ (rare values) | ✅ | ✅ | For skewed/partitioned tables |

## 3. Metadata model (Delta tables)

### Configuration tables
| Table | Purpose | PK | Key columns | Partition | Retention | Sensitive? |
|---|---|---|---|---|---|---|
| `pp_project` | Profiling project registry | `project_id` | name, owner, scope_defaults | — | long | no |
| `pp_source_config` | Source connection config | `source_id` | project_id, source_type, workspace, secret_ref | — | long | secret_ref only |
| `pp_dataset_scope` | Tables/columns in scope | `scope_id` | project_id, table_pattern, column_pattern | — | long | no |
| `pp_rule` | Classification rules | `rule_id` | type, pattern_ref, class, regs, weight, **rule_version** | by rule_version | versioned | no |
| `pp_regex` | Regex definitions | `regex_id` | pattern, sensitive_type, rule_version | — | versioned | no |
| `pp_synonym` | Column-name synonyms | `synonym_id` | term, sensitive_type, is_false_positive | — | versioned | no |
| `pp_validation_rule` | Validators config | `validator_id` | type, params | — | versioned | no |
| `pp_scoring_weight` | Scoring weights | `weight_id` | factor, points, **scoring_version** | — | versioned | no |
| `pp_sampling_policy` | Sampling policies | `policy_id` | strategy, size, seed | — | long | no |
| `pp_regulation_map` | sensitive_type→regulation | `map_id` | sensitive_type, regulation, article/identifier | — | versioned | no |
| `pp_exclusion` | Excluded tables/columns | `exclusion_id` | scope, reason, approver | — | long | no |
| `pp_override_rule` | Approved standing overrides | `override_id` | column_key, classification, approver, expires_at | — | long | no |

### Execution tables
| Table | Purpose | PK | Key columns | Partition | Retention |
|---|---|---|---|---|---|
| `pp_run` | One profiling run | `run_id` | project_id, environment, rule_version, code_version, started_at, status, counts | by `run_date` | med |
| `pp_dataset_result` | Per-table summary | `run_id,table` | sensitive_col_count, max_risk, quasi_id_groups | by run_date | med |
| `pp_column_result` | **Per-column result (the main output)** | `run_id,table,column` | see §5 | by run_date | med |
| `pp_rule_execution` | Which rules matched | `run_id,table,column,rule_id` | matched, match_count, match_pct | by run_date | short |
| `pp_evidence` | Masked evidence samples | `run_id,table,column,idx` | **masked_value**, method | by run_date | **configurable, short** |
| `pp_error_log` | Failures | `run_id,seq` | table, error_code, message(sanitized) | by run_date | short |
| `pp_perf_metric` | Timing/scan metrics | `run_id,table` | rows_scanned, duration_ms, sample_size | by run_date | short |

### Governance tables
| Table | Purpose | PK | Key columns |
|---|---|---|---|
| `pp_classification_history` | Every classification version | `run_id,table,column,version` | classification, confidence, rule_version, executed_at |
| `pp_user_review` | Human review | `review_id` | column_key, reviewer, decision, comment, at |
| `pp_manual_override` | Applied overrides | `override_id` | column_key, from→to, approver, at |
| `pp_false_positive_feedback` | FP feedback | `fp_id` | column_key, rule_id, note, at |
| `pp_rule_version` | Rule bundle versions | `rule_version` | released_at, changelog, approver |
| `pp_approval` | Approval trail | `approval_id` | subject, approver, at |
| `pp_remediation` | Remediation tasks | `task_id` | column_key, action, status, owner, ticket_ref |
| `pp_exception` | Approved exceptions | `exception_id` | column_key, reason, approver, **expires_at** |
| `pp_data_owner` / `pp_data_steward` | Ownership | `assignment_id` | table/column, person, role |
| `pp_label_mapping` | → sensitivity label sync | `label_id` | classification, fabric_label, purview_class |

**Sensitive fields requiring protection:** `pp_evidence.masked_value`, `pp_source_config.secret_ref`, any owner/steward PII, error messages — all covered by masking + RLS in [09](09-security-and-privacy-design.md).

## 4. Confidence & privacy-risk scoring model (transparent, additive)

Two scores per column, each 0–100, computed from named factors (no black box):

### Confidence (is this the predicted sensitive_type?)
| Factor | Contribution | Source |
|---|---|---|
| Strong column-name match (L1) | +25 | `ColumnNameModel` score ≥ positive_threshold |
| Strong regex match ≥ min_match_pct (L2) | +25 | `RegexModel` / YAML |
| Semantic match (L4) | +20 | classifier |
| Domain validation passed (L5) | +15 | validators |
| Data-type/stat consistency (L3) | +5 | profiler |
| High proportion of matching values | +10 | match_pct |
| Conflicting evidence | −(10–25) | e.g. name says SSN, values fail Luhn/format |
| Very small sample (<100 non-null) | ×0.7 confidence cap | sampling |

### Privacy-risk (how much exposure if leaked?)
- Base by sensitivity class: Direct PII / PHI / Authentication credential = high (70–90); Financial/Biometric = high; Quasi-identifier = medium (40–60), **boosted** by Layer-6 cross-column combinations; Non-sensitive = low.
- Modifiers: uniqueness/cardinality (higher → more re-identifying), row_count/reach, regulation tags present.

### Thresholds (recommended)
| Band | Meaning | Default action |
|---|---|---|
| 90–100 | Confirmed / extremely likely | Restrict + label |
| 75–89 | High confidence | Review recommended |
| 50–74 | Probable | **Review required** |
| 25–49 | Possible | Log, low priority |
| 0–24 | Unlikely | Ignore |

**Rationale:** additive + capped model is fully explainable (every point traces to a factor/rule id), matches the master principle "make every classification explainable," and lets weights be tuned per environment via `pp_scoring_weight` (`scoring_version`). Conflicting-evidence penalties and small-sample caps directly attack false positives from the look-alike traps in [10](10-testing-strategy.md).

## 5. Standard output schema (`pp_column_result`)

| Column | Type | Description |
|---|---|---|
| `run_id` | string | execution id |
| `project_id` | string | profiling project |
| `source_system` | string | platform (Fabric/Databricks/local) |
| `workspace` | string | Fabric workspace |
| `database` / `schema` / `table` / `column` | string | source location |
| `source_data_type` | string | original type |
| `classification` | string | PII/PHI/Financial/… (taxonomy) |
| `sensitive_type` | string | EMAIL/SSN/MRN/MEMBER_ID/… |
| `confidence_score` | int | 0–100 |
| `privacy_risk_score` | int | 0–100 |
| `detection_methods` | array | name/regex/semantic/validation/context |
| `matched_rule_ids` | array | rules that fired |
| `sample_count` | int | values evaluated |
| `match_count` | int | matches |
| `match_percentage` | float | match_count/sample_count |
| `masked_evidence` | array | optional, masked/hashed only |
| `regulation_mapping` | array | HIPAA/GDPR/CCPA/PCI (advisory) |
| `recommendation` | string | mask/restrict/review/encrypt/tokenize |
| `review_status` | string | pending/approved/rejected/overridden |
| `rule_version` | string | rules used |
| `code_version` | string | utility version |
| `scoring_version` | string | weights used |
| `executed_at` | timestamp | run time |

### Recommended additional fields (from existing framework) **[A]**
- `false_positive_risk` (band) — surfaces conflicting-evidence penalty.
- `evidence_summary` — human-readable, masked.
- `quasi_identifier_group` — Layer-6 group id (links related columns).
- `null_percentage`, `unique_ratio`, `entropy` — carried from profiler for reviewer context.
- `data_owner` / `data_steward` — joined from governance tables.
- `sensitivity_label_current` / `sensitivity_label_recommended` — for Purview/Fabric-label sync.
- `partition_scanned` / `rows_scanned` — cost/lineage.

**Reproducibility contract:** a classification is fully reproducible from (`rule_version`, `code_version`, `scoring_version`, sample seed, profiling `executed_at`). Feedback/overrides never mutate historical rows — they create new versions in `pp_classification_history`.
