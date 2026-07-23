"""Statistical profiling of a sampled column. Computes only aggregates and
masked pattern summaries — never retains or emits raw values."""

from __future__ import annotations

from dateutil import parser as date_parser

from .masking import mask_value, pattern_summary
from .models import ColumnStatistics


def _char_class_percentages(values: list[str]) -> tuple[float, float, float, float]:
    """Return (numeric%, alpha%, alphanumeric%, special%) by whole-value shape."""
    if not values:
        return 0.0, 0.0, 0.0, 0.0
    n = len(values)
    numeric = alpha = alnum = special = 0
    for v in values:
        s = str(v)
        stripped = s.replace(" ", "").replace("-", "")
        if stripped.isdigit():
            numeric += 1
        elif s.isalpha():
            alpha += 1
        elif s.isalnum():
            alnum += 1
        else:
            special += 1
    return (
        round(100.0 * numeric / n, 1),
        round(100.0 * alpha / n, 1),
        round(100.0 * alnum / n, 1),
        round(100.0 * special / n, 1),
    )


def _date_parse_percentage(values: list[str]) -> float:
    if not values:
        return 0.0
    ok = 0
    for v in values:
        try:
            date_parser.parse(str(v))
            ok += 1
        except (ValueError, OverflowError, TypeError):
            pass
    return round(100.0 * ok / len(values), 1)


def compute_statistics(sampled: list[str | None]) -> ColumnStatistics:
    """`sampled` is the raw sampled column (may contain None). Values are used
    transiently to compute aggregates + masked pattern summary, then discarded."""
    total = len(sampled)
    non_null = [str(v) for v in sampled if v is not None and str(v).strip() != ""]
    nn = len(non_null)
    if nn == 0:
        return ColumnStatistics(
            sample_count=total,
            non_null_count=0,
            null_percentage=100.0 if total else 0.0,
        )
    lengths = [len(v) for v in non_null]
    distinct = len(set(non_null))
    numeric_p, alpha_p, alnum_p, special_p = _char_class_percentages(non_null)
    masked = [mask_value(v) for v in non_null]
    return ColumnStatistics(
        sample_count=total,
        non_null_count=nn,
        null_percentage=round(100.0 * (total - nn) / total, 1) if total else 0.0,
        distinct_count=distinct,
        uniqueness_ratio=round(distinct / nn, 3),
        min_length=min(lengths),
        max_length=max(lengths),
        avg_length=round(sum(lengths) / nn, 1),
        numeric_percentage=numeric_p,
        alpha_percentage=alpha_p,
        alphanumeric_percentage=alnum_p,
        special_percentage=special_p,
        date_parse_percentage=_date_parse_percentage(non_null),
        pattern_summary=pattern_summary(masked),
    )
