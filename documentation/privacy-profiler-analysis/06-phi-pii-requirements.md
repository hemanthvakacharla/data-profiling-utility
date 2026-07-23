# 06 — PHI / PII Detection Requirements

> Status legend: **[V]** verified against workspace code · **[A]** assumption / design proposal · **[G]** gap (not present today)

This document defines the detection scope for the proposed `privacy_profiler` utility. It builds on capabilities that **already exist** in the workspace (see [03-existing-capabilities.md](03-existing-capabilities.md)) and marks everything net-new as a gap.

---

## 0. What already exists (grounding)

| Capability | Where | Coverage |
|---|---|---|
| ML entity labeler (structured) | `dataprofiler/labelers/character_level_cnn_model.py` + `resources/labelers/structured_model/` | **[V]** `ADDRESS, BAN, CREDIT_CARD, DATE, DATETIME, DRIVERS_LICENSE, EMAIL_ADDRESS, PERSON, PHONE_NUMBER, SSN, UUID, MAC_ADDRESS, URL, US_STATE, HASH_OR_KEY, QUANTITY, ORDINAL, INTEGER, FLOAT, TIME` |
| Regex labeler | `dataprofiler/labelers/regex_model.py` + `resources/labelers/regex_model/model_parameters.json` | **[V]** same entity set incl. `CITY, IPV4, IPV6` with real regex patterns |
| Column-name labeler (fuzzy) | `dataprofiler/labelers/column_name_model.py` (rapidfuzz `token_sort_ratio`) | **[V]** only 3 labels shipped: `ssn, name, address` |
| Healthcare regex flags | `data-profiler-main/api/services/quality_rules.py` | **[V]** `EMAIL, PHONE, SSN, ZIP5, ZIP+4, US_STATE, NPI` (Luhn), `ICD10_DX, ICD10_PCS, CPT` |
| Per-column confidence | `dataprofiler/profilers/data_labeler_column_profile.py` | **[V]** `avg_predictions`, `data_label_representation`, voting thresholds |

**Headline gap [G]:** neither codebase covers **healthcare PHI as first-class entity types** in the ML model (no MRN, member/subscriber ID, claim/encounter number, diagnosis text, medication, provider identifier beyond NPI regex), and neither implements a **regulatory taxonomy, confidence+risk scoring, or governance/review**. The VQ8 healthcare regexes exist but are isolated in a single 265-line module with no ML, no taxonomy, and no reuse of the Capital One labeler.

---

## 1. Design principle: never rely on column names alone

Detection combines **six layers**. A field is classified only when evidence from multiple layers agrees (see [08](08-metadata-and-output-model.md) scoring). Layers are ordered **cheapest / least-invasive first** so that metadata-only runs need no data access.

```
Layer 1  Column-name analysis      (metadata only — no value access)
Layer 2  Regex value patterns      (sampled values)
Layer 3  Data-type & statistics    (reuses existing profiler output)
Layer 4  Semantic classification   (modular; rules first, ML/LLM later)
Layer 5  Domain validation         (checksum / format validators)
Layer 6  Cross-column context      (quasi-identifier combinations)
```

---

## 2. Detection Layer 1 — Column-name analysis

**Reuse [V]:** `ColumnNameModel` already does fuzzy column-name matching with positive/negative dictionaries and thresholds via `rapidfuzz.process.cdist`. It natively tolerates spacing/case differences. **Extend [G]** its `true_positive_dict` from 3 terms to the full synonym set below, externalized to `rules/synonyms.yaml`.

**Normalization [A]:** before matching, tokenize each column name across `camelCase`, `snake_case`, `PascalCase`, spaces, and special chars into a canonical token list. Match tokens + full string; keep fuzzy score for misspellings.

### General PII synonym groups (seed list)
`name, first_name, middle_name, last_name, full_name, maiden_name`; `email, email_address, e_mail`; `phone, telephone, mobile, cell, fax`; `address, street, addr, city, state, province, postal_code, zip, zipcode, country`; `dob, date_of_birth, birth_date, age, gender, sex`; `ssn, social_security, tin, tax_id`; `dl, drivers_license, passport, national_id`; `employee_id, customer_id, user_id, login, username`; `account_number, acct, credit_card, cc_num, pan, bank_account, iban, routing_number, aba`; `ip, ip_address, device_id, imei, mac, geolocation, lat, lon, latitude, longitude, biometric`.

### Healthcare PHI synonym groups (seed list) — **[G] net-new**
`patient_name, patient_id, mrn, medical_record_number`; `member_id, subscriber_id, beneficiary, health_plan_id`; `claim_id, claim_number, encounter_id, encounter_number`; `admission_date, discharge_date, service_date, dos`; `diagnosis, dx, icd, procedure, cpt, hcpcs, drg`; `prescription, rx, medication, ndc, drug`; `lab_result, loinc, specimen`; `provider_id, npi, rendering_provider, physician`; `insurance, payer, policy_number, group_number`; `clinical_note, note_text, chief_complaint`; `device_serial, serial_number, certificate_number, license_number`.

Support: abbreviations, all casings, spaces/special chars, common misspellings (fuzzy), business-specific synonyms, and **configurable custom terms** in YAML.

**Rule:** a name match is a *signal*, never a final classification. It sets a prior that Layers 2–5 confirm or reject.

---

## 3. Detection Layer 2 — Regular expressions

**Reuse [V]:** `regex_model` already ships production regexes for `ADDRESS, EMAIL_ADDRESS, PHONE_NUMBER, SSN, CREDIT_CARD, BAN, IPV4, IPV6, MAC_ADDRESS, URL, UUID`. VQ8 adds `ZIP5, ZIP+4, NPI, ICD10, CPT`. **Consolidate [G]** all patterns into `rules/pii_patterns.yaml` + `rules/phi_patterns.yaml`, versioned.

