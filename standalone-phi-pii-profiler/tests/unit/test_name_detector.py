"""Column-name normalization and rule matching."""

from __future__ import annotations

import pytest

from phi_pii_profiler.config import load_config, load_rules
from phi_pii_profiler.name_detector import NameDetector, normalize_column_name, normalized_string


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("PatientFirstName", ["patient", "first", "name"]),
        ("patient_first_name", ["patient", "first", "name"]),
        ("PATIENT-FIRST-NAME", ["patient", "first", "name"]),
        ("pt_fname", ["pt", "fname"]),
        ("memberDOB", ["member", "dob"]),
        ("medicalRecordNo", ["medical", "record", "no"]),
        ("Member Id", ["member", "id"]),
        ("XMLHttpRequest", ["xml", "http", "request"]),
        ("", []),
    ],
)
def test_normalization(raw: str, expected: list[str]) -> None:
    assert normalize_column_name(raw) == expected


def test_normalized_string_joins_tokens() -> None:
    assert normalized_string("PatientFirstName") == "patient first name"


@pytest.fixture(scope="module")
def detector() -> NameDetector:
    cfg = load_config()
    return NameDetector(load_rules(), cfg.detection.fuzzy_match_threshold)


@pytest.mark.parametrize(
    ("column", "expected_type"),
    [
        ("ssn", "SSN"),
        ("email_address", "EMAIL_ADDRESS"),
        ("EmailAddress", "EMAIL_ADDRESS"),
        ("date_of_birth", "DATE_OF_BIRTH"),
        ("dob", "DATE_OF_BIRTH"),
        ("mrn", "MEDICAL_RECORD_NUMBER"),
        ("medical_record_number", "MEDICAL_RECORD_NUMBER"),
        ("member_id", "MEMBER_ID"),
        ("claim_id", "CLAIM_ID"),
        ("npi", "NPI"),
        ("zip_code", "ZIP_CODE"),
    ],
)
def test_exact_matches(detector: NameDetector, column: str, expected_type: str) -> None:
    top = detector.detect(column)[0]
    assert top.sensitive_type.value == expected_type
    assert top.match_type == "exact"
    assert top.similarity == 100.0
    assert top.rule_id


def test_fuzzy_match_tolerates_variation(detector: NameDetector) -> None:
    matches = detector.detect("email_addres")  # single-char typo
    assert any(m.sensitive_type.value == "EMAIL_ADDRESS" for m in matches)


def test_no_match_for_unrelated_name(detector: NameDetector) -> None:
    assert detector.detect("widget_color") == []


def test_empty_name_returns_no_match(detector: NameDetector) -> None:
    assert detector.detect("") == []


@pytest.mark.parametrize("column", ["id", "record_id", "key", "seq", "ref_no"])
def test_generic_id_names_detected(detector: NameDetector, column: str) -> None:
    assert detector.is_generic_id_name(column) is True


@pytest.mark.parametrize("column", ["patient_id", "member_id", "email", ""])
def test_non_generic_names(detector: NameDetector, column: str) -> None:
    assert detector.is_generic_id_name(column) is False


def test_matches_sorted_exact_first(detector: NameDetector) -> None:
    matches = detector.detect("ssn")
    assert matches[0].match_type == "exact"
    scores = [(m.match_type == "exact", m.similarity) for m in matches]
    assert scores == sorted(scores, reverse=True)
