# Standalone PHI/PII Profiler

A self-contained, **rule-based** command-line tool that connects to a **Microsoft Fabric SQL endpoint** with **Microsoft Entra MFA**, discovers metadata, safely samples a bounded number of values, and identifies probable **PHI** and **PII** columns with an explainable confidence score.

Built from scratch — **no** Capital One DataProfiler, VQ8, Presidio, TensorFlow, PyTorch, Spark, Databricks, or external LLM services. Only lightweight general-purpose Python packages.

**It never modifies source data, never stores raw samples, and never logs raw sensitive values.**

---

## Requirements

- Python **3.11+**
- **Microsoft ODBC Driver 18 for SQL Server**
  - macOS: `brew tap microsoft/mssql-release && brew install msodbcsql18`
  - Ubuntu/Debian: follow Microsoft's `msodbcsql18` apt instructions
  - Windows: install the ODBC Driver 18 MSI
- Access to a Fabric Warehouse or Lakehouse SQL analytics endpoint

## Installation

```bash
cd standalone-phi-pii-profiler
python3 -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
pip install -e .
```

## Quick start

```bash
# 1. Validate configuration and rule files (no connection made)
python -m phi_pii_profiler validate-config

# 2. Authenticate (opens a browser for Entra MFA) and verify connectivity
python -m phi_pii_profiler connection-test \
  --server "example.datawarehouse.fabric.microsoft.com" \
  --database "HealthcareWarehouse"

# 3. Scan
python -m phi_pii_profiler scan \
  --server "example.datawarehouse.fabric.microsoft.com" \
  --database "HealthcareWarehouse" \
  --schema "claims" \
  --sample-rows 500 \
  --output "./output"
```

## Commands

| Command | Purpose |
|---|---|
| `--help` | Show all commands and flags |
| `validate-config` | Validate `config/*.yaml` and security invariants |
| `connection-test` | Entra MFA sign-in + `SELECT 1` connectivity check |
| `discover` | List schemas/tables/columns (**metadata only — reads no values**) |
| `scan` | Full detection pipeline + reports |

### Common usage

```bash
# See the plan without connecting to anything
python -m phi_pii_profiler scan --server S --database D --dry-run

# Metadata-only scan: classify from column names, never read a value
python -m phi_pii_profiler scan --server S --database D --metadata-only

# Column-name analysis only (no value sampling)
python -m phi_pii_profiler scan --server S --database D --name-analysis-only

# Single table, include views, larger sample, overwrite prior run
python -m phi_pii_profiler scan --server S --database D \
  --schema claims --table member_claims --include-views \
  --sample-rows 1000 --confidence-threshold 60 \
  --output ./output --overwrite

# Sign in with the Azure CLI instead of an interactive browser
az login
python -m phi_pii_profiler scan --server S --database D --auth-mode azure_cli
```

### Flags

`--all` `--schema` `--table` `--column` `--include-views` `--metadata-only` `--name-analysis-only` `--dry-run` `--sample-rows` `--confidence-threshold` `--output` `--overwrite` `--server` `--database` `--auth-mode`

## How detection works

Six layers, cheapest and least-invasive first:

1. **Column-name analysis** — normalizes `PatientFirstName` / `patient_first_name` / `pt_fname` / `memberDOB` into tokens, then exact + fuzzy (rapidfuzz) matching against `config/column_names.yaml`. Runs on metadata alone.
2. **Bounded sampling** — only if value analysis is requested and the column is eligible.
3. **Regex detection** — patterns from `config/pii_patterns.yaml` / `phi_patterns.yaml`, gated by a minimum match percentage.
4. **Validators** — Luhn (credit card), NPI check digit, ABA routing checksum, SSN structural rules, email, phone (`phonenumbers`), IP (`ipaddress`), date plausibility, ICD-10/CPT **format** checks.
5. **Statistics** — length, uniqueness, null %, character composition, date-parse rate, masked pattern summary.
6. **Cross-column context** — quasi-identifier combinations (e.g. `PATIENT_ID + DIAGNOSIS`) raise table-level risk, using metadata and per-column results only.

### Two scoring rules that keep false positives down

- **A regex match alone can never confirm a classification.** Regex evidence only counts when corroborated by a column-name match *or* a passing validator — so a validator-less "any 8–20 alphanumerics" ID pattern can't self-classify a random numeric column.
- **Value-only matches are capped below the confirm threshold.** A column with no supporting name tops out in the *POSSIBLE* band and is surfaced for review, never auto-confirmed.

This is why a 9-digit `order_number` is not reported as an SSN, and a 10-digit `product_code` is not reported as an NPI.

### Confidence vs. privacy risk

