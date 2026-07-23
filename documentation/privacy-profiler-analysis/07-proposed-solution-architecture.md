# 07 — Proposed Solution Architecture

> Target: a **modular, notebook-orchestrated `privacy_profiler`** that runs primarily in **Microsoft Fabric (Python + PySpark)**, reuses the Capital One `dataprofiler` detectors, and stays portable to Databricks / local Spark / pandas. Design principles from the master prompt (thin notebooks, testable modules, externalized rules, metadata-first, native Spark over UDFs, no raw-value exposure, explainable + auditable + idempotent).

## 1. Guiding decisions (see [14](14-decision-log.md) for full rationale)

- **Packaged Python library + thin notebooks** — notebooks orchestrate; logic lives in `src/privacy_profiler/`.
- **Reuse `dataprofiler` detectors** (regex + column-name are pure-Python, no TF — ideal for Spark). CNN labeler is optional/gated.
- **Portable core / Fabric adapter** — an `Engine` abstraction with `SparkEngine` and `PandasEngine` backends so the same detectors run on Fabric, Databricks, or locally.
- **Externalized versioned YAML rules**; **Delta result + metadata tables**; **masked evidence only**.

## 2. Repository structure (aligned to existing conventions)

```
privacy_profiler/
├── notebooks/
│   ├── 01_run_privacy_profiling.py        # thin orchestrator (Fabric notebook)
│   ├── 02_review_classification_results.py
│   ├── 03_manage_privacy_rules.py
│   └── 04_publish_privacy_report.py
├── src/privacy_profiler/
│   ├── config/          # layered config: notebook params → YAML → Key Vault
│   ├── connectors/      # Lakehouse, Warehouse, Delta, file, S3, URL  (wraps dataprofiler.data_readers)
│   ├── discovery/       # workspace/lakehouse/table/column enumeration + schema
│   ├── profiling/       # stats via dataprofiler.profilers  (+ entropy, char-composition)
│   ├── detectors/       # layer1 column_name / layer2 regex / layer3 stats / layer6 cross_column
│   ├── validators/      # layer5 domain validators (luhn, ssn, npi, routing, geo, codesets)
│   ├── classifiers/     # layer4 semantic (rules first; pluggable ML/LLM later) + taxonomy
│   ├── scoring/         # transparent confidence + privacy-risk model
│   ├── sampling/        # random/stratified/partition-aware/deterministic
│   ├── governance/      # review, overrides, feedback, exceptions, versioning
│   ├── reporting/       # JSON/HTML (reuse VQ8 report) + Power BI datasets
│   ├── persistence/     # Delta metadata + result writers (idempotent, run_id-keyed)
│   ├── security/        # masking/hashing, secret access, redaction (reuse VQ8 utils/security)
│   ├── logging/         # structured, PII-safe (reuse VQ8 audit pattern + dp_logging)
│   └── orchestration/   # Engine abstraction (SparkEngine / PandasEngine), run driver
├── rules/               # pii_patterns.yaml, phi_patterns.yaml, synonyms.yaml,
│                        # regulations.yaml, validation.yaml, scoring_weights.yaml, custom_classifications.yaml
├── tests/{unit,integration,regression,performance,security}/
├── examples/  deployment/  documentation/
```

## 3. Proposed component architecture

