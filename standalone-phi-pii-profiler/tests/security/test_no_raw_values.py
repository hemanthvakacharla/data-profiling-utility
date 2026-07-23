"""The profiler must not become a new privacy risk: no raw PHI/PII or tokens
may reach logs, errors, or reports."""

from __future__ import annotations

import json
import logging

import pytest

from phi_pii_profiler.authentication import AccessToken
from phi_pii_profiler.config import load_config, load_rules
from phi_pii_profiler.masking import mask_value, pattern_summary
from phi_pii_profiler.models import ColumnMetadata
from phi_pii_profiler.orchestrator import Orchestrator
from phi_pii_profiler.reporting import write_reports
from phi_pii_profiler.safe_logging import get_logger, redact

# Canary values planted so we can assert they never surface anywhere.
CANARY = {
    "ssn": "123-45-6789",
    "email": "canary.person@example.com",
    "card": "4111111111111111",
    "phone": "+1-415-555-0132",
    "token": "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.abcdefghijklmnop",
}


@pytest.mark.parametrize("value", list(CANARY.values()))
def test_redact_scrubs_sensitive_shapes(value: str) -> None:
    assert value not in redact(f"processing value {value} done")


def test_logger_redacts_canaries(caplog: pytest.LogCaptureFixture) -> None:
    logger = get_logger("phi_pii_profiler.test_redaction", level=logging.INFO)
    with caplog.at_level(logging.INFO, logger="phi_pii_profiler.test_redaction"):
        for value in CANARY.values():
            logger.info("sample value: %s", value)
    emitted = "\n".join(rec.getMessage() for rec in caplog.records)
    for value in CANARY.values():
        assert value not in emitted


def test_connection_string_password_redacted() -> None:
    out = redact("Driver={x};Server=s;PWD=SuperSecret123;Encrypt=yes")
    assert "SuperSecret123" not in out


def test_access_token_never_stringifies() -> None:
    token = AccessToken(_raw=CANARY["token"])
    assert CANARY["token"] not in repr(token)
    assert CANARY["token"] not in str(token)
    assert "redacted" in repr(token).lower()


def test_access_token_struct_is_not_plaintext_str() -> None:
    packed = AccessToken(_raw=CANARY["token"]).as_odbc_struct()
    assert isinstance(packed, bytes)
    # length-prefixed UTF-16-LE, so the raw ASCII string is not directly present
    assert CANARY["token"].encode("utf-8") not in packed


def test_mask_value_removes_original_characters() -> None:
    assert mask_value(CANARY["ssn"]) == "999-99-9999"
    assert mask_value("john@x.com") == "XXXX@X.XXX"
    for value in (CANARY["ssn"], CANARY["card"]):
        assert value not in mask_value(value)


def test_pattern_summary_only_contains_masked_patterns() -> None:
    masked = [mask_value(v) for v in ["123-45-6789", "987-65-4321", "111-22-3333"]]
    summary = pattern_summary(masked)
    assert summary == {"999-99-9999": 100.0}


def _scan_with_canaries(tmp_path):
    """Run a real scan whose values are the canaries, then write all reports."""
    cfg = load_config()
    rules = load_rules()
    columns, values = [], {}
    for i, (name, value) in enumerate(
        [("ssn", CANARY["ssn"]), ("email_address", CANARY["email"]),
         ("credit_card", CANARY["card"]), ("phone_number", CANARY["phone"])],
        start=1,
    ):
        columns.append(
            ColumnMetadata(
                schema_name="dbo", table_name="member", object_type="BASE TABLE",
                column_name=name, ordinal_position=i, data_type="nvarchar",
                max_length=255, nullable=True,
            )
        )
        values[name] = [value] * 120

    orch = Orchestrator(cfg, rules, run_id="canaryrun")
    result = orch.run(columns, sample_fn=lambda m: values[m.column_name])
    write_reports(tmp_path, "canaryrun", result.manifest, result.column_results,
                  result.table_findings, ["csv", "json", "html"])
    return result


def test_no_raw_values_in_any_report_artifact(tmp_path) -> None:
    _scan_with_canaries(tmp_path)
    run_dir = tmp_path / "canaryrun"
    written = list(run_dir.iterdir())
    assert written, "expected report artifacts to be written"
    for path in written:
        content = path.read_text(encoding="utf-8")
        for label, value in CANARY.items():
            assert value not in content, f"{label} leaked into {path.name}"


def test_scan_results_carry_no_raw_values(tmp_path) -> None:
    result = _scan_with_canaries(tmp_path)
    blob = json.dumps([r.model_dump(mode="json") for r in result.column_results])
    for value in CANARY.values():
        assert value not in blob


def test_evidence_summary_is_explanatory_not_raw(tmp_path) -> None:
    result = _scan_with_canaries(tmp_path)
    ssn_col = next(r for r in result.column_results if r.column_name == "ssn")
    assert CANARY["ssn"] not in ssn_col.evidence_summary
    assert "column-name match" in ssn_col.evidence_summary
