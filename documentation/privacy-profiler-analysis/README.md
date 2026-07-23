# Privacy Profiler — Codebase Analysis & PHI/PII Utility Design

**Phase 0 deliverable.** Static analysis of this workspace + a design/implementation plan for a modular PHI/PII detection utility. **No production code was written** in this phase (per instruction). Findings are marked **[V]** verified from source or **[A]** assumption.

---

## ⚠️ Most important finding first

This workspace is **not** a Microsoft Fabric / PySpark enterprise framework. It holds **two unrelated projects** (verified — zero Spark/Fabric/Databricks footprint anywhere):

| Project | What it is | Role for the utility |
|---|---|---|
| **`dataprofiler/`** — Capital One **DataProfiler** (Apache-2.0, PyPI) | pandas + TF/Keras **library** that already does data profiling + **sensitive-data (PII/NPI) entity labeling** | **Reuse as the detection engine** |
| **`data-profiler-main/`** — VisiQuate **VQ8 Data Profiler** | FastAPI + React **web app** profiling CSV/TXT with home-grown healthcare regex PHI flags (does **not** use the library) | **Harvest** regexes, audit pattern, security primitives, CI/UI |

**Consequence:** the proposed Fabric/PySpark utility is a **greenfield distributed layer that reuses the library's detectors**, not an extension of existing Spark code. **Confirm this framing (Q0 in [15]) before implementation.**

---

## Current codebase summary

- **Capital One DataProfiler:** mature, ~973 tests, ≥80% coverage. One-command multi-format load (CSV/JSON/Parquet/AVRO/text/graph, +S3/URL); rich per-column statistics; **three sensitive-data detectors** — regex (`re`+numpy, no ML), char-level **CNN NER** (TF/Keras), and **fuzzy column-name** matching (rapidfuzz); per-label **confidence** output; clean extension seams (`BaseModel` registry, `ProfilerOptions`, resource-JSON rules). Single-node pandas.
- **VQ8 Data Profiler:** ~938 tests, ≥85% coverage, Dockerized. Exact stats, candidate-key/duplicate detection, and a 265-line healthcare regex flagger (**NPI+Luhn, ICD-10, CPT**, SSN, email, phone). Strong **PII-redacting audit** + **security primitives** — but **no authentication/authorization**, uncapped single-shot upload, synchronous processing (DoS surface).
- **Detection label coverage today [V]:** general PII (SSN, EMAIL, PHONE, CREDIT_CARD, ADDRESS, PERSON, IP, MAC, UUID, URL, US_STATE, DRIVERS_LICENSE, BAN…). Column-name model ships only 3 labels (`ssn/name/address`). **No healthcare PHI entity types in the ML model** (MRN/member/claim/diagnosis) — only VQ8's isolated regexes.

## Most valuable reusable components

1. `dataprofiler.labelers.RegexModel` — PII regex core, **runs without TensorFlow** (ideal for native-Spark/local paths).
2. `dataprofiler.labelers.ColumnNameModel` — fuzzy column-name engine; extend its dictionaries from 3 → full PII+PHI synonyms.
3. `DataLabelerColumn` confidence + voting output → feeds the new scoring model.
4. `dataprofiler.data_readers` + `profilers` — ingestion, encoding detection, reservoir sampling, rich stats, per-inspector toggles.
5. VQ8 `api/utils/security.py` (sanitize/ReDoS/gzip-bomb) + `api/services/audit.py` (hashes-only) + `validate_npi_check_digit` (Luhn).
6. Both CI/pre-commit/SAST pipelines as DevSecOps templates.

Rough MVP reuse ratio: **~50–60% of detection/profiling logic reusable [A]**; the rest (distributed execution, scoring, governance, rules, security controls) is net-new.

## Major gaps (see [05])

- **No distributed/Fabric/Spark execution** anywhere (Critical).
- **No healthcare PHI entity types** in the ML labeler (Critical).
- **No regulatory taxonomy, confidence+risk scoring, governance/review, or externalized versioned rules** (Critical/High).
- **No cross-column quasi-identifier analysis; no queryable result store/lineage; no Shannon entropy** (High/Med).
- **Security: VQ8 has no authn/authz, uncapped uploads, no rate limiting, synchronous-DoS; SAST skipped 51% of files** (Critical/High) — must not be inherited.

## Recommended target architecture

Thin **Fabric notebooks** over a packaged `src/privacy_profiler/` library with an **`Engine` abstraction** (`SparkEngine`/`PandasEngine`) so the reused detectors run distributed on Fabric/Databricks **and** locally for tests. **Six detection layers** (column-name → regex → stats → semantic → validators → cross-column), **transparent additive scoring** (confidence + privacy-risk), **externalized versioned YAML rules**, **Delta result/metadata/governance tables**, and **masked-evidence, metadata-first, no-raw-logging** privacy controls. Full diagrams in [07](07-proposed-solution-architecture.md).

