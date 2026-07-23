"""Cross-column context. Uses only per-column classifications + metadata (never
combined row-level values) to flag tables where a combination of quasi-identifiers
raises privacy risk."""

from __future__ import annotations

from .models import PrivacyRisk, SensitiveType, TableFinding
from .scoring import ScoredColumn, ScoringEngine

# (required types, combined risk, narrative). A table matches a combo when it has
# at least one column of each required type with confidence >= 25.
_COMBOS: list[tuple[set[str], PrivacyRisk, str]] = [
    ({"PATIENT_ID", "DIAGNOSIS"}, PrivacyRisk.CRITICAL,
     "Table links a patient identifier to diagnosis information; treat as probable PHI."),
    ({"MEDICAL_RECORD_NUMBER", "DIAGNOSIS"}, PrivacyRisk.CRITICAL,
     "Table links a medical record number to diagnosis information; treat as probable PHI."),
    ({"PATIENT_ID", "MEDICATION"}, PrivacyRisk.CRITICAL,
     "Table links a patient identifier to medication information; treat as probable PHI."),
    ({"PATIENT_ID", "PROCEDURE"}, PrivacyRisk.CRITICAL,
     "Table links a patient identifier to procedure information; treat as probable PHI."),
    ({"MEMBER_ID", "CLAIM_ID"}, PrivacyRisk.HIGH,
     "Table links a member identifier to claim information; treat as probable PHI."),
    ({"PERSON_NAME", "DATE_OF_BIRTH"}, PrivacyRisk.HIGH,
     "Table links a person name to date of birth; strong re-identification risk."),
    ({"POSTAL_ADDRESS", "ZIP_CODE"}, PrivacyRisk.HIGH,
     "Table contains a full postal address with ZIP; location re-identification risk."),
    ({"BANK_ACCOUNT_NUMBER", "ROUTING_NUMBER"}, PrivacyRisk.CRITICAL,
     "Table contains bank account and routing numbers; financial exposure risk."),
    ({"USERNAME", "IP_ADDRESS"}, PrivacyRisk.HIGH,
     "Table links a username to an IP address; online re-identification risk."),
]

_RISK_ORDER = [PrivacyRisk.INFORMATIONAL, PrivacyRisk.LOW, PrivacyRisk.MEDIUM,
               PrivacyRisk.HIGH, PrivacyRisk.CRITICAL]


def analyze_table(
    schema_name: str,
    table_name: str,
    scored_by_column: dict[str, ScoredColumn],
    engine: ScoringEngine,
) -> TableFinding | None:
    """Detect quasi-identifier combinations, boost contributing columns in place,
    and return a table-level finding (or None if no combination is present)."""
    # map present sensitive type -> columns that carry it (confidence >= 25)
    type_to_cols: dict[str, list[str]] = {}
    for col, scored in scored_by_column.items():
        if scored.confidence_score >= 25 and scored.sensitive_type != SensitiveType.NONE:
            type_to_cols.setdefault(scored.sensitive_type.value, []).append(col)

    present = set(type_to_cols)
    matched_groups: list[str] = []
    contributing: set[str] = set()
    combined_risk = PrivacyRisk.INFORMATIONAL
    narratives: list[str] = []

    for required, risk, narrative in _COMBOS:
        if required.issubset(present):
            group_cols: list[str] = []
            for t in required:
                group_cols.extend(type_to_cols[t])
            matched_groups.append("+".join(sorted(required)))
            contributing.update(group_cols)
            narratives.append(narrative)
            if _RISK_ORDER.index(risk) > _RISK_ORDER.index(combined_risk):
                combined_risk = risk

    if not matched_groups:
        return None

    detail = "quasi-identifier combination present in table"
    for col in contributing:
        engine.apply_cross_column(scored_by_column[col], detail)

    return TableFinding(
        schema_name=schema_name,
        table_name=table_name,
        combined_risk=combined_risk,
        contributing_columns=sorted(contributing),
        quasi_identifier_groups=matched_groups,
        narrative=" ".join(narratives),
    )
