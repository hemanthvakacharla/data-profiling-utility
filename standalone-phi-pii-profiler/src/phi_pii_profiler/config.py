"""Configuration models + loader. Config is externalized to config/*.yaml."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, ValidationError

from .exceptions import ConfigError

CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"


class ConnectionConfig(BaseModel):
    server: str = ""
    database: str = ""
    driver: str = "ODBC Driver 18 for SQL Server"
    connection_timeout_seconds: int = 30
    query_timeout_seconds: int = 120


class AuthConfig(BaseModel):
    mode: str = "interactive_browser"  # interactive_browser | azure_cli
    tenant_id: str | None = None
    client_id: str | None = None


class ScanConfig(BaseModel):
    include_schemas: list[str] = Field(default_factory=lambda: ["*"])
    exclude_schemas: list[str] = Field(default_factory=lambda: ["sys", "INFORMATION_SCHEMA"])
    include_tables: list[str] = Field(default_factory=lambda: ["*"])
    exclude_tables: list[str] = Field(default_factory=list)
    include_views: bool = False


class SamplingConfig(BaseModel):
    enabled: bool = True
    default_rows: int = 500
    maximum_rows: int = 5000
    maximum_columns_per_query: int = 10
    maximum_text_length: int = 500
    include_nulls: bool = False
    store_samples: bool = False


class DetectionConfig(BaseModel):
    fuzzy_match_threshold: int = 85
    minimum_regex_match_percentage: int = 60
    confidence_threshold: int = 50


class SecurityConfig(BaseModel):
    allow_masked_examples: bool = False
    store_raw_values: bool = False
    log_sql_queries: bool = False


class OutputConfig(BaseModel):
    formats: list[str] = Field(default_factory=lambda: ["csv", "json", "html"])


class AppConfig(BaseModel):
    rule_version: str = "0.0.0"
    connection: ConnectionConfig = Field(default_factory=ConnectionConfig)
    authentication: AuthConfig = Field(default_factory=AuthConfig)
    scan: ScanConfig = Field(default_factory=ScanConfig)
    sampling: SamplingConfig = Field(default_factory=SamplingConfig)
    detection: DetectionConfig = Field(default_factory=DetectionConfig)
    security: SecurityConfig = Field(default_factory=SecurityConfig)
    output: OutputConfig = Field(default_factory=OutputConfig)

    def validate_invariants(self) -> None:
        """Enforce hard security invariants regardless of what a user set."""
        s = self.sampling
        if s.default_rows > s.maximum_rows:
            raise ConfigError("sampling.default_rows cannot exceed sampling.maximum_rows")
        if s.maximum_rows > 50000:
            raise ConfigError("sampling.maximum_rows is capped at 50000 for safety")
        if self.security.store_raw_values:
            raise ConfigError("security.store_raw_values must be false; raw values are never stored")
        if self.authentication.mode not in {"interactive_browser", "azure_cli"}:
            raise ConfigError(f"unsupported authentication.mode: {self.authentication.mode}")


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise ConfigError(f"missing config file: {path.name}")
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(
    config_dir: Path | None = None, overrides: dict[str, Any] | None = None
) -> AppConfig:
    """Load config/default.yaml, apply optional overrides, validate."""
    cdir = config_dir or CONFIG_DIR
    data = _load_yaml(cdir / "default.yaml")
    if overrides:
        data = _deep_merge(data, overrides)
    try:
        cfg = AppConfig(**data)
    except ValidationError as exc:  # pragma: no cover - surfaced to CLI
        raise ConfigError(f"invalid configuration: {exc}") from exc
    cfg.validate_invariants()
    return cfg


def load_rules(config_dir: Path | None = None) -> dict[str, Any]:
    """Load the rule/pattern/scoring YAML bundle used by the detection pipeline."""
    cdir = config_dir or CONFIG_DIR
    return {
        "column_names": _load_yaml(cdir / "column_names.yaml"),
        "pii_patterns": _load_yaml(cdir / "pii_patterns.yaml"),
        "phi_patterns": _load_yaml(cdir / "phi_patterns.yaml"),
        "scoring": _load_yaml(cdir / "scoring.yaml"),
        "exclusions": _load_yaml(cdir / "exclusions.yaml"),
    }
