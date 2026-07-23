"""Transparent additive confidence scoring + privacy-risk assignment.

Every point traces to a named factor or penalty, so a classification is fully
explainable. Confidence (is this the type?) and privacy risk (how bad if leaked?)
are kept separate, as required."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .models import (
    Classification,
    ConfidenceBand,
    DetectionMethod,
    PrivacyRisk,
    RecommendedAction,
    SensitiveType,
    Signal,
)
from .name_detector import NameMatch
from .regex_detector import RegexResult

# Types whose values should be mostly numeric when stored as expected.
_NUMERIC_TYPES = {
    "SSN",
    "NPI",
    "ROUTING_NUMBER",
    "CREDIT_CARD_NUMBER",
    "ZIP_CODE",
    "PHONE_NUMBER",
    "BANK_ACCOUNT_NUMBER",
}


@dataclass
class ScoredColumn:
    sensitive_type: SensitiveType
    classification: Classification
    confidence_score: int
    confidence_band: ConfidenceBand
    privacy_risk_level: PrivacyRisk
    signals: list[Signal] = field(default_factory=list)
    matched_rule_ids: list[str] = field(default_factory=list)
    detection_methods: list[DetectionMethod] = field(default_factory=list)
    name_match_score: float = 0.0
    name_supported: bool = False  # a column-name rule matched this type
    regex_match_percentage: float = 0.0
    validator_pass_percentage: float = 0.0
    recommended_action: RecommendedAction = RecommendedAction.NO_ACTION
    evidence_summary: str = ""


class ScoringEngine:
    def __init__(self, rules: dict[str, Any]):
        sc = rules.get("scoring", {})
        self.w: dict[str, int] = sc.get("weights", {})
        self.p: dict[str, int] = sc.get("penalties", {})
        self.t: dict[str, int] = sc.get("thresholds", {})
        self.bands: list[dict[str, Any]] = sc.get("confidence_bands", [])
        self.risk_map: dict[str, str] = sc.get("privacy_risk", {})
        self.actions: dict[str, list[str]] = sc.get("recommended_actions", {})
        # Types with no value-level pattern (PERSON_NAME, MEDICATION, PATIENT_ID...):
        # the column name is the only obtainable evidence, so it is scored as such.
        self.patterned_types: set[str] = set()
        for key in ("pii_patterns", "phi_patterns"):
            self.patterned_types |= set(rules.get(key, {}).get("patterns", {}))

    # ---- helpers -------------------------------------------------------
    def band_for(self, score: int) -> ConfidenceBand:
        for entry in sorted(self.bands, key=lambda e: e["min"], reverse=True):
            if score >= entry["min"]:
                return ConfidenceBand(entry["band"])
        return ConfidenceBand.UNLIKELY

    def _risk_for(self, stype: SensitiveType, classification: Classification) -> PrivacyRisk:
        if classification in (Classification.NON_SENSITIVE, Classification.UNKNOWN):
            return PrivacyRisk.INFORMATIONAL
        name = self.risk_map.get(stype.value)
        if name:
            return PrivacyRisk(name)
        return PrivacyRisk.MEDIUM

    def _action_for(self, risk: PrivacyRisk, classification: Classification) -> RecommendedAction:
        if classification == Classification.NON_SENSITIVE:
            return RecommendedAction.NO_ACTION
        opts = self.actions.get(risk.value, [])
        return RecommendedAction(opts[0]) if opts else RecommendedAction.VALIDATE_CLASSIFICATION

    # ---- main ----------------------------------------------------------
    def score(
        self,
        name_matches: list[NameMatch],
        regex_results: list[RegexResult],
        stats: Any,  # ColumnStatistics
        is_generic_id: bool,
        value_analyzed: bool,
    ) -> ScoredColumn:
        # candidate sensitive types from any evidence
        candidates: set[str] = {m.sensitive_type.value for m in name_matches}
        candidates |= {r.sensitive_type.value for r in regex_results if r.regex_match_percentage > 0}

        # strongest independently-confirmed regex type (meets threshold + validator ok)
        confirmed_regex = [
            r
            for r in regex_results
            if r.meets_threshold
            and (r.validator_name is None or r.validator_pass_percentage >= 50)
        ]
        confirmed_types = {r.sensitive_type.value for r in confirmed_regex}

        best: ScoredColumn | None = None
        best_points = -(10**9)
        for cand in candidates:
            scored, points = self._score_candidate(
                cand,
                name_matches,
                regex_results,
                stats,
                is_generic_id,
                value_analyzed,
                confirmed_types,
            )
            if points > best_points:
                best_points, best = points, scored

        if best is None:
            return self._non_sensitive()
        return best

    def _score_candidate(
        self,
        cand: str,
        name_matches: list[NameMatch],
        regex_results: list[RegexResult],
        stats: Any,
        is_generic_id: bool,
        value_analyzed: bool,
        confirmed_types: set[str],
    ) -> tuple[ScoredColumn, int]:
        stype = SensitiveType(cand)
        signals: list[Signal] = []
        rule_ids: list[str] = []
        methods: set[DetectionMethod] = set()
        points = 0
        classification = Classification.UNKNOWN
        name_score = 0.0
        regex_pct = 0.0
        val_pct = 0.0

        def add(method: DetectionMethod, rule_id: str, delta: int, detail: str) -> None:
            nonlocal points
            points += delta
            signals.append(
                Signal(
                    method=method,
                    rule_id=rule_id,
                    classification=classification,
                    sensitive_type=stype,
                    score_delta=delta,
                    detail=detail,
                )
            )
            if rule_id:
                rule_ids.append(rule_id)
            methods.add(method)

        # --- name evidence ---
        patternless = cand not in self.patterned_types
        nm = next((m for m in name_matches if m.sensitive_type.value == cand), None)
        if nm:
            classification = nm.classification
            name_score = nm.similarity
            if nm.match_type == "exact":
                add(DetectionMethod.COLUMN_NAME, nm.rule_id, self.w.get("exact_column_name_match", 30),
                    f"exact column-name match for {cand}")
            else:
                add(DetectionMethod.COLUMN_NAME, nm.rule_id, self.w.get("fuzzy_column_name_match", 15),
                    f"fuzzy column-name match {nm.similarity} for {cand}")
            if patternless:
                add(DetectionMethod.COLUMN_NAME, nm.rule_id, self.w.get("name_only_type", 20),
                    f"no value pattern exists for {cand}; column name is the primary evidence")

        # --- regex / validator evidence ---
        # A regex match only contributes when it is CORROBORATED by either a
        # column-name match for this type or a passing validator. This enforces
        # "regex alone must not generate a confirmed classification": loose,
        # validator-less ID patterns can no longer self-classify a numeric column.
        name_present = nm is not None
        rr = next((r for r in regex_results if r.sensitive_type.value == cand), None)
        if rr:
            classification = classification if nm else rr.classification
            regex_pct = rr.regex_match_percentage
            val_pct = rr.validator_pass_percentage
            validator_passed = bool(rr.validator_name) and rr.meets_threshold and val_pct >= 50
            corroborated = name_present or validator_passed
            if rr.meets_threshold and corroborated:
                add(DetectionMethod.REGEX, rr.rule_id, self.w.get("regex_match", 20),
                    f"{regex_pct:.0f}% regex match")
                if regex_pct >= self.t.get("high_match_percentage_threshold", 80):
                    add(DetectionMethod.STATISTICS, rr.rule_id,
                        self.w.get("high_match_percentage", 10), "high value-match percentage")
                if rr.validator_name:
                    if val_pct >= 50:
                        add(DetectionMethod.VALIDATOR, rr.rule_id, self.w.get("validator_pass", 20),
                            f"{rr.validator_name} validator passed ({val_pct:.0f}%)")
                    elif name_present:
                        add(DetectionMethod.VALIDATOR, rr.rule_id, self.p.get("validator_failure", -25),
                            f"{rr.validator_name} validator failed ({val_pct:.0f}%)")
                if self._datatype_consistent(stype, stats):
                    add(DetectionMethod.STATISTICS, rr.rule_id, self.w.get("datatype_match", 5),
                        "datatype/composition consistent")
            elif regex_pct > 0 and name_present:
                add(DetectionMethod.REGEX, rr.rule_id, self.p.get("low_match_percentage", -15),
                    f"regex match {regex_pct:.0f}% below threshold {rr.minimum_match_percentage:.0f}%")

        # --- penalties ---
        if is_generic_id and cand not in confirmed_types:
            add(DetectionMethod.STATISTICS, "", self.p.get("generic_id_name", -20),
                "generic id column name without confirming values")
        # Only a type that HAS a pattern can be contradicted by its values; for a
        # patternless type another ID regex matching says nothing about the name.
        if nm and not patternless and cand not in confirmed_types and (confirmed_types - {cand}):
            other = sorted(confirmed_types - {cand})[0]
            add(DetectionMethod.STATISTICS, "", self.p.get("conflicting_evidence", -20),
                f"name suggests {cand} but values validate as {other}")
        if value_analyzed and 0 < stats.non_null_count < self.t.get("small_sample_threshold", 100):
            add(DetectionMethod.STATISTICS, "", self.p.get("small_sample", -10),
                f"small sample ({stats.non_null_count} values)")

        score = max(0, min(100, points))
        # A value-only match (no supporting column name) can never reach the
        # "confirmed" threshold — it stays advisory (POSSIBLE at most).
        if nm is None:
            score = min(score, 45)
        # classification tiering by confidence
        if score >= 50:
            final_class = classification
        elif score >= 25:
            final_class = Classification.REQUIRES_REVIEW
        else:
            final_class = Classification.NON_SENSITIVE
            stype = SensitiveType.NONE if not signals else stype

        risk = self._risk_for(stype, final_class)
        scored = ScoredColumn(
            sensitive_type=stype,
            classification=final_class,
            confidence_score=score,
            confidence_band=self.band_for(score),
            privacy_risk_level=risk,
            signals=signals,
            matched_rule_ids=sorted(set(rule_ids)),
            detection_methods=sorted(methods, key=lambda m: m.value),
            name_match_score=name_score,
            name_supported=nm is not None,
            regex_match_percentage=regex_pct,
            validator_pass_percentage=val_pct,
            recommended_action=self._action_for(risk, final_class),
            evidence_summary=self._summary(signals),
        )
        return scored, points

    def _datatype_consistent(self, stype: SensitiveType, stats: Any) -> bool:
        if stats is None or stats.non_null_count == 0:
            return False
        if stype.value in _NUMERIC_TYPES:
            return stats.numeric_percentage >= 80
        return True

    @staticmethod
    def _summary(signals: list[Signal]) -> str:
        if not signals:
            return "No sensitive-data evidence found."
        return "; ".join(
            f"{'+' if s.score_delta >= 0 else ''}{s.score_delta} {s.detail}" for s in signals
        )

    def _non_sensitive(self) -> ScoredColumn:
        return ScoredColumn(
            sensitive_type=SensitiveType.NONE,
            classification=Classification.NON_SENSITIVE,
            confidence_score=0,
            confidence_band=ConfidenceBand.UNLIKELY,
            privacy_risk_level=PrivacyRisk.INFORMATIONAL,
            recommended_action=RecommendedAction.NO_ACTION,
            evidence_summary="No sensitive-data evidence found.",
        )

    def apply_cross_column(self, scored: ScoredColumn, detail: str) -> ScoredColumn:
        """Add the cross-column context boost and re-band (escalate risk one step)."""
        delta = self.w.get("cross_column_context", 10)
        boosted = max(0, min(100, scored.confidence_score + delta))
        if not scored.name_supported:
            boosted = min(boosted, 45)  # value-only match stays advisory even in PHI context
        delta = boosted - scored.confidence_score
        scored.confidence_score = boosted
        scored.confidence_band = self.band_for(scored.confidence_score)
        scored.signals.append(
            Signal(
                method=DetectionMethod.CROSS_COLUMN,
                rule_id="CONTEXT-001",
                classification=scored.classification,
                sensitive_type=scored.sensitive_type,
                score_delta=delta,
                detail=detail,
            )
        )
        if DetectionMethod.CROSS_COLUMN not in scored.detection_methods:
            scored.detection_methods = sorted(
                {*scored.detection_methods, DetectionMethod.CROSS_COLUMN}, key=lambda m: m.value
            )
        scored.evidence_summary = self._summary(scored.signals)
        # escalate risk one level
        order = [PrivacyRisk.INFORMATIONAL, PrivacyRisk.LOW, PrivacyRisk.MEDIUM,
                 PrivacyRisk.HIGH, PrivacyRisk.CRITICAL]
        idx = order.index(scored.privacy_risk_level)
        scored.privacy_risk_level = order[min(idx + 1, len(order) - 1)]
        scored.recommended_action = self._action_for(scored.privacy_risk_level, scored.classification)
        return scored
