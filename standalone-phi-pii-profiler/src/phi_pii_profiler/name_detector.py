"""Column-name detection: normalize names into tokens and match them against
externalized rules (config/column_names.yaml) using exact + fuzzy matching."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from rapidfuzz import fuzz

from .models import Classification, SensitiveType

_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
_SEP = re.compile(r"[^A-Za-z0-9]+")


def normalize_column_name(name: str) -> list[str]:
    """Split camelCase/PascalCase/snake/kebab/spaces into lowercase tokens.

    'PatientFirstName' -> ['patient','first','name']
    'pt_fname' -> ['pt','fname']; 'memberDOB' -> ['member','dob']
    """
    if not name:
        return []
    spaced = _CAMEL.sub(" ", name)
    parts = _SEP.sub(" ", spaced).strip().lower().split()
    return [p for p in parts if p]


def normalized_string(name: str) -> str:
    return " ".join(normalize_column_name(name))


@dataclass
class NameMatch:
    sensitive_type: SensitiveType
    classification: Classification
    rule_id: str
    match_type: str  # "exact" | "fuzzy"
    similarity: float  # 0..100
    explanation: str


class NameDetector:
    def __init__(self, rules: dict[str, Any], fuzzy_threshold: int = 85):
        cn = rules.get("column_names", {})
        self.fuzzy_threshold = fuzzy_threshold
        self.generic_tokens: set[str] = set(cn.get("generic_id_tokens", []))
        # Pre-normalize every rule token for matching.
        self._rules: list[dict[str, Any]] = []
        for stype, spec in cn.get("rules", {}).items():
            norm_tokens = {normalized_string(t) for t in spec.get("tokens", [])}
            self._rules.append(
                {
                    "sensitive_type": stype,
                    "classification": spec["classification"],
                    "rule_id": spec["rule_id"],
                    "tokens": norm_tokens,
                }
            )

    def is_generic_id_name(self, column_name: str) -> bool:
        """True if the name is only generic id tokens (e.g. 'id', 'record_id')."""
        tokens = normalize_column_name(column_name)
        if not tokens:
            return False
        non_generic = [t for t in tokens if t not in self.generic_tokens]
        return len(non_generic) == 0

    def detect(self, column_name: str) -> list[NameMatch]:
        """Return all name matches above threshold, best first."""
        target = normalized_string(column_name)
        if not target:
            return []
        matches: list[NameMatch] = []
        for rule in self._rules:
            best = 0.0
            exact = False
            for tok in rule["tokens"]:
                if tok == target:
                    best = 100.0
                    exact = True
                    break
                score = fuzz.token_sort_ratio(target, tok)
                if score > best:
                    best = score
            if exact or best >= self.fuzzy_threshold:
                matches.append(
                    NameMatch(
                        sensitive_type=SensitiveType(rule["sensitive_type"]),
                        classification=Classification(rule["classification"]),
                        rule_id=rule["rule_id"],
                        match_type="exact" if exact else "fuzzy",
                        similarity=round(best, 1),
                        explanation=(
                            f"Column name matched {rule['sensitive_type']} rule "
                            f"({'exact' if exact else 'fuzzy'} {round(best,1)})."
                        ),
                    )
                )
        matches.sort(key=lambda m: (m.match_type == "exact", m.similarity), reverse=True)
        return matches
