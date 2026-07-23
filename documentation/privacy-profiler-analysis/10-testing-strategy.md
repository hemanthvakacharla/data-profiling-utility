# 10 — Testing Strategy

> Reuse the existing pytest + pre-commit + Bandit/Semgrep/Trivy harness (both projects already run it — [01]). Add a **detection-accuracy** and **regression** layer neither project has. Measurable acceptance criteria per tier.

## 1. Test tiers & structure

```
tests/
├── unit/          # pure functions: tokenizers, regex, validators, scoring
├── integration/   # connectors, Delta/CSV/JSON/Parquet, persistence, notebook params
├── regression/    # classification stability across rule versions
├── performance/   # runtime/scan/memory by data size & column count
└── security/      # no-leak, masking, access, secrets, external-call bans
```

## 2. Unit tests (target: ≥90% on `detectors/`, `validators/`, `scoring/`)

| Unit | Test |
|---|---|
| Column-name tokenizer | camelCase/snake_case/PascalCase/spaces/special-chars → canonical tokens |
| Synonym matching | fuzzy match hits true positives, rejects false positives (reuse `ColumnNameModel` thresholds) |
| Regex rules | each pattern matches valid, rejects invalid; ReDoS-safe (reuse VQ8 `safe_pattern_match`) |
| Validators | email/phone/date/SSN-structure/IP/geo pass-fail cases |
| **Luhn** | valid/invalid credit cards; **NPI** with `80840` prefix (reuse VQ8 `validate_npi_check_digit`) |
| Routing checksum | ABA valid/invalid |
| Confidence scoring | each factor adds correct points; conflicting-evidence penalty; small-sample cap |
| Risk scoring | class base + modifiers; quasi-identifier boost |
| Regulatory mapping | sensitive_type → correct HIPAA/GDPR/CCPA/PCI tags |
| Masking | partial/full/hash produce no recoverable value; salt applied |
| Hashing | deterministic per salt; different across salts |
| Config validation | required params enforced; bad values fail fast |

## 3. Integration tests

- **Connectors:** Fabric Lakehouse table, Warehouse table, Delta, CSV, JSON, Parquet, (nested JSON/AVRO where supported) → correct schema + sample.
- **Metadata/result persistence:** idempotent write — same `run_id` re-run produces no duplicates; upsert by (run_id, table, column).
- **Rule loading:** versioned YAML loads; `rules_version` pin reproduces prior result.
- **Notebook parameters:** required/optional/env resolution; env-locked params cannot be overridden.
- **Engine parity:** `SparkEngine` and `PandasEngine` produce the **same classification** on the same sample (portability guarantee).

## 4. Detection test dataset (synthetic — net-new)

Generate synthetic data (no real PHI) covering:

| Category | Examples |
|---|---|
| Valid PII/PHI | real-format SSN/email/phone/MRN/member-id/NPI/ICD/CPT |
| Invalid look-alikes (FP traps) | `000-00-0000`, `123-45-6789`(reserved), invalid-Luhn cards, `999-999-9999`, non-checksum NPI |
| Mixed columns | sensitive + non-sensitive values interleaved |
| Null-heavy | 90%+ nulls |
| Small datasets | <100 rows (triggers small-sample cap) |
| High-cardinality IDs | UUIDs, hashes (entropy discriminator) |
| Free-text clinical notes | embedded names/diagnoses in prose |
| Encoded identifiers | base64/hex-wrapped IDs |
| International formats | E.164 phones, non-US dates, non-US postal |
| Indirect / quasi-identifiers | name+DOB+ZIP combos for Layer-6 |

**Acceptance:** on this labeled set, MVP achieves documented **precision/recall per sensitive_type**; **all FP traps are NOT flagged**; entropy correctly separates hashes from natural values.

## 5. Regression tests (net-new — critical for governance)

- Golden-file snapshots of classifications per rule_version on the synthetic set.
- A new/changed rule must **not silently alter** prior classifications: diff report required; changes reviewed and version-bumped.
- Guards master principle "use feedback to improve future classifications without silently changing historical results."

## 6. Performance tests

Measure and assert ceilings:
| Metric | Assertion (indicative) |
|---|---|
| Runtime vs rows | scales sub-linearly with sampling; no full-table scan when sampling on |
| Runtime vs columns | parallel table/column execution used |
| Number of source scans | ≤1 per table per run (reuse aggregated profile) |
| Driver memory | bounded (collection cap enforced) |
| Spark shuffle | minimized (native expr, no wide UDF) |
| `collect()`/`toPandas()` count | **0** outside sanctioned path |
| Cost | tracked per run in `pp_perf_metric` |

Reuse VQ8's large-file performance test approach (`api/tests/performance/test_large_files.py`).

## 7. Security tests (net-new + reuse VQ8 `test_security.py`)

| Test | Pass criteria |
|---|---|
| No raw values in logs | planted canary PHI never appears in run logs/errors |
| Masked evidence only | `pp_evidence` contains no recoverable raw value |
| No unmasked output | `pp_column_result` masked_evidence is masked/hashed |
| Access control | unauthorized role cannot read result/evidence tables (RLS) |
| Secret handling | no secrets in code/logs; Key Vault refs only |
| External-call ban | with `allow_external_ai=false`, no network egress to AI endpoints (mock/intercept) |
| Retention | evidence past TTL is purged |
| SAST coverage | Bandit/Semgrep scan **100%** of utility files (fix VQ8's 51%-skip issue) |

## 8. Measurable acceptance criteria (roll-up)

- Unit coverage ≥ **85%** overall, ≥ **90%** on detection/scoring (match/exceed existing 80/85% gates).
- Detection: documented precision/recall per type on synthetic set; **0 FP-trap hits**.
- Engine parity: identical classifications Spark vs pandas on shared sample.
- Idempotency: re-run yields no duplicate result rows.
- Security: all §7 tests pass; SAST 100% file coverage.
- Reproducibility: pinning `rule_version`+`scoring_version`+seed reproduces a prior run's classifications exactly.

## 9. CI integration

Extend the existing workflows (`test-package.yml` / `ci.yml`): add jobs for the synthetic detection suite, regression diff, engine-parity, and full-file SAST. Keep pre-commit (black/isort/flake8/mypy/ruff/bandit/detect-secrets) from both projects.
