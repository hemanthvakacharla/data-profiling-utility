"""Render scan results to CSV / JSON / HTML.

Safety contract: this module only ever writes masked patterns and aggregates
that are already present in the models. It never derives or emits raw sampled
values -- there are none in ColumnResult / TableFinding to begin with.
"""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

import jinja2

from .models import Classification, ColumnResult, TableFinding

# Classification buckets used for the "probable PII / PHI" counts.
_PII_CLASSES = {
    Classification.DIRECT_PII,
    Classification.INDIRECT_PII,
    Classification.SENSITIVE_PII,
    Classification.ONLINE_IDENTIFIER,
    Classification.DEVICE_IDENTIFIER,
    Classification.LOCATION_INFORMATION,
    Classification.FINANCIAL_INFORMATION,
    Classification.QUASI_IDENTIFIER,
}
_PHI_CLASSES = {Classification.PHI, Classification.HEALTH_INFORMATION}
_MIN_CONFIDENCE = 50


def _flatten(r: ColumnResult) -> dict[str, object]:
    """One CSV row: enums -> .value, lists -> pipe-joined strings."""
    row: dict[str, object] = {}
    for key, val in r.model_dump(mode="json").items():
        if isinstance(val, list):
            row[key] = "|".join(str(v) for v in val)
        else:
            row[key] = val
    return row


def _aggregates(column_results: list[ColumnResult], manifest: dict) -> dict:
    counted = [c for c in column_results if c.confidence_score >= _MIN_CONFIDENCE]
    return {
        "n_schemas": len({c.schema_name for c in column_results}),
        "n_tables": len({(c.schema_name, c.table_name) for c in column_results}),
        "n_columns": len(column_results),
        "n_pii": sum(1 for c in counted if c.classification in _PII_CLASSES),
        "n_phi": sum(1 for c in counted if c.classification in _PHI_CLASSES),
        "band_distribution": dict(
            Counter(c.confidence_band.value for c in column_results)
        ),
        "risk_distribution": dict(
            Counter(c.privacy_risk_level.value for c in column_results)
        ),
        "skipped": manifest.get("skipped_columns", []),
        "errors": [
            c.model_dump(mode="json")
            for c in column_results
            if c.error_status != "OK"
        ],
    }


def render_html(
    manifest: dict,
    column_results: list[ColumnResult],
    table_findings: list[TableFinding],
) -> str:
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(Path(__file__).parent / "templates"),
        autoescape=True,
    )
    template = env.get_template("report.html")
    return template.render(
        manifest=manifest,
        columns=[c.model_dump(mode="json") for c in column_results],
        findings=[f.model_dump(mode="json") for f in table_findings],
        **_aggregates(column_results, manifest),
    )


def console_summary(
    column_results: list[ColumnResult],
    table_findings: list[TableFinding],
) -> str:
    agg = _aggregates(column_results, manifest={})
    lines = [
        f"Columns scanned: {agg['n_columns']} "
        f"across {agg['n_tables']} tables / {agg['n_schemas']} schemas",
        f"Probable PII columns: {agg['n_pii']}   Probable PHI columns: {agg['n_phi']}",
        f"Table-level findings: {len(table_findings)}",
        "Confidence bands: "
        + (", ".join(f"{k}={v}" for k, v in sorted(agg["band_distribution"].items())) or "none"),
        "Risk levels:      "
        + (", ".join(f"{k}={v}" for k, v in sorted(agg["risk_distribution"].items())) or "none"),
    ]
    return "\n".join(lines)


def write_reports(
    output_dir: Path,
    run_id: str,
    manifest: dict,
    column_results: list[ColumnResult],
    table_findings: list[TableFinding],
    formats: list[str],
) -> dict[str, Path]:
    run_dir = Path(output_dir) / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    written: dict[str, Path] = {}

    # Always write the manifest.
    manifest_path = run_dir / "run_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, default=str), encoding="utf-8")
    written["run_manifest"] = manifest_path

    fmts = {f.lower() for f in formats}

    if "csv" in fmts:
        path = run_dir / "column_results.csv"
        fieldnames = list(ColumnResult.model_fields.keys())
        with path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=fieldnames)
            w.writeheader()
            for r in column_results:
                w.writerow(_flatten(r))
        written["column_results.csv"] = path

    if "json" in fmts:
        cols_path = run_dir / "column_results.json"
        cols_path.write_text(
            json.dumps([c.model_dump(mode="json") for c in column_results], indent=2),
            encoding="utf-8",
        )
        written["column_results.json"] = cols_path

        tables_path = run_dir / "table_summary.json"
        tables_path.write_text(
            json.dumps([f.model_dump(mode="json") for f in table_findings], indent=2),
            encoding="utf-8",
        )
        written["table_summary.json"] = tables_path

    if "html" in fmts:
        html_path = run_dir / "report.html"
        html_path.write_text(
            render_html(manifest, column_results, table_findings), encoding="utf-8"
        )
        written["report.html"] = html_path

    return written
