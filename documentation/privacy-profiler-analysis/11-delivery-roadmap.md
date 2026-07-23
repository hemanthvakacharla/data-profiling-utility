# 11 — Delivery Roadmap

> Relative sizing only (S ≈ ≤1 person-week, M ≈ 1–3, L ≈ 3–6, XL ≈ 6+), no calendar dates without team-capacity input (master principle). Effort assumes 1–2 engineers with Fabric + PySpark + Python experience. Each phase lists scope, deliverables, dependencies, risks, acceptance, effort, roles, exit criteria.

## Phase 0 — Codebase Assessment ✅ (this document set)

- **Scope:** inventory, architecture, gap/security review, reuse assessment, target design approval.
- **Deliverables:** the 16 documents in this folder.
- **Dependencies:** workspace access (done).
- **Risks:** premise mismatch (no existing Fabric/Spark) — **surfaced**; stakeholders must accept greenfield distributed build.
- **Acceptance:** stakeholders approve target architecture + MVP scope.
- **Effort:** S (complete). **Roles:** Architect, Security, Product. **Exit:** sign-off on [07] + [12] MVP.

## Phase 1 — Minimum Viable Privacy Profiler

- **Scope:** metadata discovery; **Layer-1 column-name** rules (extend `ColumnNameModel`); **Layer-2 core regex** (reuse `RegexModel` + harvest VQ8 healthcare regexes); **Layer-5 core validators** (Luhn/NPI/SSN/email/date); sampling; **confidence scoring**; standard output to Delta; **secure PII-safe logging**; **thin Fabric notebook** `01_run_privacy_profiling`; `PandasEngine` + basic `SparkEngine`.
- **Deliverables:** runnable notebook classifying columns into PII/PHI with confidence + masked evidence; `pp_run`/`pp_column_result`/`pp_evidence` tables; externalized `rules/pii_patterns.yaml`+`phi_patterns.yaml`+`synonyms.yaml`; unit + synthetic detection tests.
- **Dependencies:** Phase 0; Fabric workspace + lakehouse; Key Vault.
- **Risks:** pandas→Spark performance (P1/P2); false positives on look-alikes; scoring calibration.
- **Acceptance:** on synthetic set, documented precision/recall; **0 FP-trap hits**; no raw values in logs; metadata-only run needs no data access; idempotent writes.
- **Effort:** **L**. **Roles:** PySpark eng, Privacy/Security architect, QA. **Exit:** MVP acceptance criteria in [12]/[10] met on a real lakehouse table.

## Phase 2 — Enterprise Rule Framework

- **Scope:** fully externalized versioned YAML rules + loader/schema-validation; `rule_version`; **regulatory mappings** (`regulations.yaml`, HIPAA/GDPR/CCPA/PCI); custom classifications; **human review workflow** (`02_review` notebook + governance tables); overrides + exceptions with expiry; classification history.
- **Deliverables:** `03_manage_privacy_rules` notebook; governance tables ([08]); review UI or notebook; regression test harness.
- **Dependencies:** Phase 1 output schema + persistence.
- **Risks:** rule-versioning complexity; keeping history immutable while allowing overrides.
- **Acceptance:** rule change → regression diff, no silent historical mutation; reviewer can approve/reject/override reproducibly; regulation tags populated.
- **Effort:** **L**. **Roles:** DQ framework eng, Product, Compliance SME. **Exit:** rule bundle promotable dev→test→prod with approval.

## Phase 3 — Scale & Automation

- **Scope:** multi-table/workspace scanning; table + controlled column **parallelism**; **incremental profiling** (watermark); scheduling (Fabric Data Factory); alerts (Teams/Data Activator); **Power BI dashboard** on result tables; CI/CD for the utility; performance optimization (native Spark expr, broadcast model, HLL).
- **Deliverables:** scheduled pipeline; incremental re-scan; privacy dashboard; perf test suite green; CI with full-file SAST.
- **Dependencies:** Phase 1–2.
- **Risks:** driver-memory/collect misuse (P5); cost at scale; CNN inference cost (gate behind sampling).
- **Acceptance:** thousands of tables scanned within budget; ≤1 scan/table; 0 collect() outside sanctioned path; dashboard live.
- **Effort:** **XL**. **Roles:** PySpark eng, DevSecOps, BI dev. **Exit:** scheduled workspace-wide scan meets perf ceilings in [10].

## Phase 4 — Governance Integration

- **Scope:** Microsoft Purview sync; Fabric sensitivity-label **recommendations** (human-approved); OneLake catalog; lineage; data owners/stewards; remediation workflows (ServiceNow/Jira); policy-as-code.
- **Deliverables:** Purview classification sync; label-recommendation → approval → apply flow; remediation task creation; owner/steward assignment.
- **Dependencies:** Phase 2 governance tables; Purview availability (open question — [15]).
- **Risks:** Purview as source-of-truth vs sync target (decision — [14]); auto-labeling without human approval (forbidden).
- **Acceptance:** classifications flow to Purview; label changes require approval + audit; remediation tickets created.
- **Effort:** **L**. **Roles:** Fabric architect, Governance lead, DevSecOps. **Exit:** end-to-end classify→review→label→remediate demonstrated.

## Phase 5 — Advanced Intelligence

- **Scope:** NER + free-text PHI detection (extend/retrain CNN with PHI entities, or Presidio/Azure AI Language under `allow_external_ai` governance); re-identification / k-anonymity risk; AI-assisted classification + explanations; recommendation engine; continuous learning from **approved** feedback only.
- **Deliverables:** free-text PHI classifier; re-id risk analytics; AI-assist (privacy-safe prompts); feedback-driven rule suggestions.
- **Dependencies:** Phases 1–4; approved models/data; labeled PHI training data.
- **Risks:** external-AI privacy exposure (§[09]); model drift; prompt injection.
- **Acceptance:** free-text detection meets accuracy target on synthetic notes; no raw values sent externally; AI outputs validated against taxonomy.
- **Effort:** **XL**. **Roles:** ML eng, Privacy architect, Healthcare SME. **Exit:** advanced detection in prod under full governance.

## Critical path

`Phase 0 → Phase 1 (MVP) → Phase 2 (rules+review)` is the backbone. Phase 3 (scale) and Phase 4 (governance) can partly parallelize after Phase 2. Phase 5 depends on all prior. **The single biggest schedule risk is Phase 1's pandas→Spark distributed execution** — de-risk early with a spike on `mapInPandas` + native-expr regex before committing MVP estimates.

## Effort summary

| Phase | Effort | Blocking deps |
|---|---|---|
| 0 Assessment | S ✅ | — |
| 1 MVP | L | Fabric+KeyVault, design sign-off |
| 2 Rules+Review | L | Phase 1 |
| 3 Scale+Automation | XL | Phase 1–2 |
| 4 Governance | L | Phase 2, Purview |
| 5 Advanced/AI | XL | Phase 1–4, approved models |
