"""Sampling must always be bounded, explicit-column, and never touch excluded
or binary/large-object columns."""

from __future__ import annotations

import pytest

from phi_pii_profiler.config import load_config, load_rules
from phi_pii_profiler.models import ColumnMetadata
from phi_pii_profiler.query_guard import assert_safe_query
from phi_pii_profiler.sampling import SafeSampler


class FakeConn:
    """Records every query issued so tests can assert on them."""

    def __init__(self, rows=None):
        self.queries: list[str] = []
        self._rows = rows if rows is not None else [{"val": "x"}]

    def execute_query(self, query, parameters=None):
        self.queries.append(query)
        return self._rows


def _meta(column_name="email", data_type="nvarchar", schema="dbo", table="member"):
    return ColumnMetadata(
        schema_name=schema, table_name=table, object_type="BASE TABLE",
        column_name=column_name, ordinal_position=1, data_type=data_type,
        max_length=255, nullable=True,
    )


@pytest.fixture
def sampler_and_conn():
    cfg = load_config()
    conn = FakeConn()
    return SafeSampler(conn, cfg, load_rules().get("exclusions", {})), conn, cfg


def test_query_is_bounded_and_explicit(sampler_and_conn) -> None:
    sampler, conn, cfg = sampler_and_conn
    sampler.sample_column(_meta())
    sql = conn.queries[0]
    assert "SELECT TOP (" in sql
    assert "*" not in sql
    assert "IS NOT NULL" in sql
    assert "[dbo].[member]" in sql
    assert_safe_query(sql)  # must survive the guard


def test_row_request_capped_at_maximum(sampler_and_conn) -> None:
    sampler, conn, cfg = sampler_and_conn
    sampler.sample_column(_meta(), rows=10_000_000)
    assert f"TOP ({cfg.sampling.maximum_rows})" in conn.queries[0]


def test_default_rows_used_when_unspecified(sampler_and_conn) -> None:
    sampler, conn, cfg = sampler_and_conn
    sampler.sample_column(_meta())
    assert f"TOP ({cfg.sampling.default_rows})" in conn.queries[0]


@pytest.mark.parametrize(
    "data_type", ["varbinary", "binary", "image", "geography", "geometry", "xml", "timestamp"]
)
def test_binary_and_lob_types_never_sampled(sampler_and_conn, data_type: str) -> None:
    sampler, _, _ = sampler_and_conn
    assert sampler.should_sample(_meta(data_type=data_type)) is False


def test_sampling_disabled_blocks_all_sampling(sampler_and_conn) -> None:
    sampler, _, cfg = sampler_and_conn
    cfg.sampling.enabled = False
    assert sampler.should_sample(_meta()) is False


def test_excluded_column_not_sampled() -> None:
    cfg = load_config()
    sampler = SafeSampler(
        FakeConn(), cfg, {"never_sample_types": [], "exclude_columns": ["dbo.member.email"]}
    )
    assert sampler.should_sample(_meta()) is False
    assert sampler.should_sample(_meta(column_name="other")) is True


def test_excluded_substring_not_sampled() -> None:
    cfg = load_config()
    sampler = SafeSampler(
        FakeConn(), cfg, {"never_sample_types": [], "exclude_column_substrings": ["secret"]}
    )
    assert sampler.should_sample(_meta(column_name="secret_note")) is False


def test_long_values_truncated_to_max_text_length() -> None:
    cfg = load_config()
    long_value = "A" * 5000
    sampler = SafeSampler(FakeConn([{"val": long_value}]), cfg, {})
    out = sampler.sample_column(_meta())
    assert len(out[0]) == cfg.sampling.maximum_text_length


def test_nulls_are_dropped() -> None:
    cfg = load_config()
    sampler = SafeSampler(FakeConn([{"val": None}, {"val": "a"}]), cfg, {})
    assert sampler.sample_column(_meta()) == ["a"]


def test_injection_column_name_is_escaped_and_still_blocked() -> None:
    """Defense in depth: the payload is escaped into ONE literal identifier, and
    the query guard additionally refuses to execute a query containing ';'/'--'."""
    from phi_pii_profiler.exceptions import UnsafeQueryError
    from phi_pii_profiler.query_guard import assert_safe_query

    cfg = load_config()
    sampler = SafeSampler(FakeConn(), cfg, {})
    q = sampler._build_query(_meta(column_name="a];DROP TABLE t--"), 10)
    assert "[a]];DROP TABLE t--]" in q, "']' must be doubled, neutralising the payload"
    with pytest.raises(UnsafeQueryError):
        assert_safe_query(q)


def test_real_world_column_names_now_sample(sampler_and_conn) -> None:
    """Names that used to be rejected must now profile successfully."""
    sampler, conn, _ = sampler_and_conn
    for name in ("order-details", "2024_sales", "dbo$tmp", "Order#1", "Ünïcode"):
        sampler.sample_column(_meta(column_name=name))
    assert len(conn.queries) == 5