```mermaid
flowchart TD
    subgraph NB["notebooks/ (thin orchestration)"]
        N1[01_run_privacy_profiling]
        N2[02_review_results]
        N3[03_manage_rules]
        N4[04_publish_report]
    end

    subgraph CFG["config + rules"]
        CONF[config/ layered]
        RULES["rules/*.yaml (versioned)"]
        KV[Key Vault secrets]
    end

    subgraph DISC["discovery + connectors"]
        DC["connectors/ (Lakehouse/Warehouse/Delta/S3/URL)"]
        EN[discovery/ enumerate tables+columns+schema]
    end

    subgraph SAMP["sampling/"]
        SM[metadata-first · random/stratified/partition-aware · deterministic]
    end

    subgraph DET["detection layers (reuse dataprofiler)"]
        L1["L1 column_name (extend ColumnNameModel)"]
        L2["L2 regex (reuse RegexModel + YAML)"]
        L3["L3 stats (dataprofiler.profilers + entropy)"]
        L5["L5 validators (Luhn/SSN/NPI/geo/codesets)"]
        L4["L4 semantic (rules→pluggable ML/LLM)"]
        L6["L6 cross-column quasi-identifiers"]
    end

    subgraph SCORE["scoring/ + classifiers/"]
        SC[transparent confidence + privacy-risk]
        TAX["taxonomy + regulations.yaml (HIPAA/GDPR/CCPA/PCI)"]
    end

    subgraph OUT["persistence + reporting + governance"]
        PW["persistence/ Delta result+metadata (run_id)"]
        GV[governance/ review·override·history·feedback]
        RP["reporting/ JSON·HTML·Power BI"]
    end

    ENG["orchestration/ Engine (SparkEngine / PandasEngine)"]

    N1 --> ENG
    CONF & RULES & KV --> ENG
    ENG --> DC --> EN --> SM
    SM --> L1 & L2 & L3
    L2 --> L5
    L1 & L2 & L3 & L5 --> L4 --> L6
    L1 & L2 & L3 & L4 & L5 & L6 --> SC --> TAX
    SC & TAX --> PW --> RP
    PW --> GV
    N2 --> GV
    N3 --> RULES
    N4 --> RP
```

## 4. Runtime flow (a privacy-profiling run)

```mermaid
sequenceDiagram
    participant NB as 01_run notebook
    participant Cfg as config
    participant Eng as SparkEngine
    participant Disc as discovery
    participant Samp as sampling
    participant Det as detectors (per partition)
    participant Score as scoring
    participant Del as Delta persistence

    NB->>Cfg: resolve params + load rules(version)
    NB->>Eng: start_run(run_id, scope)
    Eng->>Disc: enumerate tables+columns (metadata only)
    Disc->>Det: L1 column-name analysis (NO value access)
    Note over Det: metadata-first: name-only classification returns here if include_value_analysis=false
    Eng->>Samp: sample values (deterministic, partition-aware, capped)
    Samp->>Det: L2 regex + L3 stats (native Spark expr / mapInPandas)
    Det->>Det: L5 validators, L4 semantic, L6 cross-column
    Det->>Score: evidence per column
    Score->>Score: confidence + privacy-risk + regulation tags
    Score->>Del: idempotent write (run_id, rule_version, code_version)
    Del-->>NB: run summary (counts by classification)
    Note over Eng: failures: per-table try/except → error table;<br/>checkpoint per table → resumable; idempotent by (run_id, table, column)
```

## 5. How detectors run on Spark (the key portability mechanism)

```mermaid
flowchart LR
    subgraph Spark["SparkEngine (Fabric/Databricks)"]
        direction TB
        A["Delta table"] --> B["sample + select columns"]
        B --> C{"detector type"}
        C -->|regex/stats| D["native Spark SQL functions<br/>(rlike, length, approx_count_distinct)"]
        C -->|column-name| E["driver-side rapidfuzz on schema<br/>(no data access)"]
        C -->|ML CNN (optional)| F["mapInPandas: broadcast model<br/>once per executor, batch predict"]
        D & E & F --> G["evidence rows"]
    end
    subgraph Pandas["PandasEngine (local/small)"]
        H["DataFrame"] --> I["dataprofiler Profiler + DataLabeler as-is"]
    end
```

