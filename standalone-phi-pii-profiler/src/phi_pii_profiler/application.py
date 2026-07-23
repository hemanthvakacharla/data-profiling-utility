"""Application service layer: wires config, connection, metadata, sampling,
orchestration, and reporting for each CLI command."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from .config import AppConfig, load_config, load_rules
from .connection import FabricSqlConnection
from .metadata import MetadataDiscovery
from .models import ColumnMetadata
from .orchestrator import Orchestrator, ScanResult
from .reporting import console_summary, write_reports
from .safe_logging import get_logger
from .sampling import SafeSampler

_logger = get_logger(__name__)


class Application:
    def __init__(
        self,
        config: AppConfig,
        rules: dict[str, Any],
        connection: FabricSqlConnection | None = None,
    ):
        self.config = config
        self.rules = rules
        self._connection = connection

    @classmethod
    def from_config(cls, overrides: dict[str, Any] | None = None) -> Application:
        config = load_config(overrides=overrides)
        rules = load_rules()
        return cls(config, rules)

    @staticmethod
    def new_run_id() -> str:
        return uuid.uuid4().hex

    def _conn(self) -> FabricSqlConnection:
        if self._connection is None:
            self._connection = FabricSqlConnection(self.config)
        return self._connection

    # ---- commands ------------------------------------------------------
    def connection_test(self) -> bool:
        conn = self._conn()
        try:
            return conn.test_connection()
        finally:
            conn.close()

    def discover(self) -> list[ColumnMetadata]:
        conn = self._conn()
        try:
            return MetadataDiscovery(conn, self.config).discover_columns()
        finally:
            conn.close()

    def scan(
        self,
        output_dir: Path,
        metadata_only: bool = False,
        name_analysis_only: bool = False,
        sample_rows: int | None = None,
        overwrite: bool = False,
    ) -> ScanResult:
        run_id = self.new_run_id()
        conn = self._conn()
        try:
            columns = MetadataDiscovery(conn, self.config).discover_columns()
            sampler = SafeSampler(conn, self.config, self.rules.get("exclusions", {}))

            def sample_fn(meta: ColumnMetadata) -> list[str | None] | None:
                if not sampler.should_sample(meta):
                    return None
                return sampler.sample_column(meta, sample_rows)

            orch = Orchestrator(self.config, self.rules, run_id)
            result = orch.run(
                columns,
                sample_fn=sample_fn,
                metadata_only=metadata_only,
                name_analysis_only=name_analysis_only,
            )
        finally:
            conn.close()

        self._write(output_dir, run_id, result, overwrite)
        return result

    def _write(
        self, output_dir: Path, run_id: str, result: ScanResult, overwrite: bool
    ) -> dict[str, Path]:
        run_dir = output_dir / run_id
        if run_dir.exists() and not overwrite and any(run_dir.iterdir()):
            raise FileExistsError(f"output dir not empty: {run_dir} (use --overwrite)")
        artifacts = write_reports(
            output_dir,
            run_id,
            result.manifest,
            result.column_results,
            result.table_findings,
            self.config.output.formats,
        )
        _logger.info("Wrote %d report artifacts to %s", len(artifacts), run_dir)
        return artifacts

    def summary(self, result: ScanResult) -> str:
        return console_summary(result.column_results, result.table_findings)

    def validate_config(self) -> None:
        # load_config already validated invariants; re-run to surface errors here.
        self.config.validate_invariants()
        _logger.info("Configuration is valid (rule_version=%s)", self.config.rule_version)
