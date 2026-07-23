"""Typed exceptions. Messages here must never contain raw sampled values or tokens."""


class PhiPiiError(Exception):
    """Base class for all application errors."""


class ConfigError(PhiPiiError):
    """Invalid or missing configuration."""


class AuthenticationError(PhiPiiError):
    """Token acquisition / MFA failure."""


class ConnectionError_(PhiPiiError):
    """ODBC connection / driver / network failure."""


class QueryTimeoutError(PhiPiiError):
    """A query exceeded the configured timeout."""


class UnsafeQueryError(PhiPiiError):
    """The query guard rejected a query as unsafe."""


class MetadataError(PhiPiiError):
    """Metadata discovery failed."""
