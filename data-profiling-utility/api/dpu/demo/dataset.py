"""In-memory synthetic demo catalog — lets the whole app (connect, discover,
profile) run with NO SQL Server. Deterministic (seeded). Fake data only; includes
deliberate false-positive traps so the profiler's precision is visible."""

from __future__ import annotations

import random
from functools import lru_cache

_FIRST = ["Jane", "John", "Maria", "David", "Sara", "Ahmed", "Li", "Emma", "Noah", "Olivia"]
_LAST = ["Doe", "Smith", "Nguyen", "Patel", "Garcia", "Khan", "Chen", "Brown", "Wilson", "Lee"]
_MEDS = ["Metformin", "Lisinopril", "Atorvastatin", "Amlodipine", "Omeprazole"]
_ICD = ["E11.9", "I10", "J45.909", "Z00.00", "M54.5"]
_CPT = ["99213", "99214", "0362T", "93000", "80053"]


def _luhn16(prefix: str, rng: random.Random) -> str:
    body = prefix + "".join(str(rng.randint(0, 9)) for _ in range(15 - len(prefix)))
    total = 0
    for i, ch in enumerate(reversed(body)):
        d = int(ch)
        if i % 2 == 0:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return body + str((10 - total % 10) % 10)


def _valid_ssn(rng: random.Random) -> str:
    area = rng.choice([a for a in range(1, 900) if a != 666])
    return f"{area:03d}-{rng.randint(1,99):02d}-{rng.randint(1,9999):04d}"


def _valid_npi(rng: random.Random) -> str:
    body = "".join(str(rng.randint(0, 9)) for _ in range(9))
    total = 0
    for i, ch in enumerate(reversed("80840" + body)):
        d = int(ch)
        if i % 2 == 0:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return body + str((10 - total % 10) % 10)


def _build(n: int = 200) -> dict:
    rng = random.Random(42)

    def customers():
        for i in range(n):
            f, l = rng.choice(_FIRST), rng.choice(_LAST)
            yield {
                "customer_id": f"CUST{i:06d}",
                "full_name": f"{f} {l}",
                "email_address": f"{f.lower()}.{l.lower()}{i}@example.com",
                "phone_number": f"+1-415-555-{rng.randint(100,199):04d}",
                "ssn": _valid_ssn(rng),
                "date_of_birth": f"{rng.randint(1945,2004)}-{rng.randint(1,12):02d}-{rng.randint(1,28):02d}",
                "home_address": f"{rng.randint(1,9999)} Main St",
                "zip_code": f"{rng.randint(10000,99999)}",
                "ip_address": f"{rng.randint(1,223)}.{rng.randint(0,255)}.{rng.randint(0,255)}.{rng.randint(1,254)}",
                "credit_card": _luhn16("4", rng),
                "order_number": f"{rng.randint(100000000,999999999)}",   # trap: 9-digit, no dashes
                "product_code": f"{rng.randint(1000000000,9999999999)}",  # trap: 10-digit
            }

    def claims():
        for i in range(n):
            f, l = rng.choice(_FIRST), rng.choice(_LAST)
            yield {
                "patient_id": f"PT{i:06d}",
                "mrn": f"MRN{rng.randint(10000000,99999999)}",
                "member_id": f"M{rng.randint(100000000,999999999)}",
                "claim_id": f"CLM2026{i:07d}",
                "diagnosis_code": rng.choice(_ICD),
                "procedure_code": rng.choice(_CPT),
                "medication_name": rng.choice(_MEDS),
                "npi": _valid_npi(rng),
                "provider_name": f"Dr. {rng.choice(_LAST)}",
                "admission_date": f"2026-{rng.randint(1,12):02d}-{rng.randint(1,28):02d}",
                "reference_number": f"{rng.randint(1000000000,9999999999)}",  # trap: NPI-like, invalid
                "record_id": str(i),                                          # trap: generic id
            }

    return {
        "CustomerAnalytics": {
            "status": "ONLINE", "read_only": False,
            "tables": {("dbo", "customers"): list(customers())},
        },
        "HealthClaims": {
            "status": "ONLINE", "read_only": False,
            "tables": {("claims", "member_claims"): list(claims())},
        },
    }


@lru_cache(maxsize=1)
def demo_catalog() -> dict:
    """Returns {database: {status, read_only, tables:{(schema,table):[row,...]}}}."""
    return _build()
