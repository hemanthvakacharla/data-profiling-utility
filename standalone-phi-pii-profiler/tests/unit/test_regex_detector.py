"""Regex value detection: match rates, validator gating, ReDoS guard."""

from __future__ import annotations

import pytest

from phi_pii_profiler.config import load_rules
from phi_pii_profiler.regex_detector import RegexDetector


@pytest.fixture(scope="module")
def detector() -> RegexDetector:
    return RegexDetector(load_rules())


def _result(detector: RegexDetector, values: list[str], stype: str):
    return next(r for r in detector.detect(values) if r.sensitive_type.value == stype)


def test_empty_input_returns_no_results(detector: RegexDetector) -> None:
    assert detector.detect([]) == []
    assert detector.detect([None, "", "   "]) == []  # type: ignore[list-item]


def test_email_full_match_and_validator_pass(detector: RegexDetector) -> None:
    res = _result(detector, ["a@b.com", "c.d@e.org"] * 10, "EMAIL_ADDRESS")
    assert res.regex_match_percentage == 100.0
    assert res.validator_pass_percentage == 100.0
    assert res.meets_threshold is True


def test_validator_rejects_lookalikes(detector: RegexDetector) -> None:
    """9xx SSNs match the regex shape but must fail the validator."""
    res = _result(detector, ["900-12-3456"] * 20, "SSN")
    assert res.regex_match_percentage == 100.0
    assert res.validator_pass_percentage == 0.0


def test_partial_match_percentage(detector: RegexDetector) -> None:
    values = ["a@b.com"] * 5 + ["not-an-email"] * 5
    res = _result(detector, values, "EMAIL_ADDRESS")
    assert res.regex_match_percentage == 50.0
    assert res.meets_threshold is False  # below the 70% minimum


def test_luhn_gating_on_credit_card(detector: RegexDetector) -> None:
    good = _result(detector, ["4111111111111111"] * 10, "CREDIT_CARD_NUMBER")
    bad = _result(detector, ["4111111111111112"] * 10, "CREDIT_CARD_NUMBER")
    assert good.validator_pass_percentage == 100.0
    assert bad.validator_pass_percentage == 0.0


def test_npi_check_digit_gating(detector: RegexDetector) -> None:
    good = _result(detector, ["1234567893"] * 10, "NPI")
    bad = _result(detector, ["1234567890"] * 10, "NPI")
    assert good.validator_pass_percentage == 100.0
    assert bad.validator_pass_percentage == 0.0


def test_ip_regex_does_not_match_bare_integers(detector: RegexDetector) -> None:
    """Regression: a plain integer id must not look like an IP address."""
    res = _result(detector, ["123456", "987654"] * 10, "IP_ADDRESS")
    assert res.regex_match_percentage == 0.0


def test_redos_guard_skips_oversized_values(detector: RegexDetector) -> None:
    huge = "a" * 5000
    res = _result(detector, [huge] * 5, "EMAIL_ADDRESS")
    assert res.regex_match_percentage == 0.0


def test_results_sorted_by_threshold_then_match(detector: RegexDetector) -> None:
    results = detector.detect(["a@b.com"] * 10)
    keys = [(r.meets_threshold, r.regex_match_percentage) for r in results]
    assert keys == sorted(keys, reverse=True)


def test_validatorless_pattern_reports_full_pass(detector: RegexDetector) -> None:
    """ZIP has no validator, so a match counts as its own check."""
    res = _result(detector, ["94105"] * 10, "ZIP_CODE")
    assert res.validator_name is None
    assert res.validator_pass_percentage == 100.0
