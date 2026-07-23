# 09 — Security & Privacy Design

> Core principle: **the privacy profiler must not become a new privacy risk.** It reads PHI/PII to classify it, so every control below is mandatory, not optional. Reuses VQ8 `utils/security.py` + `audit.py` patterns; adds the controls neither project has.

## 1. Threat model (what we defend against)

| Threat | Vector | Control (§) |
|---|---|---|
| Raw PHI/PII leaks via logs | print/logger of values | §2 no-raw-logging |
| Evidence store becomes a PHI honeypot | `pp_evidence` holds real values | §3 masking + §6 RLS + §7 retention |
| Full-table pull to driver | careless `collect()`/`toPandas()` | §4 collection guard |
| Data exfiltrated to external AI | LLM/Presidio/Azure calls | §5 external-call gate |
| Unauthorized result access | no authz (VQ8 today) | §6 RBAC/RLS |
| Secret leakage | creds in code/env | §8 secret mgmt |
| Prompt injection (when AI added) | malicious cell values in prompts | §5 injection defenses |
| Silent sensitivity-label changes | auto-push to Purview/Fabric | §9 human approval |
| Dev/test exposure of prod PHI | shared data across envs | §10 env isolation |

## 2. No raw PHI/PII in logs

- Adopt VQ8 `sanitize_for_logging` + `AuditLogger` (stores **only** SHA-256 hashes, counts, timestamps, error codes — never cell values). **[V] reuse]**
- Extend to redact **column header names and filenames** too (VQ8 currently logs these — [05] S8).
- Structured logging carries: `run_id`, table/column identifiers, `rule_id`, match counts, durations. **Never** matched substrings or values.
- Enforce in CI with a **security test** that greps run logs for planted canary PHI (see [10] §security tests).

## 3. Masked / hashed evidence

- `mask_evidence_values` defaults **true**, env-controlled, cannot be disabled from the notebook without explicit authorization flag.
- Masking strategies (configurable per sensitive_type): partial mask (`***-**-1234`), full redaction, **salted SHA-256** hash (salt from Key Vault, per-project) for join/dedup use-cases.
- `pp_evidence` stores masked/hashed values only; `write_detailed_evidence` off by default.
- Salting: per-project salt in Key Vault so hashes are not cross-referenceable across projects and not reversible via rainbow tables.

## 4. Prevent accidental full-table collection (driver-memory safety)

- `security/` exposes the **only** sanctioned frame→driver path with a hard row cap; direct `collect()`/`toPandas()` are **banned by lint rule** in the utility (grep gate in pre-commit + CI).
- Detectors run distributed (native Spark expr or `mapInPandas`); results aggregated as small summary rows, never raw data, to the driver.
- Sampling caps (`sample_size`, driver-collection limit) enforced before any value read.
- **[V] context:** the `dataprofiler` library has zero `.collect()`/`.toPandas()` today (it never touches Spark); this control exists to keep the *new* Spark layer clean from day one ([05] P5).

## 5. External-AI & prompt-injection controls

- `allow_external_ai` defaults **false**; when false, semantic/NER classification is **fully local** (rules + optional local models). No values leave the environment.
- When enabled (explicit, per-environment): send **masked/summarized** context, never raw sensitive values; allowlist of approved endpoints only; no free-text cell values in prompts without redaction.
- **Prompt-injection defense:** treat all cell/column values as untrusted data, never as instructions; wrap in clearly delimited, non-executable context; validate model output against the fixed taxonomy (reject anything off-schema).

## 6. Access control on results (RBAC + RLS)

- Results are sensitive (they map exactly where PHI lives). Apply:
  - **Workspace/lakehouse access controls** — least privilege; separate reader vs steward vs admin roles.
  - **Row-level security** on `pp_column_result`/`pp_evidence` (by project/owner/environment).
  - **Column-level protection** on `masked_value`, `secret_ref`, owner PII.
- **[05] S1 fix:** if any API/portal is exposed, require authentication (managed identity / service principal / OAuth) + per-object authorization — VQ8 has none today.

## 7. Evidence retention & data minimization

- `pp_evidence` and raw samples are **short-retention** (configurable, default e.g. 7–30 days), separate from long-lived classification results.
- In-app TTL/cleanup (don't rely solely on an external cron — [05] S7).
- Metadata-first + sampling (from [08] §2) minimize how much PHI is ever read.

## 8. Secret management & authentication

- Secrets (source creds, salts, endpoints) in **Azure Key Vault**; referenced by `secret_ref`, never inline.
- Prefer **managed identity / service principal**; no long-lived keys in notebooks or config. (Contrast [A]'s AWS-env-cred fallback and hardcoded `us-east-1` — [05] S/T6.)
- Encryption **in transit and at rest** (Delta/OneLake defaults + TLS).

## 9. Human approval before changing source sensitivity labels

- The utility **recommends** sensitivity labels; it never auto-writes Fabric/Purview labels.
- Label changes flow through `governance/` → `pp_approval` → an authorized steward action. Reproducible + audited.

## 10. Environment isolation & dev-data masking

- `environment` (dev/test/prod) isolates config, secrets, and result tables.
- Dev/test use **masked or synthetic** data ([10] synthetic dataset), never prod PHI.
- Rules promote across environments via versioned bundles ([08] `pp_rule_version`) with approval.

## 11. Auditability & reproducibility

- Every run stamps `rule_version`, `code_version`, `scoring_version`, sample seed, `executed_at`.
- Governance actions are **append-only**; historical classifications are never mutated (new versions in `pp_classification_history`).
- Full lineage: source → sample → detectors → score → result, queryable by `run_id`.

## 12. Security weaknesses already in the workspace (to fix / not inherit)

Summarized from [05] §2 — the utility must **not** inherit these:

1. **No auth/authz** (VQ8) — S1 · add before any shared deployment.
2. **Uncapped single-shot upload into memory** (VQ8) — S2.
3. **No rate limiting** (VQ8) — S3.
4. **Synchronous processing / single worker DoS** (VQ8) — S4.
5. **Incomplete SAST** (Bandit skipped 51% incl. core) (VQ8) — S5 · fix CI scan.
6. **CORS credentials + `*` hint** (VQ8) — S6.
7. **Indefinite PHI retention on `/data`** (VQ8) — S7.
8. **Import-time plugin code-exec** (lib) — S9 · restrict/allowlist.
9. **`.keras` deserialization of untrusted models** (lib) — S10 · trusted artifacts only.

## 13. Security control checklist (MVP acceptance)

- [ ] No raw values in any log (canary test passes).
- [ ] Evidence masked/hashed by default; `mask_evidence_values` env-locked.
- [ ] No `collect()`/`toPandas()` outside the capped `security/` path (lint gate).
- [ ] `allow_external_ai=false` by default; local-only classification works end-to-end.
- [ ] Secrets via Key Vault + managed identity; none in code/config.
- [ ] RLS on result/evidence tables; least-privilege roles defined.
- [ ] Retention TTL on evidence; env isolation enforced.
- [ ] Sensitivity-label changes require human approval.
- [ ] SAST (Bandit/Semgrep) scans 100% of utility files in CI.
