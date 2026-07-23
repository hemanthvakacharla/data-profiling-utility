"""Configuration loading, merging, and hard security invariants."""

from __future__ import annotations

import pytest

from phi_pii_profiler.config import AppConfig, load_config, load_rules
from phi_pii_profiler.exceptions import ConfigError


def test_default_config_loads_and_is_valid() -> None:
    cfg = load_config()
    cfg.validate_invariants()
    assert cfg.connection.driver == "ODBC Driver 18 for SQL Server"
    assert cfg.sampling.default_rows <= cfg.sampling.maximum_rows
    assert cfg.security.store_raw_values is False


def test_rules_bundle_loads_all_files() -> None:
    rules = load_rules()
    assert set(rules) == {
        "column_names", "pii_patterns", "phi_patterns", "scoring", "exclusions"
    }
    assert rules["column_names"]["rules"]
    assert rules["pii_patterns"]["patterns"]
    assert rules["phi_patterns"]["patterns"]
    assert rules["scoring"]["weights"]


def test_overrides_are_deep_merged() -> None:
    cfg = load_config(overrides={"connection": {"server": "s.example.com"}})
    assert cfg.connection.server == "s.example.com"
    # untouched sibling keys survive the merge
    assert cfg.connection.driver == "ODBC Driver 18 for SQL Server"


def test_missing_config_dir_raises(tmp_path) -> None:
    with pytest.raises(ConfigError):
        load_config(config_dir=tmp_path)


def test_store_raw_values_is_rejected() -> None:
    cfg = AppConfig()
    cfg.security.store_raw_values = True
    with pytest.raises(ConfigError, match="store_raw_values"):
        cfg.validate_invariants()


def test_default_rows_cannot_exceed_maximum() -> None:
    cfg = AppConfig()
    cfg.sampling.default_rows = 10_000
    cfg.sampling.maximum_rows = 5_000
    with pytest.raises(ConfigError, match="default_rows"):
        cfg.validate_invariants()


def test_maximum_rows_hard_capped() -> None:
    cfg = AppConfig()
    cfg.sampling.maximum_rows = 10_000_000
    with pytest.raises(ConfigError, match="capped"):
        cfg.validate_invariants()


def test_unsupported_auth_mode_rejected() -> None:
    cfg = AppConfig()
    cfg.authentication.mode = "password"
    with pytest.raises(ConfigError, match="authentication.mode"):
        cfg.validate_invariants()


@pytest.mark.parametrize("mode", ["interactive_browser", "azure_cli"])
def test_supported_auth_modes(mode: str) -> None:
    cfg = AppConfig()
    cfg.authentication.mode = mode
    cfg.validate_invariants()
