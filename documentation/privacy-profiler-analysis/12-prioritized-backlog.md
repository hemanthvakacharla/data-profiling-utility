# 12 — Prioritized Backlog

> Priority: P0 (MVP-critical) → P3 (later). Complexity S/M/L. Grouped by epic. Critical path marked ⭐. Reuse noted where an existing component seeds the work.

## Architecture
| ID | Feature | Task / story | Pri | Dep | Cx | Risk | Acceptance |
|---|---|---|---|---|---|---|---|
| ARC-1 ⭐ | Engine abstraction | `orchestration/Engine` with `SparkEngine`+`PandasEngine` | P0 | — | L | Spark perf | Same detectors run on Spark & pandas with identical output |
| ARC-2 ⭐ | Distributed detector spike | Prove `mapInPandas` + native-expr regex on Delta | P0 | ARC-1 | M | High | Regex+stats on 100M-row table without driver OOM |
| ARC-3 | Layered config | notebook params → YAML → Key Vault | P0 | — | M | — | Required params enforced; env-locked params respected |
| ARC-4 | Repo scaffold | `src/privacy_profiler/` module tree + packaging | P0 | — | S | — | `pip install -e .`, imports clean |

## Framework refactoring (reuse the library)
| ID | Feature | Task | Pri | Dep | Cx | Risk | Acceptance |
|---|---|---|---|---|---|---|---|
| REF-1 | Wrap `dataprofiler` detectors | Adapter for `RegexModel`+`ColumnNameModel` (no TF) | P0 | ARC-1 | M | — | Detectors callable via utility interface |
| REF-2 | Deterministic sampling | Route Parquet/batch sampling through `rng_utils` | P1 | — | S | — | Seeded runs reproduce samples |
| REF-3 | Add Shannon entropy | Port from VQ8 `quality_rules.py` into `profiling/` | P0 | — | S | — | Entropy separates hashes from natural values |
| REF-4 | Harvest security primitives | Import VQ8 `utils/security.py` + `audit.py` patterns | P0 | — | S | — | Masking/ReDoS/redaction reused |

## Profiling
| ID | Feature | Task | Pri | Dep | Cx | Risk | Acceptance |
|---|---|---|---|---|---|---|---|
| PRF-1 ⭐ | Metadata-first discovery | `discovery/` enumerate tables+columns+schema (no values) | P0 | ARC-3 | M | — | Layer-1-only run needs zero data access |
| PRF-2 | Sampling module | random/stratified/partition-aware/deterministic + caps | P0 | ARC-2 | M | Skew | Capped, deterministic, partition-aware sampling |
| PRF-3 | Stats integration | reuse `dataprofiler.profilers` per column | P0 | REF-1 | M | — | Stats feed Layer-3 |

## Detection rules
| ID | Feature | Task | Pri | Dep | Cx | Risk | Acceptance |
|---|---|---|---|---|---|---|---|
| DET-1 ⭐ | Column-name layer | extend `ColumnNameModel` dicts → full PII+PHI synonyms (YAML) | P0 | REF-1 | M | FP | Detects PHI/PII column names incl. healthcare |
| DET-2 ⭐ | Regex layer | consolidate lib+VQ8 patterns into `pii/phi_patterns.yaml` | P0 | REF-1 | M | ReDoS | All patterns versioned; ReDoS-safe |
| DET-3 | Healthcare patterns | MRN/member/subscriber/claim/encounter/intl phone/date/geo | P0 | DET-2 | M | FP | Healthcare types detected by pattern |
| DET-4 | Stat/type layer | consistency signals from profiler + entropy | P1 | PRF-3,REF-3 | S | — | Raises/lowers confidence correctly |
| DET-5 | Cross-column layer | quasi-identifier combinations → risk boost | P1 | DET-1..4 | M | — | Layer-6 groups flagged |
| DET-6 | Semantic layer (rules) | pluggable `SemanticClassifier` interface, rules impl | P2 | DET-1..4 | M | — | Rules-based semantic classification works locally |

## Validation
| ID | Feature | Task | Pri | Dep | Cx | Risk | Acceptance |
|---|---|---|---|---|---|---|---|
| VAL-1 ⭐ | Core validators | Luhn (reuse VQ8 NPI), SSN-structure, email, date, IP, geo | P0 | — | M | — | FP traps rejected |
| VAL-2 | Extended validators | routing checksum, codeset (ICD/CPT/LOINC/NDC), prefix/length | P1 | VAL-1 | M | — | Healthcare codes validated |

## Scoring
| ID | Feature | Task | Pri | Dep | Cx | Risk | Acceptance |
|---|---|---|---|---|---|---|---|
| SCO-1 ⭐ | Confidence model | transparent additive + penalties + small-sample cap | P0 | DET-*,VAL-* | M | Calibration | Every point traces to a factor/rule |
| SCO-2 | Risk model | class base + modifiers + quasi-id boost | P1 | SCO-1,DET-5 | M | — | Risk scores + thresholds populated |
| SCO-3 | Weights externalized | `scoring_weights.yaml` + `scoring_version` | P1 | SCO-1 | S | — | Tunable without code change |