**Net-new patterns [G]:** international phone (E.164), generic dates (multiple formats), passport-like, driver's-license-like (state-variant), MRN-like (configurable prefix+length), member/claim ID (configurable), URLs containing identifiers, geo-coordinates (lat/lon range), bank routing (9-digit + checksum).

**Hard rule:** a regex match **must not** classify a field as sensitive on its own. It is one factor feeding the score, always subject to Layer 5 validation and match-percentage thresholds (a field is flagged only when matches exceed `minimum_match_percentage`, matching VQ8's existing 10% gate **[V]**).

---

## 4. Detection Layer 3 — Data-type & statistical analysis

**Reuse [V]:** the existing profiler already computes, per column: data type & `data_type_representation`, string length stats, `unique_count`/`unique_ratio`, `null_count`/null ratio, `min`/`max`, histogram, `categorical_count`, `gini_impurity`, `precision`, and character `vocab`. `HyperLogLogOptions`/`UniqueCountOptions` give cheap cardinality. These feed detection **for free** — no new scan.

**Extend [G]:** add Shannon **entropy** per column (distinguishes hashes/tokens from natural values), numeric-vs-alphanumeric composition ratio, repetition ratio, and date-range plausibility. Entropy already exists partially in VQ8 `quality_rules.py` **[V]** — port it.

Use these to (a) raise confidence when type/stats are consistent with the predicted entity (e.g. SSN → 9 digits, low null, high uniqueness) and (b) suppress false positives (e.g. a 5-digit column that is CPT vs ZIP vs arbitrary code — cardinality + range disambiguates).

---

## 5. Detection Layer 4 — Semantic classification (modular)

**[G] net-new, pluggable interface.** First implementation = **rules + dictionaries only** (Layers 1–3 signals + table/schema/neighbor context). The interface `SemanticClassifier.classify(context) -> [(label, confidence)]` allows later swap-in of:

- Microsoft **Presidio** analyzers
- spaCy / transformer **NER** (already have TF/Keras infra **[V]**)
- Microsoft **Purview** classifications
- Azure AI Language PII detection
- Local ML models / embeddings
- Approved enterprise LLMs

**Hard privacy rule [A]:** raw sensitive values are **never** sent to an external model without explicit `allow_external_ai=true` authorization. Default implementation is fully local. See [09-security-and-privacy-design.md](09-security-and-privacy-design.md).

Context available to the semantic layer: column name, table name, schema name, business description / data dictionary (if provided), masked sample values, neighboring column names, upstream lineage (if provided), dataset domain tag.

---

## 6. Detection Layer 5 — Domain validation (false-positive reduction)

**[G] net-new module `validators/`** (do not confuse with the library's schema `validators/`). Each validator returns pass/fail and feeds the score:

| Validator | Method | Reuse |
|---|---|---|
| Email format | RFC-lite regex + domain sanity | new |
| Phone | length + country rules | new |
| Date plausibility | parseable + range (e.g. DOB 1900–today) | partial (dateutil **[V]**) |
| SSN structural | not `000/666/9xx` area, not `00` group, not `0000` serial | new |
| Credit card | **Luhn** | new (VQ8 has Luhn for NPI **[V]** — generalize) |
| NPI | Luhn w/ `80840` prefix | **[V]** reuse VQ8 `validate_npi_check_digit` |
| Routing number | ABA checksum | new |
| IP | `ipaddress` stdlib | new (stdlib) |
| Geo-coordinate | lat ∈ [-90,90], lon ∈ [-180,180] | new |
| Healthcare code-sets | ICD-10 / CPT / LOINC / NDC format + optional lookup | partial (ICD/CPT regex **[V]**) |
| Identifier length/prefix | configurable per rule | new |

---

## 7. Detection Layer 6 — Cross-column context

**[G] net-new.** After per-column classification, evaluate **quasi-identifier combinations** that raise dataset privacy risk even when no single column is a direct identifier:

- `first_name` + `last_name` + `date_of_birth`
- `member_id` + `claim_id`
- `address` + `zip`
- `diagnosis` + `patient_id`
- `admission_date` + `medical_record_number`
- `latitude` + `longitude`
- `account_number` + `routing_number`

Output a **table-level quasi-identifier risk boost** and list the contributing column groups. This is the seed for later k-anonymity analysis (see [13-future-capability-catalog.md](13-future-capability-catalog.md)).

---

## 8. Acceptance criteria for detection (MVP)

- **[A]** Every classification carries: matched detection methods, matched rule IDs, confidence score, evidence summary (masked), sample/match counts.
- No field is classified `sensitive` on a single-layer signal except where a strong validator passes (e.g. Luhn-valid card at >`minimum_match_percentage`).
- Column-name-only runs (Layer 1) complete with **zero value access**.
- Healthcare PHI types are detectable by name (Layer 1) and by pattern+validation (Layers 2/5) at parity with the general-PII path.
- False-positive traps in the test dataset (look-alike values, `000-00-0000`, invalid Luhn) are **not** flagged. See [10-testing-strategy.md](10-testing-strategy.md).

---

## 9. Explicit non-goals / disclaimers

- The utility performs **technical classification and risk identification**, not a legal compliance determination. Results may require privacy/security/compliance/legal review.
- Regulatory mappings (HIPAA/GDPR/CCPA/PCI) are **advisory tags**, not legal certifications. See [07](07-proposed-solution-architecture.md) §regulatory model.
