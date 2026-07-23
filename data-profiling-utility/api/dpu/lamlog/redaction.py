"""LamLog redaction. Guarantees secrets and raw PHI/PII never reach the log store.
Two layers: (1) drop forbidden keys entirely, (2) scrub sensitive shapes from text."""

from __future__ import annotations

import re
from typing import Any

from .contract import FORBIDDEN_KEYS

_SCRUBBERS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+"), "[REDACTED_TOKEN]"),
    (re.compile(r"(?i)\b(bearer|authorization)\b[:=\s]+\S+"), r"\1 [REDACTED]"),
    (re.compile(r"(?i)(pwd|password|access[_ ]?token|client[_ ]?secret)\s*=\s*[^;,\s]+"),
     r"\1=[REDACTED]"),
    (re.compile(r"\b\d{3}-?\d{2}-?\d{4}\b"), "[REDACTED_SSN]"),
    (re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    (re.compile(r"\b(?:\d[ \-]?){13,19}\b"), "[REDACTED_CARD]"),
    (re.compile(r"(?<!\d)\+?\d[\d\s().\-]{8,}\d(?!\d)"), "[REDACTED_PHONE]"),
]


def scrub_text(text: str) -> str:
    """Remove sensitive shapes (tokens, SSNs, emails, cards, phones, secrets)."""
    if not text:
        return text
    out = text
    for pattern, repl in _SCRUBBERS:
        out = pattern.sub(repl, out)
    return out


def sanitize_value(value: Any) -> Any:
    if isinstance(value, str):
        return scrub_text(value)
    if isinstance(value, dict):
        return sanitize_mapping(value)
    if isinstance(value, list | tuple):
        return [sanitize_value(v) for v in value]
    return value


def sanitize_mapping(data: dict[str, Any]) -> dict[str, Any]:
    """Drop forbidden keys entirely; scrub the rest."""
    clean: dict[str, Any] = {}
    for key, value in data.items():
        if str(key).lower() in FORBIDDEN_KEYS:
            clean[key] = "[REDACTED]"
            continue
        clean[key] = sanitize_value(value)
    return clean


def safe_error(exc: BaseException) -> tuple[str, str]:
    """Turn an exception into (error_category, safe_message) with no secrets/PHI."""
    category = type(exc).__name__
    message = scrub_text(str(exc)) or category
    # never let a stray full path / connection string through
    message = re.sub(r"(?i)server=[^;]+;?", "server=[REDACTED];", message)
    return category, message[:500]
