# 15 — Open Questions & Assumptions

> Classification: **🔴 Blocking** (must answer before/early in Phase 1) · **🟡 Important** (needed within Phase 1–2) · **🟢 Non-blocking** (can proceed with default). Assumptions made are listed so work is not stalled.

## 0. The elephant in the room 🔴

**Q0 — The workspace has NO Microsoft Fabric, PySpark, Databricks, or Spark code of any kind** (verified). It is the Capital One `dataprofiler` pandas library + the VQ8 FastAPI/React app. The master prompt assumes an "existing Fabric/PySpark enterprise framework" to extend. **Confirm the intended base:**
- (a) Build the new `privacy_profiler` on **Fabric/PySpark from scratch**, *reusing* `dataprofiler` detectors → **assumed default** in these docs.
- (b) Target is actually a **different, not-attached repo** we should also inspect.
- (c) Stay **pandas/single-node** and drop the Fabric/Spark requirement.

**Assumption taken:** (a). All architecture assumes a greenfield distributed layer reusing the library. **This is the single most important thing to confirm.**

## 1. Platform & scale
| # | Question | Class | Assumption if unanswered |
|---|---|---|---|
| Q1 | Supported source platforms (Fabric Lakehouse? Warehouse? Delta? external SQL?) | 🔴 | Fabric Lakehouse + Delta first; Warehouse next |
| Q2 | Expected data scale (tables, columns, row counts, largest table) | 🔴 | Thousands of tables, very large Delta; sampling-first mandatory |
| Q3 | Required execution frequency (one-off, daily, continuous) | 🟡 | On-demand + scheduled (Phase 3) |
| Q4 | Required SLAs (per-table runtime, full-scan window) | 🟡 | None fixed; optimize for cost, cap driver memory |
| Q5 | Fabric capacity / cost budget per scan | 🟡 | Sampling-first to bound cost |

## 2. Regulatory & privacy scope
| # | Question | Class | Assumption |
|---|---|---|---|
| Q6 | Regulatory scope (HIPAA required? GDPR? CCPA? PCI? which first) | 🔴 | HIPAA + general PII first (VQ8 is healthcare-oriented) |
| Q7 | Allowed sampling of PHI (any restrictions on reading values?) | 🔴 | Metadata-first; capped masked sampling; env-controlled |
| Q8 | Evidence-retention policy (how long may masked evidence live?) | 🔴 | Default 7–30 days, configurable; off by default |
| Q9 | False-positive tolerance | 🟡 | Favor precision; conflicting-evidence penalties + validators |
| Q10 | False-negative tolerance (esp. rare PHI) | 🟡 | Stratified sampling; raise sample for critical tables |

## 3. Libraries, AI & integrations
| # | Question | Class | Assumption |
|---|---|---|---|
| Q11 | Approved libraries (can we ship `dataprofiler`, TensorFlow, rapidfuzz, Presidio?) | 🔴 | `dataprofiler` regex+column-name (no TF) approved; TF/Presidio TBD |
| Q12 | Approved AI services for semantic/NER (any? which endpoints?) | 🔴 | None by default (`allow_external_ai=false`); local-only MVP |
| Q13 | Microsoft Purview available / authoritative? | 🟡 | Sync target, not source; human-approved (D10) |
| Q14 | Required dashboard platform (Power BI? other?) | 🟢 | Power BI on Delta result tables |
| Q15 | Ticketing for remediation (ServiceNow? Jira?) | 🟢 | Pluggable, Phase 4 |

## 4. Security & operations
| # | Question | Class | Assumption |
|---|---|---|---|
| Q16 | Security & access model (managed identity? SP? who reads results?) | 🔴 | Managed identity + Key Vault; RLS on results; least-privilege |
| Q17 | Environment strategy (dev/test/prod isolation, prod-PHI-in-lower-envs?) | 🔴 | Isolated envs; masked/synthetic in dev/test |
| Q18 | Who are data owners/stewards; approval workflow owner? | 🟡 | Governance tables; workflow TBD (Phase 2) |
| Q19 | Existing sensitivity-label taxonomy to map to? | 🟡 | Map to configurable taxonomy; align to Fabric/Purview labels |
| Q20 | Encryption/key-management requirements beyond OneLake defaults? | 🟢 | OneLake + TLS defaults; Key Vault for salts/secrets |

## 5. Product & process
| # | Question | Class | Assumption |
|---|---|---|---|
| Q21 | Team capacity (how many engineers, Fabric/PySpark skill?) | 🟡 | 1–2 engineers; sizing is relative ([11]) |
| Q22 | Is the VQ8 app in scope to extend, or harvest-only? | 🟡 | Harvest-only (security primitives, regexes, audit, UI ideas) |
| Q23 | Reuse VQ8 React UI as the review portal, or build new? | 🟢 | Reuse as reference; new portal Phase 4 |
| Q24 | Custom/business-specific sensitive terms to seed synonyms? | 🟢 | Start with standard set; add via `custom_classifications.yaml` |
| Q25 | Definition of "done" for MVP acceptance sign-off owner? | 🟡 | Per [10]/[12] criteria; owner TBD |

## 6. Assumptions register (made to avoid stalling)

1. Target platform = **Microsoft Fabric + PySpark**, greenfield, reusing `dataprofiler` detectors (Q0).
2. **HIPAA + general PII** are the first regulatory scope; GDPR/CCPA/PCI follow.
3. **No external AI** in MVP; all classification local + explainable.
4. **Metadata-first + capped, masked sampling**; no full-table reads by default.
5. **Delta tables** for results; **Key Vault + managed identity** for secrets.
6. **VQ8 app is harvest-only**, not the delivery vehicle.
7. **Masked evidence, short retention, RLS** are mandatory from MVP.
8. Relative effort sizing only; no calendar commitments without team capacity.

## 7. What to confirm before writing production MVP code

Answer at minimum **Q0, Q1, Q6, Q7, Q8, Q11, Q12, Q16, Q17** (all 🔴). The rest can proceed on the documented assumptions and be revisited during Phase 1–2. The next prompt (implementation) should begin only after Q0 is confirmed — otherwise the entire distributed architecture may be aimed at the wrong platform.
