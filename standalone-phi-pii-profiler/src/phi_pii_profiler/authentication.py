"""Microsoft Entra authentication -> SQL access token, packed for ODBC.

Never prints, logs, stores, or returns the token in any report or config.
azure-identity is imported lazily so the detection pipeline/tests do not require it."""

from __future__ import annotations

import struct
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


def acquire_token(auth: AuthConfig) -> AccessToken:
    """Acquire a SQL access token via interactive browser MFA or Azure CLI."""
    credential: Any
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

        _logger.info("Acquiring SQL access token via %s", auth.mode)
        token = credential.get_token(_SQL_SCOPE)
        return AccessToken(_raw=token.token)
    except AuthenticationError:
        raise
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise AuthenticationError(
            "azure-identity is not installed; run: pip install azure-identity"
        ) from exc
    except Exception as exc:  # pragma: no cover - network/MFA dependent
        # Never include token/exception internals that could leak secrets.
        raise AuthenticationError(f"token acquisition failed ({type(exc).__name__})") from exc
