"""Deterministic intent classification for the guided profiling chat.

No LLM and NO generated SQL: a question is mapped to a fixed intent, and each
intent runs a hand-written query against the local metadata cache / persisted
profiling results. Unrecognised input returns a guided menu rather than a guess.
"""

from __future__ import annotations

import enum
import re


class Intent(str, enum.Enum):
    LIST_DATABASES = "LIST_DATABASES"
    LIST_SCHEMAS = "LIST_SCHEMAS"
    LIST_TABLES = "LIST_TABLES"
    SHOW_COLUMNS = "SHOW_COLUMNS"
    PROFILE_SUMMARY = "PROFILE_SUMMARY"
    NULL_ANALYSIS = "NULL_ANALYSIS"
    SENSITIVE_FINDINGS = "SENSITIVE_FINDINGS"
    UNIQUENESS = "UNIQUENESS"
    RUN_HISTORY = "RUN_HISTORY"
    LAST_PROFILED = "LAST_PROFILED"
    SHOW_ERRORS = "SHOW_ERRORS"
    START_PROFILE = "START_PROFILE"
    SELECT_CONTEXT = "SELECT_CONTEXT"
    HELP = "HELP"
    UNKNOWN = "UNKNOWN"


# Ordered: first match wins, so specific patterns precede generic ones.
_RULES: list[tuple[Intent, re.Pattern[str]]] = [
    (Intent.SENSITIVE_FINDINGS, re.compile(
        r"\b(phi|pii|sensitive|confidential|personal data|classif)\w*", re.I)),
    (Intent.NULL_ANALYSIS, re.compile(r"\bnull|empty|blank|missing\b", re.I)),
    (Intent.UNIQUENESS, re.compile(r"\buniqu|distinct|duplicate\w*", re.I)),
    (Intent.SHOW_ERRORS, re.compile(r"\berror|fail|problem\w*", re.I)),
    (Intent.START_PROFILE, re.compile(
        r"\b(start|run|profile it|re-?profile|new profile|profile this)\b", re.I)),
    (Intent.RUN_HISTORY, re.compile(r"\b(history|previous run|recent run|past run|runs)\b", re.I)),
    (Intent.LAST_PROFILED, re.compile(r"\b(last profiled|when was|freshness|how old)\b", re.I)),
    (Intent.SHOW_COLUMNS, re.compile(r"\bcolumn|field|data type|schema of\b", re.I)),
    (Intent.LIST_TABLES, re.compile(r"\btables?\b", re.I)),
    (Intent.LIST_SCHEMAS, re.compile(r"\bschemas?\b", re.I)),
    (Intent.LIST_DATABASES, re.compile(r"\bdatabases?\b", re.I)),
    (Intent.PROFILE_SUMMARY, re.compile(
        r"\b(summary|overview|profile|how many rows|row count|tell me about)\b", re.I)),
    (Intent.HELP, re.compile(r"\b(help|what can you|options|how do i)\b", re.I)),
]

# database.schema.table typed directly by the user
_FQN = re.compile(r"^\s*([\w $#.\-]+?)\.([\w $#\-]+?)\.([\w $#\-]+?)\s*$")


def parse_fqn(text: str) -> tuple[str, str, str] | None:
    """Parse a fully-qualified `database.schema.table` reference."""
    m = _FQN.match(text or "")
    if not m:
        return None
    return m.group(1), m.group(2), m.group(3)


def classify(text: str) -> Intent:
    """Map free text to a fixed intent. Never guesses SQL."""
    if not text or not text.strip():
        return Intent.HELP
    if parse_fqn(text):
        return Intent.SELECT_CONTEXT
    for intent, pattern in _RULES:
        if pattern.search(text):
            return intent
    return Intent.UNKNOWN


def suggestions_for(level: str) -> list[str]:
    """Suggested questions so the user rarely has to type."""
    if level == "table":
        return [
            "Show me the profiling summary.",
            "Which columns contain nulls?",
            "Which columns appear to contain PHI or PII?",
            "Which columns are unique?",
            "When was this table last profiled?",
            "Show profiling errors.",
            "Show the column list and data types.",
            "Start a new profiling run for this table.",
        ]
    if level == "schema":
        return [
            "List tables in this schema.",
            "Which tables have sensitive data?",
            "Which tables have not been profiled recently?",
            "Show recent profiling runs.",
        ]
    if level == "database":
        return [
            "List schemas.",
            "Which schemas contain sensitive data?",
            "Show recent profiling runs.",
            "List tables.",
        ]
    return [
        "Select a database",
        "View recent profiling runs",
        "View sensitive-data findings",
        "Start a new profile",
    ]
