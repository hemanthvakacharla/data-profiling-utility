"""Detection pipeline. Ties metadata -> name detection -> sampling decision ->
regex/validators/statistics -> cross-column context -> scoring -> results.

Designed to run offline: `run()` takes a `sample_fn` callable, so the whole
pipeline is testable without a database."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from . import __version__
from .config import AppConfig
from .context_detector import analyze_table
from .models import ColumnMetadata, ColumnResult, ColumnStatistics, TableFinding
from .name_detector import NameDetector
from .regex_detector import RegexDetector
from .safe_logging import get_logger
from .scoring import ScoredColumn, ScoringEngine
from .statistics import compute_statistics

_logger = get_logger(__name__)

# meta -> sampled values (list, may contain None) or None if not sampled
SampleFn = Callable[[ColumnMetadata], "list[str | None] | None"]


@dataclass
class ScanResult:
    column_results: list[ColumnResult]
    table_findings: list[TableFinding]
    manifest: dict[str, Any] = field(default_factory=dict)


class Orchestrator:
    def __init__(self, config: AppConfig, rules: dict[str, Any], run_id: str):
        self.config = config
        self.rules = rules
        self.run_id = run_id
        self.rule_version = str(rules.get("scoring", {}).get("version", config.rule_version))
        self.name_detector = NameDetector(rules, config.detection.fuzzy_match_threshold)
        self.regex_detector = RegexDetector(rules)
        self.scoring = ScoringEngine(rules)

    def _profile_column(
        self, meta: ColumnMetadata, sampled: list[str | None] | None
    ) -> tuple[ScoredColumn, ColumnStatistics]:
        name_matches = self.name_detector.detect(meta.column_name)
        is_generic = self.name_detector.is_generic_id_name(meta.column_name)
        if sampled is not None:
            regex_results = self.regex_detector.detect([v for v in sampled if v is not None])
            stats = compute_statistics(sampled)
            value_analyzed = True
        else:
            regex_results = []
            stats = ColumnStatistics(sample_count=0)
            value_analyzed = False
        scored = self.scoring.score(name_matches, regex_results, stats, is_generic, value_analyzed)
        return scored, stats

    def run(
        self,
        columns: list[ColumnMetadata],
        sample_fn: SampleFn | None = None,
        metadata_only: bool = False,
        name_analysis_only: bool = False,
    ) -> ScanResult:
        started = datetime.now(UTC).isoformat()
        do_values = not (metadata_only or name_analysis_only) and sample_fn is not None

        scored_by_key: dict[tuple[str, str, str], ScoredColumn] = {}
        stats_by_key: dict[tuple[str, str, str], ColumnStatistics] = {}
        meta_by_key: dict[tuple[str, str, str], ColumnMetadata] = {}
        skipped: list[str] = []

        for meta in columns:
            key = (meta.schema_name, meta.table_name, meta.column_name)
            meta_by_key[key] = meta
            sampled: list[str | None] | None = None
            if do_values and sample_fn is not None:
                sampled = sample_fn(meta)
                if sampled is None:
                    skipped.append(".".join(key))
            scored, stats = self._profile_column(meta, sampled)
            scored_by_key[key] = scored
            stats_by_key[key] = stats

        # cross-column context per table
        table_findings: list[TableFinding] = []
        by_table: dict[tuple[str, str], dict[str, ScoredColumn]] = defaultdict(dict)
        for (sch, tbl, col), scored in scored_by_key.items():
            by_table[(sch, tbl)][col] = scored
        for (sch, tbl), cols in by_table.items():
            finding = analyze_table(sch, tbl, cols, self.scoring)
            if finding is not None:
                table_findings.append(finding)

        completed = datetime.now(UTC).isoformat()
        results = [
            self._to_result(meta_by_key[k], scored_by_key[k], stats_by_key[k], started, completed)
            for k in meta_by_key
        ]

        manifest = self._manifest(started, completed, columns, results, skipped,
                                  metadata_only, name_analysis_only)
        _logger.info(
            "Scan complete: %d columns, %d table findings", len(results), len(table_findings)
        )
        return ScanResult(results, table_findings, manifest)

    def _to_result(
        self,
        meta: ColumnMetadata,
        scored: ScoredColumn,
        stats: ColumnStatistics,
        started: str,
        completed: str,
    ) -> ColumnResult:
        return ColumnResult(
            run_id=self.run_id,
            scan_started_at=started,
            scan_completed_at=completed,
            server=self.config.connection.server,
            database=self.config.connection.database,
            schema_name=meta.schema_name,
            table_name=meta.table_name,
            object_type=meta.object_type,
            column_name=meta.column_name,
            ordinal_position=meta.ordinal_position,
            source_data_type=meta.data_type,
            max_length=meta.max_length,
            nullable=meta.nullable,
            estimated_table_rows=meta.estimated_table_rows,
            sample_count=stats.sample_count,
            classification=scored.classification,
            sensitive_type=scored.sensitive_type,
            confidence_score=scored.confidence_score,
            confidence_band=scored.confidence_band,
            privacy_risk_level=scored.privacy_risk_level,
            name_match_score=scored.name_match_score,
            regex_match_percentage=scored.regex_match_percentage,
            validator_pass_percentage=scored.validator_pass_percentage,
            uniqueness_ratio=stats.uniqueness_ratio,
            matched_rule_ids=scored.matched_rule_ids,
            detection_methods=scored.detection_methods,
            evidence_summary=scored.evidence_summary,
            recommended_action=scored.recommended_action,
            review_status="PENDING",
            rule_version=self.rule_version,
            application_version=__version__,
            error_status="OK",
            error_message_safe="",
        )

    def _manifest(
        self,
        started: str,
        completed: str,
        columns: list[ColumnMetadata],
        results: list[ColumnResult],
        skipped: list[str],
        metadata_only: bool,
        name_analysis_only: bool,
    ) -> dict[str, Any]:
        schemas = {c.schema_name for c in columns}
        tables = {(c.schema_name, c.table_name) for c in columns}
        return {
            "run_id": self.run_id,
            "scan_started_at": started,
            "scan_completed_at": completed,
            "server": self.config.connection.server,
            "database": self.config.connection.database,
            "application_version": __version__,
            "rule_version": self.rule_version,
            "mode": (
                "metadata_only" if metadata_only
                else "name_analysis_only" if name_analysis_only
                else "full_scan"
            ),
            "n_schemas": len(schemas),
            "n_tables": len(tables),
            "n_columns": len(columns),
            "skipped_columns": skipped,
            "confidence_threshold": self.config.detection.confidence_threshold,
        }
