"""Domain validators. Each takes a raw string, returns True/False (or a 3-state
for phone). Validators reduce false positives; format validity never confirms a
real credential or medical code. No validator stores or logs its input."""

from __future__ import annotations

import ipaddress
import re
from datetime import datetime

import phonenumbers
from dateutil import parser as date_parser
from email_validator import EmailNotValidError, validate_email

_NON_DIGIT = re.compile(r"\D")


def _digits(value: str) -> str:
    return _NON_DIGIT.sub("", value or "")


def validate_email_value(value: str) -> bool:
    try:
        validate_email(value, check_deliverability=False)
        return True
    except (EmailNotValidError, ValueError):
        return False


def validate_phone(value: str) -> bool:
    """True for a valid or plausibly-valid phone (default region US)."""
    if not value:
        return False
    try:
        parsed = phonenumbers.parse(value, "US")
    except phonenumbers.NumberParseException:
        return False
    return phonenumbers.is_valid_number(parsed) or phonenumbers.is_possible_number(parsed)


def _luhn_ok(digits: str) -> bool:
    if not digits.isdigit():
        return False
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def validate_ssn(value: str) -> bool:
    d = _digits(value)
    if len(d) != 9:
        return False
    area, group, serial = d[:3], d[3:5], d[5:]
    if area in {"000", "666"} or area[0] == "9":
        return False
    if group == "00" or serial == "0000":
        return False
    if len(set(d)) == 1:  # 000000000, 111111111, ...
        return False
    if d in {"123456789", "987654321"}:
        return False
    return True


def validate_credit_card(value: str) -> bool:
    d = _digits(value)
    if not (13 <= len(d) <= 19):
        return False
    return _luhn_ok(d)


def validate_routing_number(value: str) -> bool:
    """ABA checksum: 3(d1+d4+d7)+7(d2+d5+d8)+(d3+d6+d9) % 10 == 0."""
    d = _digits(value)
    if len(d) != 9:
        return False
    nums = [int(c) for c in d]
    checksum = (
        3 * (nums[0] + nums[3] + nums[6])
        + 7 * (nums[1] + nums[4] + nums[7])
        + (nums[2] + nums[5] + nums[8])
    )
    return checksum % 10 == 0


def validate_npi(value: str) -> bool:
    """10-digit NPI validated with Luhn over the '80840' prefix + first 9 digits."""
    d = _digits(value)
    if len(d) != 10:
        return False
    return _luhn_ok("80840" + d)


def validate_ip_address(value: str) -> bool:
    try:
        ipaddress.ip_address((value or "").strip())
        return True
    except ValueError:
        return False


def validate_date_of_birth(value: str) -> bool:
    """Parseable date within a plausible DOB range (1900..today, not future)."""
    if not value:
        return False
    try:
        dt = date_parser.parse(value, default=datetime(2000, 1, 1))
    except (ValueError, OverflowError, TypeError):
        return False
    now = datetime.now()
    return datetime(1900, 1, 1) <= dt <= now


def validate_date(value: str) -> bool:
    if not value:
        return False
    try:
        date_parser.parse(value)
        return True
    except (ValueError, OverflowError, TypeError):
        return False


# ICD-10-CM: letter (not U placeholder-only), 2 digits, optional . + up to 4 alnum
_ICD10 = re.compile(r"^[A-TV-Z]\d{2}(?:\.[0-9A-Z]{1,4})?$", re.IGNORECASE)
# CPT / HCPCS: 5 chars, 4 digits + trailing digit or letter
_CPT = re.compile(r"^\d{4}[0-9A-Z]$", re.IGNORECASE)


def validate_icd10(value: str) -> bool:
    """Format check ONLY. Does not confirm the code exists in a real code set."""
    return bool(_ICD10.match((value or "").strip()))


def validate_cpt(value: str) -> bool:
    """Format check ONLY. Does not confirm the code exists in a real code set."""
    return bool(_CPT.match((value or "").strip()))


def validate_geolocation(value: str) -> bool:
    parts = (value or "").split(",")
    if len(parts) != 2:
        return False
    try:
        lat, lon = float(parts[0]), float(parts[1])
    except ValueError:
        return False
    return -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0


# name -> callable(str) -> bool
VALIDATOR_REGISTRY = {
    "email": validate_email_value,
    "phone": validate_phone,
    "ssn": validate_ssn,
    "credit_card": validate_credit_card,
    "routing_number": validate_routing_number,
    "npi": validate_npi,
    "ip_address": validate_ip_address,
    "date_of_birth": validate_date_of_birth,
    "date": validate_date,
    "icd10": validate_icd10,
    "cpt": validate_cpt,
    "geolocation": validate_geolocation,
}


def get_validator(name: str | None):
    """Return the validator callable for `name`, or None."""
    if not name:
        return None
    return VALIDATOR_REGISTRY.get(name)
