#!/usr/bin/env python3
"""Generate deterministic, FAKE synthetic datasets for testing a rule-based
PHI/PII detector.

No real personal data is produced. Values only *look* like PII/PHI so we can
exercise a detector, and several columns are deliberate false-positive traps
(look sensitive, must be classified NONE). Everything is seeded so regression
tests are stable.

Stdlib + pandas only (no Faker / new deps). Run:

    python3 scripts/generate_synthetic_data.py --rows 300 --seed 42
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

import pandas as pd

# --- fixed pools (small, hand-rolled — no Faker) ---------------------------
FIRST_NAMES = [
    "Jane", "John", "Alex", "Maria", "Sam", "Priya", "Wei", "Omar",
    "Nina", "Carlos", "Aisha", "Liam", "Sofia", "Noah", "Emma", "Kenji",
]
LAST_NAMES = [
    "Doe", "Smith", "Nguyen", "Patel", "Garcia", "Kim", "Johnson", "Rossi",
    "Cohen", "Okafor", "Silva", "Brown", "Ahmed", "Muller", "Tanaka", "Lopez",
]
STREETS = ["Main St", "Oak Ave", "Maple Dr", "Elm St", "Cedar Ln", "Pine Rd"]
EMAIL_DOMAINS = ["example.com", "example.org", "test.org", "example.net"]
MEDICATIONS = [
    "Metformin", "Lisinopril", "Atorvastatin", "Amoxicillin",
    "Omeprazole", "Levothyroxine", "Albuterol", "Ibuprofen",
]
ICD10 = ["E11.9", "I10", "J45.909", "Z99.9", "M54.5", "K21.9", "F41.1", "N39.0"]
CPT = ["99213", "99214", "0362T", "0509T", "93000", "80053", "36415", "71046"]


# --- checksum helpers (small + documented) ---------------------------------
def _luhn_check_digit(number_without_check: str) -> int:
    """Return the Luhn check digit for a numeric string (check digit excluded)."""
    total = 0
    # rightmost of the eventual full number is the check digit, so the last
    # digit of `number_without_check` is at an even position from the right.
    for i, ch in enumerate(reversed(number_without_check)):
        d = int(ch)
        if i % 2 == 0:  # positions that get doubled
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return (10 - (total % 10)) % 10


def luhn_valid_16(prefix_digit: str, rng: random.Random) -> str:
    """Produce a 16-digit Luhn-VALID number starting with `prefix_digit`."""
    body = prefix_digit + "".join(str(rng.randint(0, 9)) for _ in range(14))
    return body + str(_luhn_check_digit(body))


def aba_valid(rng: random.Random) -> str:
    """Produce a 9-digit routing number with a valid ABA checksum:
    3(d1+d4+d7) + 7(d2+d5+d8) + (d3+d6+d9) % 10 == 0.
    We fix the first 8 digits and solve for d9."""
    d = [rng.randint(0, 9) for _ in range(8)]
    # partial sum using weights [3,7,1,3,7,1,3,7] for d1..d8, then +1*d9.
    weights = [3, 7, 1, 3, 7, 1, 3, 7]
    partial = sum(w * x for w, x in zip(weights, d, strict=True))
    d9 = (10 - (partial % 10)) % 10  # weight of d9 is 1
    return "".join(map(str, d)) + str(d9)


def npi_valid(rng: random.Random) -> str:
    """Produce a valid 10-digit NPI. The check digit is Luhn over the
    constant prefix '80840' + the 9 base digits."""
    base = "".join(str(rng.randint(0, 9)) for _ in range(9))
    check = _luhn_check_digit("80840" + base)
    return base + str(check)


def _digits(rng: random.Random, n: int) -> str:
    return "".join(str(rng.randint(0, 9)) for _ in range(n))


# --- dataset builders ------------------------------------------------------
def build_people(rows: int, rng: random.Random) -> pd.DataFrame:
    records = []
    for i in range(rows):
        first = rng.choice(FIRST_NAMES)
        last = rng.choice(LAST_NAMES)
        handle = f"{first.lower()}.{last.lower()}{rng.randint(1, 999)}"

        # SSN: mostly plausible 9xx-xx-xxxx; sprinkle invalid noise.
        r = rng.random()
        if r < 0.06:
            ssn = "000-00-0000"
        elif r < 0.12:
            ssn = "999-99-9999"
        else:
            # valid SSN: area 001-899 excluding 666, group 01-99, serial 0001-9999
            area = rng.choice([a for a in range(1, 900) if a != 666])
            group = rng.randint(1, 99)
            serial = rng.randint(1, 9999)
            ssn = f"{area:03d}-{group:02d}-{serial:04d}"

        # credit card: mostly Luhn-valid visa test; a few invalid.
        if rng.random() < 0.15:
            cc = "4" + _digits(rng, 15)  # likely Luhn-invalid
        else:
            cc = luhn_valid_16("4", rng)

        # routing: mostly valid ABA; a few invalid.
        routing = _digits(rng, 9) if rng.random() < 0.15 else aba_valid(rng)

        records.append({
            "id": i + 1,  # trap: bare generic incrementing int
            "customer_id": f"CUST{i:06d}",
            "full_name": f"{first} {last}",
            "email_address": f"{first.lower()}.{last.lower()}@{rng.choice(EMAIL_DOMAINS)}",
            "phone_number": f"+1-{rng.choice(['415','212','650','312'])}-555-01{rng.randint(0,99):02d}",
            "ssn": ssn,
            "home_address": f"{rng.randint(1,9999)} {rng.choice(STREETS)}",
            "zip_code": f"{rng.randint(1000,99999):05d}",
            "date_of_birth": f"{rng.randint(1940,2005)}-{rng.randint(1,12):02d}-{rng.randint(1,28):02d}",
            "credit_card": cc,
            "routing_number": routing,
            "ip_address": ".".join(str(rng.randint(0,255)) for _ in range(4)),
            "username": handle,
            # --- false-positive traps (expected NONE) ---
            "order_number": _digits(rng, 9),          # SSN-ish, no dashes
            "product_code": _digits(rng, 10),         # NPI-ish length
            "inventory_number": "4" + _digits(rng, 15),  # card-ish, Luhn-invalid likely
            "category_zip": f"{rng.randint(1,999):03d}{rng.randint(0,99):02d}",  # ZIP-ish code
            "log_message": (
                f"User request completed; contact ops.team@{rng.choice(EMAIL_DOMAINS)} "
                f"for details on job {rng.randint(1000,9999)}."
            ),
        })
    return pd.DataFrame(records)


def build_claims(rows: int, rng: random.Random) -> pd.DataFrame:
    records = []
    for i in range(rows):
        first = rng.choice(FIRST_NAMES)
        last = rng.choice(LAST_NAMES)
        year = rng.randint(2020, 2026)
        month = rng.randint(1, 12)
        adm_day = rng.randint(1, 26)
        npi = npi_valid(rng)
        if rng.random() < 0.1:  # a couple invalid NPIs
            npi = _digits(rng, 10)

        # reference_number trap: NPI-length but wrong NPI check digit.
        ref_base = "".join(str(rng.randint(0, 9)) for _ in range(9))
        good = _luhn_check_digit("80840" + ref_base)
        bad = (good + 1) % 10
        reference_number = ref_base + str(bad)

        records.append({
            "record_id": i + 1,  # trap: generic id
            "patient_id": f"PT{i:06d}",
            "mrn": f"MRN{_digits(rng, rng.randint(8,12))}",
            "member_id": f"M{_digits(rng,9)}",
            "subscriber_id": f"SUB{_digits(rng,9)}",
            "claim_id": f"CLM{year}{_digits(rng,7)}",
            "encounter_id": f"ENC{_digits(rng,10)}",
            "admission_date": f"{year}-{month:02d}-{adm_day:02d}",
            "discharge_date": f"{year}-{month:02d}-{min(adm_day + rng.randint(0,3), 28):02d}",
            "service_date": f"{year}-{month:02d}-{rng.randint(1,28):02d}",
            "diagnosis_code": rng.choice(ICD10),
            "procedure_code": rng.choice(CPT),
            "medication_name": rng.choice(MEDICATIONS),
            "npi": npi,
            "provider_name": f"Dr. {first} {last}",
            # --- traps (expected NONE) ---
            "reference_number": reference_number,       # NPI-ish, bad check digit
            "icd_like_inventory": rng.choice(ICD10),    # ICD format used as inventory tag
        })
    return pd.DataFrame(records)


# --- expected classifications for regression tests -------------------------
PEOPLE_EXPECTED = {
    "id": "NONE",
    "customer_id": "CUSTOMER_ID",
    "full_name": "PERSON_NAME",
    "email_address": "EMAIL_ADDRESS",
    "phone_number": "PHONE_NUMBER",
    "ssn": "SSN",
    "home_address": "POSTAL_ADDRESS",
    "zip_code": "ZIP_CODE",
    "date_of_birth": "DATE_OF_BIRTH",
    "credit_card": "CREDIT_CARD_NUMBER",
    "routing_number": "ROUTING_NUMBER",
    "ip_address": "IP_ADDRESS",
    "username": "USERNAME",
    # traps
    "order_number": "NONE",
    "product_code": "NONE",
    "inventory_number": "NONE",
    "category_zip": "NONE",
    "log_message": "NONE",
}

CLAIMS_EXPECTED = {
    "record_id": "NONE",
    "patient_id": "PATIENT_ID",
    "mrn": "MEDICAL_RECORD_NUMBER",
    "member_id": "MEMBER_ID",
    "subscriber_id": "SUBSCRIBER_ID",
    "claim_id": "CLAIM_ID",
    "encounter_id": "ENCOUNTER_ID",
    "admission_date": "NONE",
    "discharge_date": "NONE",
    "service_date": "NONE",
    "diagnosis_code": "DIAGNOSIS",
    "procedure_code": "PROCEDURE",
    "medication_name": "MEDICATION",
    "npi": "NPI",
    "provider_name": "PERSON_NAME",
    # traps
    "reference_number": "NONE",
    "icd_like_inventory": "NONE",
}


def _expected(people_file: str, claims_file: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for col, val in PEOPLE_EXPECTED.items():
        out[f"{people_file}.{col}"] = val
    for col, val in CLAIMS_EXPECTED.items():
        out[f"{claims_file}.{col}"] = val
    return out


def main() -> None:
    default_out = Path(__file__).resolve().parents[1] / "tests" / "synthetic_data"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=300, help="rows per dataset")
    parser.add_argument("--out", type=Path, default=default_out, help="output directory")
    parser.add_argument("--seed", type=int, default=42, help="RNG seed")
    args = parser.parse_args()

    rng = random.Random(args.seed)
    args.out.mkdir(parents=True, exist_ok=True)

    people = build_people(args.rows, rng)
    claims = build_claims(args.rows, rng)

    people_file = "synthetic_people.csv"
    claims_file = "synthetic_healthcare_claims.csv"
    people_path = args.out / people_file
    claims_path = args.out / claims_file
    expected_path = args.out / "expected_classifications.json"

    people.to_csv(people_path, index=False)
    claims.to_csv(claims_path, index=False)
    with open(expected_path, "w") as f:
        json.dump(_expected(people_file, claims_file), f, indent=2, sort_keys=True)

    print(
        f"Wrote {people_path} ({len(people)} rows), "
        f"{claims_path} ({len(claims)} rows), {expected_path}"
    )


if __name__ == "__main__":
    main()