Kept separate and both explainable. Confidence answers *"is this really that type?"*; privacy risk answers *"how bad if it leaked?"*

```
Confidence 85:
+30 exact column-name match for SSN; +20 100% regex match;
+10 high value-match percentage; +20 ssn validator passed (100%);
+5 datatype/composition consistent
```

Bands: `90–100` extremely likely · `75–89` high · `50–74` probable (review) · `25–49` possible · `0–24` unlikely.
Risk levels: `CRITICAL` `HIGH` `MEDIUM` `LOW` `INFORMATIONAL`.

## Output

Written to `output/<run_id>/`:

| File | Contents |
|---|---|
| `column_results.csv` | One row per column, all fields |
| `column_results.json` | Same, as JSON |
| `table_summary.json` | Table-level quasi-identifier findings |
| `report.html` | Self-contained HTML report (no external assets) |
| `run_manifest.json` | Run metadata, versions, skipped columns |

Every row carries `classification`, `sensitive_type`, `confidence_score`, `confidence_band`, `privacy_risk_level`, `detection_methods`, `matched_rule_ids`, `evidence_summary`, `recommended_action`, `rule_version`, `application_version`. **No raw values appear in any artifact.**

## Configuration

All rules are externalized in `config/` — edit YAML, not Python:

| File | Purpose |
|---|---|
| `default.yaml` | Connection, auth, scan scope, sampling, thresholds, security, output |
| `column_names.yaml` | Column-name synonyms per sensitive type |
| `pii_patterns.yaml` / `phi_patterns.yaml` | Regex patterns + validators + thresholds |
| `scoring.yaml` | Weights, penalties, bands, risk levels, recommended actions |
| `exclusions.yaml` | Types/columns never sampled |

See `examples/config.local.yaml`. Secrets never belong in config — authentication is interactive Entra or Azure CLI.

## Security model

- **Bounded queries only.** Every value query is `SELECT TOP (n) [col] ... WHERE [col] IS NOT NULL` with a hard row cap. A query guard rejects wildcards, multiple statements, comments, and all DDL/DML (`DROP`/`DELETE`/`UPDATE`/`INSERT`/`ALTER`/`TRUNCATE`/`MERGE`/`EXEC`/`CREATE`/`GRANT`/`REVOKE`/`DENY`). User-supplied SQL is never accepted.
- **Safe identifiers.** Schema/table/column names are validated and bracket-quoted; injection attempts are rejected, not escaped.
- **No raw values retained.** Samples are used transiently for aggregates, then discarded. `store_raw_values` is forced false.
- **Redacted logging.** A logging filter scrubs SSNs, emails, phones, card numbers, tokens, and connection-string passwords.
- **Tokens never leak.** The access token is packed straight into the ODBC attribute; its `repr`/`str` are redacted, and it is never logged, stored, or written to output.
- **Never sampled:** `varbinary`, `binary`, `image`, `geography`, `geometry`, `xml`, `timestamp`, and anything in `exclusions.yaml`.
- **Read-only.** The tool never modifies source data or permissions.

## Testing

```bash
pytest                                            # all tests
pytest tests/security -q                          # security suite
pytest --cov=phi_pii_profiler --cov-report=term-missing
ruff check .
mypy src
```

Suites: `tests/unit` (validators, detectors, scoring, config, metadata, auth, reporting, CLI), `tests/security` (query guard, no-raw-values canaries, sampling bounds), `tests/regression` (end-to-end accuracy against the synthetic corpus).

Regenerate synthetic data (fake values only, includes deliberate false-positive traps):

```bash
python scripts/generate_synthetic_data.py --rows 300 --seed 42
```

## Known limitations

- **Rule-based only.** Detection is column names + regex + validators + statistics. It has no semantic understanding and will miss types not described in `config/`.
- **Free-text PHI is not extracted.** A clinical-notes column may be flagged by name, but PHI *inside* prose is not detected (no NER in this MVP).
- **International identifiers are limited.** Patterns and validators are US-centric (SSN, NPI, ICD-10/CPT, ABA routing, US phone defaults).
- **Sampling means uncertainty.** Results describe the sampled rows, not the whole table; rare sensitive values in an unsampled tail can be missed.
- **Format validation ≠ real identifier.** ICD-10/CPT/HCPCS checks are format-only and do **not** confirm a code exists in a real code set.
- **False positives and negatives both occur.** Value-only matches are deliberately capped as *possible*, and generic ID columns are penalized — this trades some recall for precision. Review the *possible*/*probable* bands.
- **Not a legal compliance determination.** This is a technical classification and risk-identification aid. Results may require privacy, security, compliance, or legal review before any decision.
