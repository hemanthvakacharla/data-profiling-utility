"""Confidence scoring: additive weights, penalties, caps, bands, risk."""

from __future__ import annotations

import pytest

from phi_pii_profiler.config import load_rules
from phi_pii_profiler.models import (
    Classification,
    ColumnStatistics,
    ConfidenceBand,
    DetectionMethod,
    PrivacyRisk,
    SensitiveType,
)
from phi_pii_profiler.name_detector import NameMatch
from phi_pii_profiler.regex_detector import RegexResult
from phi_pii_profiler.scoring import ScoringEngine


@pytest.fixture(scope="module")
def engine() -> ScoringEngine:
    return ScoringEngine(load_rules())


def name_match(stype="SSN", classification="SENSITIVE_PII", match_type="exact", similarity=100.0):
    return NameMatch(
        sensitive_type=SensitiveType(stype),
        classification=Classification(classification),
        rule_id="NAME-TEST-001",
        match_type=match_type,
        similarity=similarity,
        explanation="test",
    )


def regex_result(stype="SSN", classification="SENSITIVE_PII", regex_pct=100.0,
                 val_pct=100.0, validator="ssn", min_pct=80.0, meets=True):
    return RegexResult(
        sensitive_type=SensitiveType(stype),
        classification=Classification(classification),
        rule_id="REGEX-TEST-001",
        regex_match_percentage=regex_pct,
        validator_pass_percentage=val_pct,
        minimum_match_percentage=min_pct,
        validator_name=validator,
        meets_threshold=meets,
    )


def stats(non_null=500, numeric_pct=100.0):
    return ColumnStatistics(
        sample_count=non_null, non_null_count=non_null, numeric_percentage=numeric_pct
    )


def test_strong_evidence_scores_high(engine: ScoringEngine) -> None:
    scored = engine.score([name_match()], [regex_result()], stats(), False, True)
    # name 30 + regex 20 + high 10 + validator 20 + datatype 5
    assert scored.confidence_score == 85
    assert scored.confidence_band == ConfidenceBand.HIGH
    assert scored.sensitive_type == SensitiveType.SSN
    assert scored.classification == Classification.SENSITIVE_PII
    assert scored.privacy_risk_level == PrivacyRisk.CRITICAL


def test_every_signal_is_explainable(engine: ScoringEngine) -> None:
    scored = engine.score([name_match()], [regex_result()], stats(), False, True)
    assert scored.signals
    assert sum(s.score_delta for s in scored.signals) == scored.confidence_score
    assert "column-name match" in scored.evidence_summary
    assert DetectionMethod.COLUMN_NAME in scored.detection_methods
    assert "NAME-TEST-001" in scored.matched_rule_ids


def test_validator_failure_penalized(engine: ScoringEngine) -> None:
    scored = engine.score([name_match()], [regex_result(val_pct=0.0)], stats(), False, True)
    # 30 + 20 + 10 - 25 + 5
    assert scored.confidence_score == 40
    assert any(s.score_delta < 0 for s in scored.signals)


def test_value_only_match_cannot_be_confirmed(engine: ScoringEngine) -> None:
    """Regex alone must never produce a confirmed (>=50) classification."""
    scored = engine.score([], [regex_result()], stats(), False, True)
    assert scored.confidence_score <= 45
    assert scored.classification != Classification.SENSITIVE_PII


def test_validatorless_regex_without_name_gives_nothing(engine: ScoringEngine) -> None:
    """Loose ID patterns must not self-classify a numeric column."""
    scored = engine.score(
        [], [regex_result(stype="MEMBER_ID", classification="PHI", validator=None)],
        stats(), False, True,
    )
    assert scored.confidence_score == 0


def test_small_sample_penalized(engine: ScoringEngine) -> None:
    big = engine.score([name_match()], [regex_result()], stats(500), False, True)
    small = engine.score([name_match()], [regex_result()], stats(10), False, True)
    assert small.confidence_score == big.confidence_score - 10


def test_generic_id_name_penalized(engine: ScoringEngine) -> None:
    plain = engine.score([name_match(stype="CUSTOMER_ID", classification="BUSINESS_IDENTIFIER")],
                         [], stats(), False, False)
    generic = engine.score([name_match(stype="CUSTOMER_ID", classification="BUSINESS_IDENTIFIER")],
                           [], stats(), True, False)
    assert generic.confidence_score < plain.confidence_score


def test_conflicting_evidence_prevents_false_confirmation(engine: ScoringEngine) -> None:
    """Name says SSN but values validate as phone numbers: the SSN reading is
    penalized, so the column must never be confirmed as SSN."""
    conflicting = regex_result(
        stype="PHONE_NUMBER", classification="DIRECT_PII", validator="phone", min_pct=70.0
    )
    scored = engine.score([name_match()], [conflicting], stats(), False, True)
    assert not (scored.sensitive_type == SensitiveType.SSN and scored.confidence_score >= 50)
    # the validated type wins, but only as an unconfirmed (value-only) reading
    assert scored.sensitive_type == SensitiveType.PHONE_NUMBER
    assert scored.confidence_score <= 45


def test_no_evidence_is_non_sensitive(engine: ScoringEngine) -> None:
    scored = engine.score([], [], stats(), False, True)
    assert scored.sensitive_type == SensitiveType.NONE
    assert scored.classification == Classification.NON_SENSITIVE
    assert scored.confidence_score == 0
    assert scored.privacy_risk_level == PrivacyRisk.INFORMATIONAL


def test_fuzzy_name_scores_below_exact(engine: ScoringEngine) -> None:
    exact = engine.score([name_match(match_type="exact")], [], stats(), False, False)
    fuzzy = engine.score([name_match(match_type="fuzzy", similarity=88.0)], [], stats(), False, False)
    assert fuzzy.confidence_score < exact.confidence_score


@pytest.mark.parametrize(
    ("score", "band"),
    [
        (100, ConfidenceBand.EXTREMELY_LIKELY),
        (90, ConfidenceBand.EXTREMELY_LIKELY),
        (89, ConfidenceBand.HIGH),
        (75, ConfidenceBand.HIGH),
        (74, ConfidenceBand.PROBABLE),
        (50, ConfidenceBand.PROBABLE),
        (49, ConfidenceBand.POSSIBLE),
        (25, ConfidenceBand.POSSIBLE),
        (24, ConfidenceBand.UNLIKELY),
        (0, ConfidenceBand.UNLIKELY),
    ],
)
def test_band_boundaries(engine: ScoringEngine, score: int, band: ConfidenceBand) -> None:
    assert engine.band_for(score) is band


def test_score_never_leaves_0_100(engine: ScoringEngine) -> None:
    # stack penalties well past zero
    scored = engine.score(
        [name_match()], [regex_result(val_pct=0.0)], stats(1), True, True
    )
    assert 0 <= scored.confidence_score <= 100


def test_cross_column_boost_raises_score_and_risk(engine: ScoringEngine) -> None:
    scored = engine.score([name_match()], [regex_result()], stats(), False, True)
    before = scored.confidence_score
    engine.apply_cross_column(scored, "quasi-identifier combination present in table")
    assert scored.confidence_score == min(100, before + 10)
    assert DetectionMethod.CROSS_COLUMN in scored.detection_methods
    assert "quasi-identifier" in scored.evidence_summary


def test_cross_column_boost_respects_value_only_cap(engine: ScoringEngine) -> None:
    """Regression: the boost must not lift a value-only match past the cap."""
    scored = engine.score([], [regex_result()], stats(), False, True)
    engine.apply_cross_column(scored, "context")
    assert scored.confidence_score <= 45