## Security
| ID | Feature | Task | Pri | Dep | Cx | Risk | Acceptance |
|---|---|---|---|---|---|---|---|
| SEC-1 ⭐ | No-raw-logging | PII-safe structured logging + canary test | P0 | REF-4 | S | — | Canary PHI never in logs |
| SEC-2 ⭐ | Masked evidence | masking/salted-hash; env-locked default | P0 | REF-4 | M | — | No recoverable values stored |
| SEC-3 ⭐ | Collection guard | ban collect()/toPandas() outside capped path (lint gate) | P0 | ARC-2 | S | — | 0 violations in CI |
| SEC-4 | External-AI gate | `allow_external_ai=false` default; egress test | P1 | DET-6 | S | — | No egress when disabled |
| SEC-5 | RBAC/RLS on results | row/column security on result+evidence tables | P1 | PER-1 | M | — | Unauthorized role blocked |
| SEC-6 | Secrets via Key Vault | managed identity/SP; no inline creds | P0 | ARC-3 | S | — | No secrets in code/logs |
| SEC-7 | Full-file SAST | fix Bandit 51%-skip; scan 100% in CI | P1 | — | S | — | SAST covers all files |

## Metadata & Persistence
| ID | Feature | Task | Pri | Dep | Cx | Risk | Acceptance |
|---|---|---|---|---|---|---|---|
| PER-1 ⭐ | Result tables | `pp_run`/`pp_dataset_result`/`pp_column_result`/`pp_evidence` | P0 | ARC-1 | M | — | Standard output persisted |
| PER-2 ⭐ | Idempotent writes | upsert by (run_id,table,column) | P0 | PER-1 | M | — | Re-run = no duplicates |
| PER-3 | Config/metadata tables | rules/synonyms/regex/weights/regulation-map | P1 | PER-1 | M | — | Rules loadable from tables/YAML |
| PER-4 | Lineage stamping | rule/code/scoring versions + seed per run | P0 | PER-1 | S | — | Classification reproducible |

## Reporting
| ID | Feature | Task | Pri | Dep | Cx | Risk | Acceptance |
|---|---|---|---|---|---|---|---|
| RPT-1 | JSON/HTML report | reuse VQ8 `report.py`; `04_publish` notebook | P1 | PER-1 | S | — | Report generated per run |
| RPT-2 | Power BI dashboard | privacy inventory + risk heatmap on result tables | P2 | PER-1 | M | — | Dashboard live |

## Testing
| ID | Feature | Task | Pri | Dep | Cx | Risk | Acceptance |
|---|---|---|---|---|---|---|---|
| TST-1 ⭐ | Synthetic dataset | valid + FP traps + intl + free-text + quasi-id | P0 | — | M | — | Labeled corpus, no real PHI |
| TST-2 ⭐ | Detection tests | precision/recall per type; 0 FP-trap hits | P0 | TST-1,DET-* | M | — | Meets targets |
| TST-3 | Regression harness | golden snapshots per rule_version | P1 | PER-4 | M | — | No silent historical change |
| TST-4 | Engine parity | Spark==pandas on shared sample | P0 | ARC-1 | M | — | Identical classifications |
| TST-5 | Perf + security suites | reuse VQ8 perf/security tests | P1 | ARC-2 | M | — | Ceilings met; no leaks |

## Deployment
| ID | Feature | Task | Pri | Dep | Cx | Risk | Acceptance |
|---|---|---|---|---|---|---|---|
| DEP-1 | Notebook packaging | thin notebooks + module wheel to Fabric | P0 | ARC-4 | M | — | Notebook runs in Fabric |
| DEP-2 | CI/CD | reuse both projects' pipelines + new jobs | P1 | TST-* | M | — | Tests+SAST gate merges |
| DEP-3 | Scheduling | Fabric Data Factory trigger + incremental | P2 | PER-2 | M | — | Scheduled scans run |

## Documentation
| ID | Feature | Task | Pri | Dep | Cx |
|---|---|---|---|---|---|
| DOC-1 | Usage + rules authoring guide | P1 | DET-*/PER-3 | S |
| DOC-2 | Governance runbook (review/override/exception) | P2 | GOV-* | S |

## Governance integration
| ID | Feature | Task | Pri | Dep | Cx | Risk | Acceptance |
|---|---|---|---|---|---|---|---|
| GOV-1 | Review workflow | `02_review` + `pp_user_review`/override/history | P1 | PER-1 | L | — | Approve/reject/override reproducibly |
| GOV-2 | Exceptions | exception + expiry | P2 | GOV-1 | S | — | Time-boxed exceptions |
| GOV-3 | Purview/label sync | recommend → approve → apply | P2 | GOV-1 | L | Purview avail | Human-approved label push |

## Critical path (⭐)
`ARC-1 → ARC-2 → REF-1 → {DET-1, DET-2, VAL-1} → SCO-1 → PER-1 → PER-2 → TST-1 → TST-2/TST-4` with `SEC-1/2/3` and `PRF-1` in parallel. Ship = P0 items green.
