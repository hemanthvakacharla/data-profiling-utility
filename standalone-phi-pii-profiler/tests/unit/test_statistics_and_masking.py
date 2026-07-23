"""Statistical profiling and masking helpers."""

from __future__ import annotations

from phi_pii_profiler.masking import mask_value, pattern_summary
from phi_pii_profiler.statistics import compute_statistics


def test_empty_column_stats() -> None:
    stats = compute_statistics([])
    assert stats.sample_count == 0
    assert stats.non_null_count == 0
    assert stats.null_percentage == 0.0


def test_all_null_column() -> None:
    stats = compute_statistics([None, None, "  "])
    assert stats.sample_count == 3
    assert stats.non_null_count == 0
    assert stats.null_percentage == 100.0


def test_basic_aggregates() -> None:
    stats = compute_statistics(["abc", "de", None, "fghi"])
    assert stats.sample_count == 4
    assert stats.non_null_count == 3
    assert stats.null_percentage == 25.0
    assert stats.min_length == 2
    assert stats.max_length == 4
    assert stats.avg_length == 3.0
    assert stats.distinct_count == 3
    assert stats.uniqueness_ratio == 1.0


def test_uniqueness_ratio_with_duplicates() -> None:
    stats = compute_statistics(["a", "a", "b", "b"])
    assert stats.distinct_count == 2
    assert stats.uniqueness_ratio == 0.5


def test_character_composition() -> None:
    numeric = compute_statistics(["123", "456"])
    assert numeric.numeric_percentage == 100.0
    alpha = compute_statistics(["abc", "def"])
    assert alpha.alpha_percentage == 100.0
    special = compute_statistics(["a@b.com"])
    assert special.special_percentage == 100.0


def test_date_parse_percentage() -> None:
    stats = compute_statistics(["2026-01-01", "2026-02-02", "not a date", "zzz"])
    assert stats.date_parse_percentage == 50.0


def test_pattern_summary_is_masked_and_sums_to_100() -> None:
    stats = compute_statistics(["123-45-6789", "987-65-4321", "abc"])
    assert "999-99-9999" in stats.pattern_summary
    for pattern in stats.pattern_summary:
        assert not any(ch.isdigit() and ch != "9" for ch in pattern)
    assert round(sum(stats.pattern_summary.values())) == 100


def test_stats_never_expose_raw_values() -> None:
    stats = compute_statistics(["123-45-6789"] * 10)
    assert "123-45-6789" not in str(stats.model_dump())


def test_mask_value_shapes() -> None:
    assert mask_value("123-45-6789") == "999-99-9999"
    assert mask_value("AB12") == "XX99"
    assert mask_value("") == ""
    assert mask_value(None) == ""  # type: ignore[arg-type]


def test_pattern_summary_empty() -> None:
    assert pattern_summary([]) == {}


def test_pattern_summary_buckets_tail_into_other() -> None:
    values = ["9"] * 10 + ["X"] * 5 + ["A"] * 3 + ["B"] * 2 + ["C"] * 1
    summary = pattern_summary(values, top_n=2)
    assert "Other" in summary
    assert round(sum(summary.values())) == 100
