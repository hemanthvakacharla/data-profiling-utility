"""Microsoft Entra authentication -> SQL access token, packed for ODBC.

Never prints, logs, stores, or returns the token in any report or config.
azure-identity is imported lazily so the detection pipeline/tests do not require it."""

from __future__ import annotations

import struct
import time
from dataclasses import dataclass
from typing import Any

from .config import AuthConfig
from .exceptions import AuthenticationError
from .safe_logging import get_logger

_SQL_SCOPE = "https://database.windows.net/.default"
# ODBC attribute for pre-authenticated Entra access token.
SQL_COPT_SS_ACCESS_TOKEN = 1256

_logger = get_logger(__name__)


@dataclass
class AccessToken:
    """Holds a token only long enough to open a connection. Not serializable
    to reports/config by design (no __str__ leak)."""

    _raw: str

    def __repr__(self) -> str:  # never expose the token
        return "AccessToken(<redacted>)"

    __str__ = __repr__

    def as_odbc_struct(self) -> bytes:
        """Pack token as UTF-16-LE with a 4-byte length prefix (ODBC format)."""
        token_bytes = self._raw.encode("utf-16-le")
        return struct.pack("<i", len(token_bytes)) + token_bytes


# Process-wide caches so the user signs in ONCE per session.
# Reusing the credential object is what lets azure-identity/MSAL renew silently;
# creating a new credential per call forced a fresh interactive MFA every time.
_credential_cache: dict[tuple, Any] = {}
_token_cache: dict[tuple, tuple[AccessToken, float]] = {}
_EXPIRY_SKEW_SECONDS = 300  # renew 5 minutes before actual expiry


def clear_token_cache() -> None:
    """Drop cached credentials/tokens (used on sign-out)."""
    _credential_cache.clear()
    _token_cache.clear()


def acquire_token(auth: AuthConfig, force_refresh: bool = False) -> AccessToken:
    """Acquire a SQL access token, reusing a cached token/credential when valid.

    One interactive sign-in per process; later calls are served from cache or
    renewed silently by the retained credential."""
    key = (auth.mode, auth.tenant_id, auth.client_id)
    now = time.time()

    if not force_refresh:
        cached = _token_cache.get(key)
        if cached and (cached[1] - now) > _EXPIRY_SKEW_SECONDS:
            _logger.debug("Reusing cached SQL access token")
            return cached[0]

    credential: Any = _credential_cache.get(key)
    try:
        if credential is not None:
            # retained credential -> silent renewal, no new MFA prompt
            token = credential.get_token(_SQL_SCOPE)
            access = AccessToken(_raw=token.token)
            _token_cache[key] = (access, float(getattr(token, "expires_on", now + 3600)))
            return access
    except Exception as exc:  # pragma: no cover - falls back to a fresh sign-in
        _logger.warning("Silent token renewal failed (%s); re-authenticating",
                        type(exc).__name__)
        _credential_cache.pop(key, None)

    try:
        if auth.mode == "interactive_browser":
            from azure.identity import InteractiveBrowserCredential

            kwargs: dict[str, str] = {}
            if auth.tenant_id:
                kwargs["tenant_id"] = auth.tenant_id
            if auth.client_id:
                kwargs["client_id"] = auth.client_id
            credential = InteractiveBrowserCredential(**kwargs)
        elif auth.mode == "azure_cli":
            from azure.identity import AzureCliCredential

            credential = AzureCliCredential()
        else:
            raise AuthenticationError(f"unsupported authentication mode: {auth.mode}")

        _logger.info("Acquiring SQL access token via %s (interactive sign-in)", auth.mode)
        token = credential.get_token(_SQL_SCOPE)
        access = AccessToken(_raw=token.token)
        # retain BOTH so subsequent calls are silent (no MFA prompt per click)
        _credential_cache[key] = credential
        _token_cache[key] = (access, float(getattr(token, "expires_on", now + 3600)))
        return access
    except AuthenticationError:
        raise
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise AuthenticationError(
            "azure-identity is not installed; run: pip install azure-identity"
        ) from exc
    except Exception as exc:  # pragma: no cover - network/MFA dependent
        # Never include token/exception internals that could leak secrets.
        raise AuthenticationError(f"token acquisition failed ({type(exc).__name__})") from exc
