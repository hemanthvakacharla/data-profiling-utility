# 14 — Decision Log

> Major architectural decisions. Each: options · pros · cons · security implications · **recommendation** · reasoning. Grounded in the verified reality that the workspace is **pandas/single-node with no Spark/Fabric** ([01]).

## D1 — Rules engine: YAML vs database-driven
- **Options:** (a) versioned YAML files in repo; (b) Delta/warehouse rule tables; (c) hybrid.
- **YAML pros:** git-versioned, code-reviewed, portable, diffable, promotable via CI. **Cons:** less dynamic; edits need deploy.
- **DB pros:** runtime editable, UI-friendly. **Cons:** versioning/audit harder; drift from code.
- **Security:** YAML in git = clear audit trail; DB needs RLS + change audit.
- **✅ Recommendation: (c) hybrid — YAML as source of truth, synced into `pp_rule`/`pp_regex` tables for runtime + UI.** Reasoning: matches "externalize rules" + "version everything"; YAML gives auditability, tables give runtime performance and reviewer UX. Existing code already stores rules as resource JSON — YAML is a natural, more governable evolution.

## D2 — Notebook-only vs packaged Python library
- **Options:** (a) one big notebook; (b) thin notebooks + `src/` library.
- **✅ Recommendation: (b).** Master principle "keep notebooks thin, put reusable logic in testable modules." The existing `dataprofiler` is already a packaged, unit-tested library — mirror that. Notebooks orchestrate; modules are CI-tested and reusable across Fabric/Databricks/local.

## D3 — Store samples/evidence vs not
- **Options:** (a) no evidence; (b) masked/hashed evidence; (c) raw evidence.
- **Security:** raw evidence turns the profiler into a PHI honeypot; none loses explainability.
- **✅ Recommendation: (b) masked/hashed only, default off (`write_detailed_evidence=false`), short retention, RLS.** Reasoning: preserves reviewer context and explainability without creating new exposure; `mask_evidence_values` env-locked ([09] §3).

## D4 — Hashing vs masking for evidence
- **Options:** (a) partial mask; (b) salted hash; (c) both per type.
- **✅ Recommendation: (c) configurable per sensitive_type** — partial mask for human review (`***-**-1234`), salted SHA-256 (Key Vault salt) where join/dedup needed. Reasoning: reuse VQ8 hashing pattern; salt prevents rainbow/cross-project correlation.

## D5 — Rule-based vs ML classification (MVP)
- **Options:** (a) rules+regex+validators; (b) ML/NER; (c) hybrid.
- **✅ Recommendation: (a) for MVP, (c) later.** Reasoning: rules/regex/column-name reuse is strong, explainable, cheap, TF-free (runs as native Spark expr). ML CNN is heavy (P2), lacks PHI entities, and needs labeled data — defer to Phase 5. Explainability + cost favor rules-first.

## D6 — Fabric-only vs portable Spark design
- **Options:** (a) Fabric-locked; (b) portable core + Fabric adapter.
- **✅ Recommendation: (b) `Engine` abstraction (`SparkEngine`/`PandasEngine`).** Reasoning: master principle "build for Fabric while preserving reasonable portability"; `PandasEngine` also enables fast local unit tests reusing `dataprofiler` unmodified. Low extra cost, high optionality (Databricks/local).

## D7 — Delta tables vs warehouse tables for results
- **Options:** (a) Delta (Lakehouse); (b) Warehouse (T-SQL); (c) both.
- **✅ Recommendation: (a) Delta.** Reasoning: native to Fabric Spark notebooks, cheap append/merge for idempotent writes, partitionable by run_date, Power-BI-readable via OneLake. Warehouse sync optional later if SQL consumers need it.

## D8 — Full scans vs sampling
- **Options:** (a) full table; (b) sampling; (c) sampling + opt-in full.
- **Security/cost:** full scans maximize exposure + cost; VQ8 today does full-file inference (P3).
- **✅ Recommendation: (c) metadata-first + capped sampling default, full-scan opt-in.** Reasoning: privacy-by-design + cost; rare-PHI recall handled by stratified sampling; full scan only when explicitly justified.

## D9 — Centralized vs workspace-local execution
- **Options:** (a) central scanner across workspaces; (b) per-workspace runs.
- **Security:** central needs broad cross-workspace access (larger blast radius); local keeps least-privilege.
- **✅ Recommendation: per-workspace execution, centralized result aggregation.** Reasoning: least-privilege data access; central reporting via aggregated result tables, not central data access.

## D10 — Purview as source of truth vs sync target
- **Options:** (a) Purview authoritative; (b) profiler authoritative, sync to Purview; (c) bidirectional.
- **✅ Recommendation: (b) profiler is the technical-classification source; sync (recommendations) to Purview with human approval.** Reasoning: the utility produces evidence-backed, reproducible classifications; Purview is the governance surface. Avoids auto-overwriting existing Purview labels; human approval required ([09] §9). Revisit if Purview availability is confirmed ([15]).

## D11 — Human approval requirements
- **Options:** (a) auto-apply classifications/labels; (b) human-in-the-loop for label/policy changes.
- **✅ Recommendation: (b).** Reasoning: master principle "human approval before changing source sensitivity labels" + "not a legal determination." Auto-classification is fine for *reporting*; any *label/policy* change requires approval + audit.

## D12 — Treatment of free-text data
- **Options:** (a) skip; (b) regex only; (c) NER on free-text.
- **✅ Recommendation: (b) for MVP (regex + entropy flags "likely free-text PHI"), (c) Phase 5 with governed NER.** Reasoning: free-text NER is high-value but needs ML + strong ext-AI controls; flag-and-defer avoids exposure while marking risk.

## D13 — Treatment of encrypted/encoded fields
- **Options:** (a) ignore; (b) detect-and-flag (high entropy / base64/hex) without decoding.
- **✅ Recommendation: (b) flag as "encoded/encrypted — requires review," never attempt decode.** Reasoning: entropy + pattern detection (reuse `HASH_OR_KEY`) surfaces hidden identifiers; decoding could expose PHI and is out of scope.

## D14 — Approximate vs exact analytics (cardinality/duplicates)
- **Options:** (a) HLL/approx (lib); (b) exact SQLite (VQ8); (c) tiered.
- **✅ Recommendation: (c) approx (HLL) at scale by default, exact opt-in for small/critical tables.** Reasoning: both implementations exist; approx keeps cost bounded on huge Delta tables, exact available when precision matters.

## D15 — Engine for Layer-2 regex on Spark
- **Options:** (a) Python UDF wrapping `RegexModel`; (b) native Spark `rlike`/SQL functions from YAML patterns; (c) `mapInPandas` batch.
- **✅ Recommendation: (b) native Spark expressions where the pattern allows, (c) `mapInPandas` for complex multi-pattern logic; (a) avoided.** Reasoning: master principle "prefer native Spark over Python UDFs"; native `rlike` avoids serialization overhead. Keep `RegexModel` for the `PandasEngine`/local path (parity).
