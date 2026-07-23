# 05 — Gap & Technical-Debt Analysis

> Each issue: **Severity** (Critical/High/Med/Low) · **Effort** (S/M/L) · **Impact** · **Remediation**. Source project in brackets: **[A]**=Capital One lib, **[B]**=VQ8 app, **[both]**, **[new]**=needed by utility but absent everywhere.

## 1. Highest-priority gaps for the PHI/PII goal (missing capability)

| # | Gap | Sev | Effort | Impact | Remediation |
|---|---|---|---|---|---|
| G1 | **No Fabric/PySpark/distributed execution anywhere** [both] | Critical | L | Cannot meet "runs in Fabric on very large Delta tables" without a new engine | Build `orchestration/` on PySpark; run detectors per-partition (`mapInPandas`) or as native Spark expr; see [07](07-proposed-solution-architecture.md) |
| G2 | **No healthcare PHI entity types in ML labeler** [A] (only NPI/ICD/CPT *regex* in [B]) | Critical | L | Core requirement (MRN, member/subscriber/claim/encounter, diagnosis text) unmet | Add regex+validators now; retrain/extend CNN with PHI labels later (Phase 5) |
| G3 | **No regulatory classification taxonomy or mapping** (HIPAA/GDPR/CCPA/PCI) [both] | Critical | M | Cannot tag/report by regulation | `classifiers/` + `rules/regulations.yaml` |
| G4 | **No confidence + privacy-risk scoring model** [both] (only raw ML confidence) | Critical | M | No explainable, thresholded classification | Transparent additive scoring ([08](08-metadata-and-output-model.md)) |
| G5 | **No governance/review/override/feedback layer** [both] | High | L | No human-in-the-loop, no reproducible approvals | `governance/` + review/override/history tables |
| G6 | **No externalized, versioned rule framework** [both] (rules live in shipped resource JSON / hard-coded constants) | High | M | Rules not versioned, not promotable across envs | `rules/*.yaml` + loader + schema validation + `rule_version` |
| G7 | **No cross-column quasi-identifier analysis** [both] | High | M | Under-counts re-identification risk | `detectors/cross_column.py` |
| G8 | **No queryable result/metadata store or lineage** [both] | High | M | Results not auditable/joinable; no `run_id` lineage | Delta metadata + result tables ([08](08-metadata-and-output-model.md)) |
| G9 | **No Shannon entropy in profiler** [A] | Med | S | Cannot cleanly separate hashes/tokens from natural values | Add entropy (port from [B] `quality_rules.py`) |
| G10 | **No sensitivity-label / Purview / catalog integration** [both] | Med | M | No governance push; results stay siloed | Phase-4 integrations |

## 2. Security gaps & weaknesses (present in the workspace today)

| # | Issue | Sev | Effort | Impact | Remediation |
|---|---|---|---|---|---|
| S1 | **No authentication/authorization on any API endpoint** [B] | Critical | M | Any client reads/writes any run (incl. PHI profiles) by UUID; "PHI data expected" per `.env` | Add authn (managed identity/SP/OAuth) + per-run authz before any shared deployment |
| S2 | **Single-shot `POST /upload` reads whole file into memory, no size cap** [B] (10MB middleware explicitly exempts uploads) | High | S | Memory-exhaustion DoS | Enforce streamed size cap on single-shot path |
| S3 | **No rate limiting** (TODO comment only) [B] | High | S | Abuse/DoS on run creation & uploads | Add rate limiter (e.g. slowapi) |
| S4 | **Synchronous profiling inside request, single uvicorn worker** [B] | High | M | One large upload blocks the API → trivial DoS | Move to background task/queue |
| S5 | **Bandit failed to scan ~51% of files incl. all core services** [B] (per `SECURITY_AUDIT_RESULTS.md`) | High | S | Security scan gives false assurance | Fix scan config; re-run full SAST in CI |
| S6 | **CORS `allow_credentials=True`** with `.env.example` hinting `*` for dev [B] | Med | S | Credentialed cross-origin risk if deployer follows hint | Remove `*` hint; pin origins |
| S7 | **No retention/cleanup in-app**; raw `uploaded_file` + `normalized.csv` (full PHI) persist on `/data` indefinitely [B] | Med | S | PHI sprawl; relies on external cron | In-app TTL + evidence-retention policy |
| S8 | **Column header names + filenames logged/echoed** [B] | Low | S | Schema-level info leak | Extend `sanitize_for_logging` to headers |
| S9 | **`plugins.load_plugins()` execs every `.py` at import** [A] | Med | S | Dynamic code exec driven by filesystem | Restrict plugin dir perms; allowlist |
| S10 | **`.keras` model files loaded via Keras deserialization** [A] | Low | S | Untrusted-model code-exec risk | Load only signed/trusted model artifacts |
| S11 | **URL reader allows `verify_ssl=False`** [A] | Low | S | MITM if misused | Keep default on; log warning (already partially done) |
| S12 (new) | **No encryption/RBAC/row-level security on results, no masked-evidence enforcement** | High | M | The profiler could itself become a PHI honeypot | Build into utility: masked evidence, RLS on result tables, RBAC ([09](09-security-and-privacy-design.md)) |

