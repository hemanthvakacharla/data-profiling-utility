# 02 — Current Architecture

> Diagrams use **actual component names** from the workspace. Two independent systems are documented separately.

---

## A. Project A — Capital One DataProfiler (library)

### A.1 Component architecture

```mermaid
flowchart TD
    subgraph Sources["Data Sources"]
        F[Local file CSV/JSON/Parquet/AVRO/Text]
        U[HTTP/HTTPS URL - 1GB cap]
        S3[Amazon S3 via boto3]
        M[In-memory DataFrame/list/dict]
    end

    subgraph Readers["data_readers/"]
        DATA["Data() factory - auto-detect"]
        CSVD[CSVData]
        JSOND[JSONData]
        PARQ[ParquetData]
        AVRO[AVROData]
        TXT[TextData]
        GRAPH[GraphData]
        DU["data_utils - encoding, reservoir, S3Helper"]
    end

    subgraph Profilers["profilers/"]
        PB["Profiler / StructuredProfiler"]
        OPT[ProfilerOptions - per-inspector toggles]
        NUM[NumericStatsMixin]
        CAT[CategoricalColumn]
        DTC[DateTimeColumn]
        TXTC[TextColumn]
        DLC["DataLabelerColumn - confidence output"]
        COMP[column_profile_compilers]
    end

    subgraph Labelers["labelers/"]
        DL["DataLabeler factory"]
        RE["RegexModel - re+numpy, no ML"]
        CNN["CharacterLevelCnnModel - TF/Keras"]
        COLN["ColumnNameModel - rapidfuzz"]
        RES["resources/labelers/*/ - .keras + label_mapping"]
    end

    subgraph Out["Outputs"]
        REP["profile.report() JSON"]
        JE["ProfileEncoder/Decoder"]
        GR["reports/graphs.py - matplotlib"]
        VAL["validators/ Validator"]
    end

    F & U & S3 & M --> DATA
    DATA --> CSVD & JSOND & PARQ & AVRO & TXT & GRAPH
    CSVD --> DU
    DATA --> PB
    OPT --> PB
    PB --> NUM & CAT & DTC & TXTC & DLC
    DLC --> DL
    DL --> RE & CNN & COLN
    RE & CNN & COLN --> RES
    NUM & CAT & DTC & TXTC & DLC --> COMP
    COMP --> REP --> JE
    PB --> GR
    REP --> VAL
```

### A.2 Runtime flow (a profiling job)

```mermaid
sequenceDiagram
    participant User
    participant Data as Data() factory
    participant Reader as CSVData/Parquet/...
    participant Profiler as StructuredProfiler
    participant Labeler as DataLabeler
    participant Report

    User->>Data: Data("file.csv") 
    Data->>Data: try is_match JSON→Graph→CSV→Parquet→AVRO→Text
    Data->>Reader: instantiate + detect_file_encoding
    Reader->>Reader: reservoir sample (sample_nrows, seeded for CSV)
    Reader-->>User: pandas DataFrame
    User->>Profiler: Profiler(data, options=ProfilerOptions())
    loop each column
        Profiler->>Profiler: numeric/categorical/datetime/text stats
        Profiler->>Labeler: predict(values)
        Labeler->>Labeler: regex + CNN + (column name)
        Labeler-->>Profiler: data_label + avg_predictions (confidence)
    end
    Profiler->>Report: report(output_format=compact)
    Report-->>User: JSON {global_stats, data_stats[]}
    Note over Profiler: Failure handling: per-column try/except;<br/>missing optional deps → RuntimeWarning, feature skipped
```

**Failure model [V]:** optional-dependency guards (`require_module`) degrade gracefully (feature returns `None` + warning). No retry/checkpoint/idempotency layer — a run either completes in-process or raises. No orchestration engine; the "job" is a Python process (script or notebook).

### A.3 Dependency diagram (module → module)

```mermaid
flowchart LR
    initpy["__init__.py"] --> data_readers
    initpy --> profilers
    initpy --> labelers
    initpy --> validators
    initpy --> reports
    initpy --> plugins
    profilers -->|DataLabelerColumn| labelers
    profilers -->|reads| data_readers
    labelers -->|weights/config| resources
    reports -->|reads profile| profilers
    data_readers --> data_utils
    data_utils --> boto3 & requests & chardet
    labelers --> tensorflow & rapidfuzz
    profilers --> scipy & numpy & pandas & HLL & datasketches
```

---

## B. Project B — VQ8 Data Profiler (web app)

### B.1 Component architecture

