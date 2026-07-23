"""Masking helpers. The utility never emits raw sensitive values — only masked
patterns or aggregate summaries. Used by statistics/reporting/logging."""

from __future__ import annotations

import re

_DIGIT = re.compile(r"\d")
_ALPHA = re.compile(r"[A-Za-z]")


def mask_value(value: str) -> str:
    """Structure-preserving mask: digits -> 9, letters -> X, keep last 4 chars class.

    "123-45-6789" -> "999-99-9999", "john@x.com" -> "XXXX@X.XXX".
    Never returns the original characters.
    """
    if value is None:
        return ""
    out = _DIGIT.sub("9", str(value))
    out = _ALPHA.sub("X", out)
    return out


def pattern_summary(masked_values: list[str], top_n: int = 3) -> dict[str, float]:
    """Aggregate masked patterns into percentages. Input MUST already be masked."""
    if not masked_values:
        return {}
    total = len(masked_values)
    counts: dict[str, int] = {}
    for m in masked_values:
        counts[m] = counts.get(m, 0) + 1
    ranked = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)
    summary: dict[str, float] = {}
    kept = 0
    for pat, cnt in ranked[:top_n]:
        summary[pat] = round(100.0 * cnt / total, 1)
        kept += cnt
    if kept < total:
        summary["Other"] = round(100.0 * (total - kept) / total, 1)
    return summary
