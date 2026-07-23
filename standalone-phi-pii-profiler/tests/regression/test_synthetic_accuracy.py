"""End-to-end accuracy regression against the synthetic corpus.

Guards the two failure modes the scoring rules exist to prevent:
  * trap columns (SSN-shaped order numbers, ICD-shaped inventory tags) must not
    be confirmed as sensitive;
  * genuinely sensitive columns must be confirmed with the right type.
Ground truth lives in tests/synthetic_data/expected_classifications.json.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from phi_pii_profiler.config import load_config, load_rules
from phi_pii_profiler.models import ColumnMetadata
from phi_pii_profiler.orchestrator import Orchestrator

DATA_DIR = Path(__file__).resolve().parents[1] / "synthetic_data"
FILES = {"synthetic_people.csv": "people", "synthetic_healthcare_claims.csv": "claims"}
CONFIRM_THRESHOLD = 50


@pytest.fixture(scope="module")
def results() -> dict[str, object]:
    metas: list[ColumnMetadata] = []
    values: dict[tuple[str, str, str], list[str | None]] = {}
    for filename, table in FILES.items():
        df = pd.read_csv(DATA_DIR / filename, dtype=str, keep_default_na=False)
        for pos, col in enumerate(df.columns, 1):
            metas.append(ColumnMetadata(
                schema_name="dbo", table_name=table, object_type="BASE TABLE",
                column_name=col, ordinal_position=pos, data_type="nvarchar",
                max_length=255, nullable=True,
            ))
            values[("dbo", table, col)] = [v if v != "" else None for v in df[col]]

    orch = Orchestrator(load_config(), load_rules(), "regression")
    scan = orch.run(metas, sample_fn=lambda m: values[(m.schema_name, m.table_name, m.column_name)])
    table_to_file = {v: k for k, v in FILES.items()}
    return {f"{table_to_file[r.table_name]}.{r.column_name}": r for r in scan.column_results}


def expected_items() -> list[tuple[str, str]]:
    ground_truth = json.loads((DATA_DIR / "expected_classifications.json").read_text())
    return sorted(ground_truth.items())


@pytest.mark.parametrize("key,expected", expected_items())
def test_column_classification(results, key: str, expected: str) -> None:
    result = results[key]
    confirmed = (
        result.confidence_score >= CONFIRM_THRESHOLD
        and result.sensitive_type.value != "NONE"
    )
    if expected == "NONE":
        assert not confirmed, (
            f"false positive: {key} confirmed as {result.sensitive_type.value} "
            f"at {result.confidence_score} — {result.evidence_summary}"
        )
    else:
        assert confirmed and result.sensitive_type.value == expected, (
            f"expected {expected}, got {result.sensitive_type.value} "
            f"at {result.confidence_score} — {result.evidence_summary}"
        )
