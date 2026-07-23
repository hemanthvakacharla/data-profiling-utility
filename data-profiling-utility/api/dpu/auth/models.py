"""Authenticated-user model. Never contains tokens or secrets."""

from __future__ import annotations

from pydantic import BaseModel


class AuthUser(BaseModel):
    user_id: str          # e.g. UPN / oid
    display_name: str
    email: str | None = None
    roles: list[str] = ["profiler"]
    auth_method: str = "entra_mfa"  # entra_mfa | entra_service_principal | managed_identity | dev

    def has_role(self, role: str) -> bool:
        return role in self.roles or "admin" in self.roles