## Recommended MVP (Phase 1)

**In:** metadata discovery · Layer-1 column-name (extend `ColumnNameModel`) · Layer-2 core regex (reuse `RegexModel` + VQ8 healthcare patterns) · Layer-5 core validators (Luhn/NPI/SSN/email/date) · capped sampling · confidence scoring · standard Delta output · PII-safe logging · thin Fabric notebook · Spark+pandas engines.
**Out:** ML/CNN NER, semantic/LLM classification, governance UI, Purview sync, dashboards, alerting, multi-workspace scale.
**Acceptance:** documented precision/recall on a synthetic set with **0 false-positive-trap hits**; metadata-only run needs no data access; no raw values in logs; idempotent writes. Full criteria in [10](10-testing-strategy.md) / [12](12-prioritized-backlog.md).

## Top risks

1. **Premise/platform mismatch** — no existing Fabric/Spark; confirm Q0 before building.
2. **pandas→Spark performance** — CNN cost + driver-memory/`collect()` misuse; sample-first, native-expr, `mapInPandas`.
3. **Accuracy** — false positives on look-alikes; mitigated by validators + conflicting-evidence penalties.
4. **The profiler becoming a PHI honeypot** — masked evidence, RLS, short retention, no-raw-logging.
5. **Compliance overreach** — advisory classification only, never a legal determination; human approval for label changes.

## Proposed delivery phases (see [11])

**0** Assessment ✅ · **1** MVP privacy profiler (L) · **2** Enterprise rules + review (L) · **3** Scale + automation + dashboards (XL) · **4** Governance/Purview integration (L) · **5** Advanced/AI + re-identification (XL). Critical path: 0→1→2.

---

## Document index

| # | Document | Purpose |
|---|---|---|
| — | [README.md](README.md) | This executive summary + navigation |
| 01 | [01-codebase-inventory.md](01-codebase-inventory.md) | Full component inventory of both projects |
| 02 | [02-current-architecture.md](02-current-architecture.md) | As-is architecture + runtime + dependency Mermaid diagrams |
| 03 | [03-existing-capabilities.md](03-existing-capabilities.md) | Business + technical capabilities that exist today |
| 04 | [04-reusability-assessment.md](04-reusability-assessment.md) | Reuse-as-is / extend / refactor / rebuild per capability |
| 05 | [05-gap-and-technical-debt-analysis.md](05-gap-and-technical-debt-analysis.md) | Gaps, security weaknesses, tech debt, perf risks (severity/effort) |
| 06 | [06-phi-pii-requirements.md](06-phi-pii-requirements.md) | Six-layer detection design + PII/PHI scope |
| 07 | [07-proposed-solution-architecture.md](07-proposed-solution-architecture.md) | Target modular architecture + Fabric/Spark integration diagrams |
| 08 | [08-metadata-and-output-model.md](08-metadata-and-output-model.md) | Parameters, sampling, metadata tables, scoring, output schema |
| 09 | [09-security-and-privacy-design.md](09-security-and-privacy-design.md) | Threat model + mandatory privacy/security controls |
| 10 | [10-testing-strategy.md](10-testing-strategy.md) | Unit/integration/regression/perf/security + synthetic dataset |
| 11 | [11-delivery-roadmap.md](11-delivery-roadmap.md) | Phased roadmap with scope/deps/risks/acceptance/effort |
| 12 | [12-prioritized-backlog.md](12-prioritized-backlog.md) | Epic-grouped backlog + critical path |
| 13 | [13-future-capability-catalog.md](13-future-capability-catalog.md) | Post-MVP capability menu with existing-support rating |
| 14 | [14-decision-log.md](14-decision-log.md) | 15 architectural decisions with recommendations |
| 15 | [15-open-questions.md](15-open-questions.md) | Blocking/important/non-blocking questions + assumptions |

---

## Engineering principles honored

Inspect-before-propose · reuse-before-rebuild · verified-vs-assumed separated · no raw PHI/PII exposure · metadata-first · minimize source access · native Spark over UDFs · thin notebooks · testable modules · externalized rules · version everything · explainable classifications · full auditability · idempotent execution · Fabric-first but portable · **no legal-compliance claims** · no external AI without authorization · **no destructive changes / no production code in this phase**.

> **Next prompt:** implement **only the approved MVP** ([12] P0 items on the critical path), after confirming Q0 and the other 🔴 questions in [15].
