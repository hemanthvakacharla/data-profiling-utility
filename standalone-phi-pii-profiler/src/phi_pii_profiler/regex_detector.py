"""Regex value detection over sampled values. Combines regex match rate with a
validator pass rate (where a validator is configured). A regex match alone never
confirms a classification — scoring gates it on minimum_match_percentage and the
validator result."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .models import Classification, SensitiveType
from .validators import get_validator

# Compiled once; skip pathological long inputs (ReDoS guard).
_MAX_INPUT_LEN = 500


@dataclass
class RegexResult:
    sensitive_type: SensitiveType
    classification: Classification
    rule_id: str
    regex_match_percentage: float  # 0..100 over non-null sampled values
    validator_pass_percentage: float  # 0..100 over values that matched the regex
    minimum_match_percentage: float
    validator_name: str | None
    meets_threshold: bool
    matched_masks: list[str] = field(default_factory=list)  # already-masked patterns


class RegexDetector:
    def __init__(self, rules: dict[str, Any]):
        self._patterns: list[dict[str, Any]] = []
        for bundle_key in ("pii_patterns", "phi_patterns"):
            for stype, spec in rules.get(bundle_key, {}).get("patterns", {}).items():
                self._patterns.append(
                    {
                        "sensitive_type": stype,
                        "classification": spec["classification"],
                        "rule_id": spec["rule_id"],
                        "regex": re.compile(spec["pattern"]),
                        "validator": spec.get("validator"),
                        "min_pct": float(spec.get("minimum_match_percentage", 60)),
                    }
                )

    @staticmethod
    def _safe_match(pattern: re.Pattern[str], value: str) -> bool:
        if value is None:
            return False
        s = str(value)
        if len(s) > _MAX_INPUT_LEN:  # ReDoS / oversized-text guard
            return False
        return bool(pattern.match(s.strip()))

    def detect(self, values: list[str]) -> list[RegexResult]:
        """Evaluate every pattern against the non-null sampled values."""
        clean = [v for v in values if v is not None and str(v).strip() != ""]
        results: list[RegexResult] = []
        if not clean:
            return results
        total = len(clean)
        for p in self._patterns:
            matched = [v for v in clean if self._safe_match(p["regex"], v)]
            regex_pct = 100.0 * len(matched) / total
            validator = get_validator(p["validator"])
            if validator and matched:
                passed = sum(1 for v in matched if validator(str(v).strip()))
                val_pct = 100.0 * passed / len(matched)
            elif validator:
                val_pct = 0.0
            else:
                val_pct = 100.0 if matched else 0.0  # no validator = regex is the check
            results.append(
                RegexResult(
                    sensitive_type=SensitiveType(p["sensitive_type"]),
                    classification=Classification(p["classification"]),
                    rule_id=p["rule_id"],
                    regex_match_percentage=round(regex_pct, 1),
                    validator_pass_percentage=round(val_pct, 1),
                    minimum_match_percentage=p["min_pct"],
                    validator_name=p["validator"],
                    meets_threshold=regex_pct >= p["min_pct"],
                )
            )
        results.sort(key=lambda r: (r.meets_threshold, r.regex_match_percentage), reverse=True)
        return results
