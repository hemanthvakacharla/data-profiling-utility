"""Signed, expiring session cookies. Stores only non-secret user identity —
never access/refresh/id tokens (Section 5.2, 19)."""

from __future__ import annotations

import json

from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from .models import AuthUser

COOKIE_NAME = "dpu_session"
_MAX_AGE_SECONDS = 60 * 60 * 8  # 8h


class SessionManager:
    def __init__(self, secret: str, max_age: int = _MAX_AGE_SECONDS):
        self._serializer = URLSafeTimedSerializer(secret, salt="dpu-session")
        self.max_age = max_age

    def issue(self, user: AuthUser) -> str:
        return self._serializer.dumps(json.loads(user.model_dump_json()))

    def read(self, cookie: str | None) -> AuthUser | None:
        if not cookie:
            return None
        try:
            data = self._serializer.loads(cookie, max_age=self.max_age)
        except SignatureExpired:
            return None  # caller emits SESSION_EXPIRED
        except (BadSignature, ValueError):
            return None
        try:
            return AuthUser(**data)
        except Exception:
            return None
