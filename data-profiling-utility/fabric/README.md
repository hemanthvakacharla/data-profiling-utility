# Microsoft Fabric notebook suite (Data Profiling Utility)

Five Spark notebooks that run the profiling workload inside a Fabric workspace,
plus the backend-side executor that submits them
(`api/dpu/fabric/executor.py`).

> **NOTHING HERE HAS EVER BEEN EXECUTED AGAINST A REAL FABRIC WORKSPACE.**
> It is written to spec. See [What is UNVERIFIED](#what-is-unverified) before
> trusting any of it. Every notebook repeats its own assumptions in its header
> cell.

| Notebook | Does |
|---|---|
| `notebooks/01_metadata_refresh.ipynb` | Catalog metadata only (no table data) → the `profiling_*_metadata` Delta tables |
| `notebooks/02_single_table_profiling.ipynb` | One table: sampling/full scan, statistics, data quality, optional PHI/PII |
| `notebooks/03_multi_table_profiling.ipynb` | A `table_list`, isolated per table, bounded parallelism, `retry_failed` |
| `notebooks/04_all_tables_profiling.ipynb` | Every eligible object, batched + checkpointed, resumable |
| `notebooks/05_phi_pii_profiling.ipynb` | Reusable PHI/PII pass → `profiling_sensitive_finding` |

Composition, so the profiling logic exists once: **04 → 03 → 02**, each level
calling the next with `mssparkutils.notebook.run(...)`. 05 stands alone (02 also
runs the same detection inline when `phi_pii_enabled=True`, using the sample it
already holds rather than re-reading the table).

## 1. Import into a workspace

1. Fabric portal → your workspace → **New → Import notebook** → upload the five
   `.ipynb` files from `fabric/notebooks/`. (Equivalent: the Fabric REST
   *Create item* API with the notebook payload, or `fabric-cli`.)
2. Keep the names exactly as the files are named — 03 and 04 invoke their child
   notebooks **by name** (`CHILD_NOTEBOOK` at the top of the run cell):
   `02_single_table_profiling`, `03_multi_table_profiling`.
3. Attach the lakehouse (below) to every notebook.
4. Publish the engine to the workspace environment (see step 3 of §2), or
   uncomment the `%pip install phi-pii-profiler` line in 02/05 — in Fabric a
   `%pip` magic must be in the **first** cell, because it restarts the Python
   session.

## 2. Lakehouse + engine

1. **Attach one lakehouse** to all five notebooks (notebook → *Lakehouses* →
   *Add* → set as default). All `profiling_*` Delta tables are written there.
   The `lakehouse_id` parameter is informational only: a notebook cannot attach
   its own default lakehouse from a parameter.
2. If your lakehouse uses schemas, set `output_schema` (e.g. `dpu`); leave it
   `None` for unqualified table names.
3. Build the engine wheel from `standalone-phi-pii-profiler/` and add it to a
   Fabric **Environment** attached to the workspace, so `phi_pii_profiler`
   imports in 02 and 05. The notebooks reuse `MetadataDiscovery`-style catalog
   queries, `Orchestrator`, `masking`, `config.load_config/load_rules` — no
   detection logic is reimplemented in Spark.
4. Create the credential-free connection registry the notebooks read
   (`profiling_connection`: `connection_id`, `server`, `database`) or set
   `spark.dpu.sourceServer` on the pool. **It holds no passwords or tokens** —
   see §5.

## 3. Point the backend at the notebooks

Settings live in `api/dpu/config.py` (env prefix `DPU_`), all optional and
all defaulted off:

```bash
DPU_FABRIC_ENABLED=true
DPU_FABRIC_WORKSPACE_ID=<workspace guid>
DPU_FABRIC_LAKEHOUSE_ID=<lakehouse guid>
DPU_FABRIC_NOTEBOOK_IDS='{"01_metadata_refresh":"<item guid>","02_single_table_profiling":"<item guid>","03_multi_table_profiling":"<item guid>","04_all_tables_profiling":"<item guid>","05_phi_pii_profiling":"<item guid>"}'
```

Get each item guid from the notebook URL in the portal
(`.../synapsenotebooks/<itemId>`) or from the Fabric *List items* API.

```python
from dpu.fabric import get_executor

executor = get_executor(settings, token_provider=lambda: acquire_fabric_token())
job_id = executor.submit("02_single_table_profiling", {"run_id": run_id, ...})
executor.get_status(job_id)   # {"status": "created|running|completed|failed|cancelled", ...}
executor.cancel(job_id)
```

With `fabric_enabled` false, no workspace id, or no `token_provider`,
`get_executor` returns the **`DryRunExecutor`** — no network, submissions kept
in memory, first poll reports `completed`. That is the default, so the app and
the tests run with no workspace at all.

## 4. Parameter reference

Every notebook declares the same parameter block (first code cell, tagged
`parameters`). Unused ones are ignored.

| Parameter | Type | Default | Meaning |
|---|---|---|---|
| `request_id` | str | `None` | Backend request that created the run; defaults to `run_id` |
| `run_id` | str | `None` | Profiling run id; generated if absent. All child notebooks share it |
| `execution_mode` | str | per notebook | `metadata_refresh` / `single_table` / `multi_table` / `all_tables` / `phi_pii` |
| `workspace_id` | str | `None` | Informational (the notebook already runs in its workspace) |
| `lakehouse_id` | str | `None` | Informational; writes go to the **attached** lakehouse |
| `source_connection_id` | str | `None` | Key into the `profiling_connection` registry; stored on every output row |
| `database_name` | str | `None` | Source database |
| `schema_name` | str | `None` | Source schema (scope narrowing / single table) |
| `table_name` | str | `None` | Single table (02, 05) |
| `table_list` | list | `[]` | `[{"schema_name":"dbo","table_name":"t"}]` (preferred) or `["dbo.t"]` |
| `scope_type` | str | `table` | `database` / `schema` / `table` / `table_list` / `all` |
| `profiling_mode` | str | `sample` | `sample` or `full` |
| `sample_percentage` | float | `10.0` | `TABLESAMPLE (n PERCENT)` — page-based, approximate |
| `max_rows` | int | `200000` | Hard `TOP (n)` cap per table, applied even for `full_scan` |
| `full_scan` | bool | `False` | Overrides `profiling_mode`/`sample_percentage` (still capped by `max_rows`) |
| `phi_pii_enabled` | bool | `True` | Run the PHI/PII pass inside 02 |
| `requested_by` | str | `None` | Audit only |
| `correlation_id` | str | `None` | Ties rows to the backend LamLog correlation id |
| `batch_size` | int | `25` | Tables per batch/checkpoint (04) |
| `max_parallelism` | int | `4` | Concurrent child notebooks (03), clamped to 16 |
| `retry_failed` | bool | `False` | Re-process only `status='failed'` rows for this `run_id` |
| `output_schema` | str | `None` | Delta schema prefix; `None` = unqualified names |

**No password, token, key or connection string is ever a parameter.** The
notebooks authenticate with the Fabric/Spark runtime identity, and the executor
additionally strips any secret-shaped key before submitting
(`_FORBIDDEN_PARAMS`).

## 5. Output tables

Metadata tables mirror `api/dpu/metadata/store.py` **column for column**:

| Table | Merge key |
|---|---|
| `profiling_database_metadata` | `connection_id, database_name` |
| `profiling_schema_metadata` | `connection_id, database_name, schema_name` |
| `profiling_object_metadata` | `connection_id, database_name, schema_name, object_name` |
| `profiling_column_metadata` | + `column_name` |
| `profiling_metadata_refresh_run` | `refresh_id` |

Result tables are **new** — the backend keeps runs in memory today, so there was
no existing schema to mirror:

| Table | Merge key | Note |
|---|---|---|
| `profiling_request` | `run_id` | Status + counters + `batches_completed` checkpoint |
| `profiling_table_result` | `run_id, schema_name, table_name` | Per-table status; the retry/resume source of truth |
| `profiling_column_result` | + `column_name` | Statistics, data quality, classification (field names follow the engine's `ColumnResult`) |
| `profiling_sensitive_finding` | + `column_name` | Masked evidence only |
| `profiling_error` | append-only | `error_code` + `safe_error_message`, scrubbed of secrets and PHI |

**Sensitive data never lands in these tables.** Findings carry
`masked_evidence` (structure only: digits → `9`, letters → `X`) and
`pattern_summary` (percentages). `min_value`/`max_value` are kept only for
numeric/date columns; for text they are dropped, because they would be real
values. Detection is probabilistic — rows are written `review_status='PENDING'`
for a human to confirm.

## 6. Required permissions

| Identity | Needs |
|---|---|
| Notebook runtime identity (workspace MI or submitting user) | `db_datareader` (or `SELECT`) on the source database; `VIEW DEFINITION` for `INFORMATION_SCHEMA`; `VIEW DATABASE STATE` for `sys.partitions` row counts (optional — skipped with an error row if denied) |
| Notebook runtime identity | Write access to the attached lakehouse (Contributor on the workspace) |
| Backend service principal (executor) | Fabric **Contributor** on the workspace (to run job instances); token audience `https://api.fabric.microsoft.com` with `Item.Execute.All` |
| Network | Fabric Spark pool must reach the source (firewall rule / private endpoint / on-prem gateway) |

## What is UNVERIFIED

Everything below was written from documentation and the existing codebase and
has **never been executed**:

1. **All five notebooks.** No Fabric workspace, no Spark session, no source
   database was available. Syntax and notebook JSON are validated; runtime
   behaviour is not.
2. **JDBC access to the source** — URL shape, the `accessToken` option name for
   the bundled SQL Server connector, and the
   `mssparkutils.credentials.getToken("https://database.windows.net/")`
   audience. If your workspace uses a different pattern (Fabric *Connections*,
   an on-prem gateway, or a lakehouse shortcut), replace the `read_source()`
   cell — it is the single seam.
3. **`mssparkutils` availability and signatures**: `notebook.run(name, timeout,
   params)` and `notebook.exit(str)`. `notebook.runMultiple` is the documented
   alternative for fan-out in 03 and is untested here.
4. **The Fabric REST calls** in `executor.py`: the job-instances submit body
   (`executionData.parameters`, `executionData.defaultLakehouse`), the
   `Location` header carrying the job instance id, the exact `status` strings,
   and the `/cancel` sub-resource. Unknown states deliberately map to `running`
   so a new state never looks terminal.
5. **`TABLESAMPLE (n PERCENT)`** is page-based: it can return 0 rows for small
   tables and never returns exactly n%.
6. **MERGE semantics** — the `<=>` null-safe join and `UPDATE SET *` /
   `INSERT *` require Delta on Fabric Runtime 1.2+.
7. **Performance / scale.** No batch size, parallelism or driver cap
   (`_DRIVER_ROW_CAP = 5000`, `_PHI_SAMPLE_CAP = 500`) has been tuned against a
   real workload. Treat the defaults as starting points.
8. **Deleted objects are not tombstoned.** 01 upserts with `active_flag = 1`
   and never marks vanished objects inactive.
9. The result-table schemas are a proposal; nothing in the backend reads them
   yet.

## Keeping the notebooks in sync

The `Shared DPU helpers` cell (quoting, Delta writers, error rows, `finish()`)
is byte-identical in all five notebooks on purpose: a Fabric notebook must run
standalone, without a wheel or a `Files/` mount. Edit one → edit all five.