**Rules:**
- **Column-name (L1)** runs on the **schema only** — driver-side, zero data access, cheapest, always available.
- **Regex (L2)** and **stats (L3)** run as **native Spark expressions** where possible (`rlike`, `length`, `approx_count_distinct`, `min/max`) — avoids Python UDF overhead (master principle #7).
- **ML CNN (L4/optional)** only via `mapInPandas` with the model broadcast **once per executor**, gated behind `include_value_analysis` + sampling. Never `collect()` the table to the driver.
- The **same detector interfaces** back onto `PandasEngine` for local dev/tests, reusing `dataprofiler` unmodified.

## 6. Integration with the existing framework

```mermaid
flowchart TD
    subgraph Existing["Reused as-is / extended"]
        DP["dataprofiler.labelers.RegexModel + ColumnNameModel"]
        DPP["dataprofiler.profilers (+entropy)"]
        DPR["dataprofiler.data_readers (file/S3/URL)"]
        VQS["VQ8 utils/security.py + audit.py + healthcare regexes"]
    end
    subgraph New["privacy_profiler (net-new)"]
        ENGINE[orchestration Engine]
        SCOREN[scoring + taxonomy]
        GOVN[governance/review]
        PERSN[Delta persistence + lineage]
        RULESN[versioned YAML rules]
    end
    DP --> ENGINE
    DPP --> ENGINE
    DPR --> ENGINE
    VQS --> New
    ENGINE --> SCOREN --> PERSN --> GOVN
    RULESN --> ENGINE
```

## 7. Regulatory classification model (design)

Configurable taxonomy in `rules/regulations.yaml`, applied by `classifiers/`:

- **Sensitivity classes:** Direct PII · Indirect PII · Sensitive PII · PHI · Financial · Authentication credential · Biometric · Location · Device/online identifier · Quasi-identifier · Non-sensitive · Unknown/requires-review.
- **Regulatory tags (advisory, many-to-many):** HIPAA (+ Safe-Harbor 18 identifiers) · GDPR personal / special-category · CCPA/CPRA · PCI · enterprise-custom.
- Every sensitive_type (e.g. `MRN`, `SSN`, `EMAIL`) maps to ≥1 sensitivity class and ≥0 regulation tags. **Advisory only — not a legal determination** (repeated in output + report).

## 8. Module contract summary

For each `src/privacy_profiler/` module: **responsibility · inputs · outputs · interface · deps · error-handling · logging · tests**.

| Module | Responsibility | Inputs | Outputs | Key interface | Errors | Logging | Tests |
|---|---|---|---|---|---|---|---|
| `config/` | Resolve layered config | notebook params, YAML, Key Vault | `RunConfig` | `load_config()` | validate → fail fast | config hash only | unit: validation |
| `connectors/` | Read sources | source_type, path/table | Spark/pandas frame + schema | `read(scope)` | connection retry/backoff | source id, row counts | integration: Delta/CSV |
| `discovery/` | Enumerate scope | workspace/lakehouse/pattern | table/column list + schema | `enumerate()` | skip+log missing | table/col counts | unit: pattern match |
| `profiling/` | Column stats | frame | stats dict | `profile(col)` | per-col try/except | no values | unit vs dataprofiler |
| `detectors/` | Layers 1/2/3/6 | schema/values/stats | evidence[] | `detect(ctx)` | isolate per detector | rule ids, counts | unit per detector |
| `validators/` | Layer 5 | candidate values | pass/fail | `validate(v)` | return False on error | no values | unit: Luhn/SSN/etc |
| `classifiers/` | Layer 4 + taxonomy | context | (label, class, regs) | `classify(ctx)` | fallback Unknown | no raw values | unit: mapping |
| `scoring/` | Confidence + risk | evidence | scores | `score(evidence)` | deterministic | factors only | unit: math |
| `sampling/` | Minimize access | frame, policy | sample | `sample(frame)` | cap enforced | sizes only | unit: determinism |
| `governance/` | Review/override | user actions | history rows | `apply_review()` | append-only | user, action | integration |
| `persistence/` | Write results | scored rows | Delta tables | `write(run_id)` | idempotent upsert | run id, counts | integration |
| `reporting/` | Reports | result tables | JSON/HTML/PBI | `publish()` | — | — | snapshot |
| `security/` | Mask/hash/secrets | values | masked evidence | `mask()`,`hash()` | fail-closed | none | unit: no leak |
| `orchestration/` | Drive run | config | run summary | `run()` | checkpoint+resume | run lifecycle | integration |

See [08](08-metadata-and-output-model.md) for tables/output schema, [09](09-security-and-privacy-design.md) for security controls, [10](10-testing-strategy.md) for test detail.
