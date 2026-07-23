"""Microsoft Entra ID sign-in via OAuth2 Authorization Code Flow + PKCE (MSAL).

The app never sees the user's password and never stores tokens: we exchange the
code, read the ID-token claims to build an AuthUser, and discard the tokens."""

from __future__ import annotations

from typing import Any

from ..config import Settings
from .models import AuthUser


class EntraClient:
    """Thin wrapper over MSAL. Import of msal is lazy so tests/dev without it work."""

    def __init__(self, settings: Settings):
        self.settings = settings

    @property
    def configured(self) -> bool:
        return bool(self.settings.entra_tenant_id and self.settings.entra_client_id)

    def _app(self):  # pragma: no cover - requires msal + real tenant
        import msal

        authority = f"https://login.microsoftonline.com/{self.settings.entra_tenant_id}"
        if self.settings.entra_client_secret:
            return msal.ConfidentialClientApplication(
                self.settings.entra_client_id,
                authority=authority,
                client_credential=self.settings.entra_client_secret,
            )
        return msal.PublicClientApplication(self.settings.entra_client_id, authority=authority)

    def build_auth_url(self, state: str, pkce_verifier: str) -> str:  # pragma: no cover
        import hashlib

        challenge = _pkce_challenge(pkce_verifier)
        result = self._app().get_authorization_request_url(
            self.settings.entra_scopes,
            state=state,
            redirect_uri=self.settings.entra_redirect_uri,
            code_challenge=challenge,
            code_challenge_method="S256",
        )
        return result

    def exchange_code(self, code: str, pkce_verifier: str) -> AuthUser:  # pragma: no cover
        result = self._app().acquire_token_by_authorization_code(
            code,
            scopes=self.settings.entra_scopes,
            redirect_uri=self.settings.entra_redirect_uri,
            code_verifier=pkce_verifier,
        )
        if "id_token_claims" not in result:
            from ..web.envelope import ApiError, ErrorCode

            raise ApiError(ErrorCode.MFA_REQUIRED, "Authentication did not complete")
        return user_from_claims(result["id_token_claims"])
        # tokens intentionally discarded


def user_from_claims(claims: dict[str, Any]) -> AuthUser:
    """Build a non-secret AuthUser from validated ID-token claims."""
    return AuthUser(
        user_id=claims.get("preferred_username") or claims.get("oid") or claims.get("sub", ""),
        display_name=claims.get("name", "Unknown user"),
        email=claims.get("preferred_username") or claims.get("email"),
        roles=list(claims.get("roles", [])) or ["profiler"],
        auth_method="entra_mfa",
    )


def _pkce_challenge(verifier: str) -> str:
    import base64
    import hashlib

    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