```mermaid
flowchart TD
    subgraph FE["web/ React 19 + Vite + Tailwind"]
        UF[UploadForm]
        RS[RunStatus]
        CT["ColumnTable - PHI Risk Flags badge"]
        CK[CandidateKeys]
        DL2[Downloads]
    end

    subgraph API["api/ FastAPI"]
        APP["app.py - CORS, size/security middleware"]
        RUN["routers/runs.py - single router"]
    end

    subgraph SVC["api/services/"]
        ING["ingest.py - UTF8/CRLF/delimiter/quoting + CSVParser"]
        TYP["types.py - TypeInferrer"]
        PROF["profile.py - Numeric/String/Date/Money/Code"]
        DIST["distincts.py - exact via SQLite spill"]
        KEYS["keys.py - candidate keys + dup detect"]
        QR["quality_rules.py - PHI/PII regex flags"]
        AUD["audit.py - PII-redacting log"]
        REP2["report.py - HTML"]
        PIPE["pipeline.py - orchestrator (bypassed)"]
    end

    subgraph STORE["Storage"]
        WS["storage/workspace.py - JSON per run dir"]
        FSV["/data volume: uploaded_file, normalized.csv"]
    end

    UF & RS & CT & CK & DL2 -->|HTTP| APP --> RUN
    RUN -->|inline process_file| ING --> TYP --> PROF
    RUN --> DIST & KEYS
    PROF --> QR --> AUD
    RUN --> REP2
    RUN --> WS --> FSV
    PIPE -.bypassed.-> ING
```

### B.2 Runtime flow (an upload + profile)

```mermaid
sequenceDiagram
    participant Browser
    participant API as routers/runs.py
    participant Sec as utils/security.py
    participant Proc as process_file (inline)
    participant Store as WorkspaceManager

    Browser->>API: POST /runs (create)
    API->>Store: mkdir runs/{uuid}, write metadata.json
    Browser->>API: POST /runs/{id}/upload (whole file in memory)
    API->>Sec: sanitize_filename + safe_gzip_decompress (10GB cap)
    API->>Proc: await process_file  (BLOCKS request, single worker)
    Proc->>Proc: ingest → type infer → profile → quality_rules (PHI flags)
    Proc->>Store: write normalized.csv + profile.json
    API-->>Browser: 202
    Browser->>API: GET /runs/{id}/profile  (polling)
    API-->>Browser: JSON incl. column_profiles[].phi_risk_flags
    Note over API: No auth — any client reads any run by UUID<br/>No rate limit (TODO). Sync processing = DoS surface
```

**Failure model [V]:** global `Exception` handler → generic 500 (`E_INTERNAL_ERROR`), full trace logged internally. Errors aggregated by `services/errors.py`. No queue/worker; profiling is synchronous inside the request handler on a single uvicorn worker.

---

## C. Combined end-to-end flow (as-is, adapted to actual code)

The master-prompt's canonical flow maps onto the workspace like this (⚠ = missing today):

```
Source Data            → A: Data() factory (file/URL/S3) · B: upload endpoint
Config & Metadata      → A: ProfilerOptions (no external config file) · B: env vars
Data Access Layer      → A: data_readers/ · B: services/ingest.py
Profiling Engine       → A: profilers/ · B: services/profile.py
DQ / Classification    → A: labelers/ (PII/NPI NER) · B: quality_rules.py (PHI regex)
Scoring & Results      → A: avg_predictions (confidence only) · B: phi_risk_flags
                          ⚠ no privacy-risk score, no regulatory mapping either side
Audit Tables & Reports → A: report() JSON + graphs · B: HTML report + audit.py
Alerts / Governance /  → ⚠ NONE in either project — no alerting, review workflow,
Remediation              overrides, lineage, or sensitivity-label integration
```

---

## D. Deployment & environment model (as-is) **[V]**

| Aspect | Project A | Project B |
|---|---|---|
| Packaging | PyPI wheel (versioneer) | Docker images (api + web) → ghcr.io |
| Runtime | in-process library (script/notebook) | docker-compose (api :8000 + web :4173) |
| Config | `set_seed` / `DATAPROFILER_SEED` / AWS env | env vars (`WORK_DIR`, `CORS_ORIGINS`, `MAX_UPLOAD_SIZE_GB`) |
| Persistence | none (returns objects) | file-based JSON per run dir on `/data` |
| Orchestration | none | none (sync request) |
| Distributed/Spark | **none** | **none** |

**Architectural takeaway:** both systems are single-node, in-process, non-distributed, non-orchestrated. The proposed Fabric/PySpark utility is a **greenfield distributed layer** that will *wrap and reuse* Project A's detection assets — not modify an existing Spark pipeline (there is none).