## 3. Code-quality / technical debt

| # | Issue | Where | Sev | Effort | Remediation |
|---|---|---|---|---|---|
| T1 | **Duplicate profiling stacks** — two independent implementations (A lib vs B `services/`) that don't share code | [both] | Med | L | For the utility, standardize on A; treat B as harvest-only |
| T2 | **Dead/duplicated orchestration** — `services/pipeline.py` (617 L) bypassed by inline `process_file` in `routers/runs.py` | [B] | Med | M | Delete or converge before reuse |
| T3 | **Non-deterministic sampling** — Parquet uses `random.sample`, batch uses `np.random.permutation`, neither seeded | [A] | Med | S | Route through `rng_utils` |
| T4 | **Config = one global `_seed`** — no real configuration system | [A] | Med | M | Layered config for utility |
| T5 | **Large monolithic services** — `profile.py` 1168 L, `ingest.py` 963 L, `report.py` 902 L | [B] | Low | M | Only if reusing; otherwise harvest specific functions |
| T6 | **Hard-coded values** — regex thresholds (85/50), 10% match gate, default region `us-east-1`, keyword defaults (`source/src/origin`) | [both] | Low | S | Externalize to config/rules |
| T7 | **Unused dependencies** — `sqlalchemy`/`aiosqlite`/`pandas` declared but unused in B API request path | [B] | Low | S | Prune requirements |
| T8 | **Docs sprawl** — dozens of QA/status markdowns in `data-profiler-main/` (many stale/verification artifacts) | [B] | Low | S | Archive; keep DEPLOYMENT/ARCHITECTURE/OPERATIONS |
| T9 | **No frontend tests** | [B] | Low | M | Add if UI is reused for review portal |
| T10 | **Correlation matrix disabled** (`global_stats` note: toggled off) | [A] | Low | S | Re-enable if needed for quasi-identifier work |

## 4. Performance / scale risks

| # | Risk | Where | Sev | Impact | Mitigation |
|---|---|---|---|---|---|
| P1 | **Pandas single-node ceiling** — whole design assumes in-memory DataFrames | [A] | High | Cannot profile very large Delta tables | Run detectors per-partition on Spark; sample-first; native Spark expr for regex/stats |
| P2 | **TensorFlow CNN cost** — heavy per-value inference, model load per executor | [A] | High | Slow/expensive at scale; driver-memory risk if broadcast wrong | Prefer regex/column-name for MVP; gate CNN behind `include_value_analysis` + sampling; broadcast model once per executor |
| P3 | **Full-file type inference** (`sample_size=None`) | [B] | Med | Unbounded scan | Sample-first (`sample_strategy`/`sample_size`) |
| P4 | **Exact distinct via SQLite spill** | [B] | Med | Slow at scale | Use HLL approx at scale; exact opt-in |
| P5 | **`collect()`/`toPandas()` misuse risk** in the *new* Spark code | [new] | High | Driver OOM, full-table pull | Design bans unrestricted collect; cap driver-side rows; see [09](09-security-and-privacy-design.md) §prevent-full-collection |
| P6 | **No incremental/idempotent profiling** | [both] | Med | Rescans everything each run | Watermark + `run_id`-keyed idempotent writes |

> Note P1/P2/P5: the profiler library has **zero** `.collect()`/`.toPandas()` today because it never touches Spark — these are risks introduced by the *new* distributed layer, and the design must prevent them from day one.

## 5. Testing / auditability gaps

- **No detection accuracy test set** (labeled PII/PHI + false-positive traps) in either project — [new], needed for [10](10-testing-strategy.md).
- **No regression harness** to guard classification stability across rule versions — [new].
- **No end-to-end lineage** tying a classification to `rule_version` + `code_version` + `config_version` + profiling time — [new], required for reproducibility.
- Project A/B unit coverage is strong but tests the *current* single-node behavior; none cover Spark/Fabric paths.

## 6. Debt summary — what must be paid before MVP

Critical/High blockers for a credible PHI/PII utility: **G1–G8, S1–S4, S12, P1–P2/P5**. Everything else is deferrable. The good news: the *detection accuracy* debt is small (regex + column-name reuse is strong); the heavy lifting is **distributed execution + scoring + governance + security controls**, all net-new but well-scoped.
