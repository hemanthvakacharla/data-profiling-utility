"""Logging with a redaction filter. Operational info only — never raw PHI/PII,
tokens, connection strings, or authorization headers."""

from __future__ import annotations

import logging
import re

_REDACTIONS: list[tuple[re.Pattern[str], str]] = [
    # Bearer / access tokens (JWT-like)
    (re.compile(r"eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+"), "[REDACTED_TOKEN]"),
    (re.compile(r"(?i)\b(authorization|bearer)\b\s*[:=]?\s*\S+"), r"\1 [REDACTED]"),
    # Connection strings
    (re.compile(r"(?i)(pwd|password|access[_ ]?token)\s*=\s*[^;]+"), r"\1=[REDACTED]"),
    # SSN
    (re.compile(r"\b\d{3}-?\d{2}-?\d{4}\b"), "[REDACTED_SSN]"),
    # Email
    (re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    # Credit-card-ish 13-19 digit runs
    (re.compile(r"\b(?:\d[ \-]?){13,19}\b"), "[REDACTED_CARD]"),
    # Phone-ish
    (re.compile(r"\+?\d[\d\s().\-]{8,}\d"), "[REDACTED_PHONE]"),
]


class RedactionFilter(logging.Filter):
    """Scrubs known sensitive shapes from every log record's message."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
        except Exception:  # pragma: no cover - defensive
            return True
        for pattern, repl in _REDACTIONS:
            msg = pattern.sub(repl, msg)
        record.msg = msg
        record.args = ()
        return True


def redact(text: str) -> str:
    """Redact a string directly (used for safe error messages)."""
    out = text
    for pattern, repl in _REDACTIONS:
        out = pattern.sub(repl, out)
    return out


def get_logger(name: str = "phi_pii_profiler", level: int = logging.INFO) -> logging.Logger:
    logger = logging.getLogger(name)
    if not any(isinstance(f, RedactionFilter) for f in logger.filters):
        logger.addFilter(RedactionFilter())
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.addFilter(RedactionFilter())
        handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
        logger.addHandler(handler)
    logger.setLevel(level)
    logger.propagate = False
    return logger
