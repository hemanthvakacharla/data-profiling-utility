"""Regression: the user must sign in ONCE per session.

Previously a new credential was built on every acquire_token() call, so
azure-identity could never reuse its cache and every click triggered MFA."""

from __future__ import annotations

import pytest

from phi_pii_profiler import authentication as auth_mod
from phi_pii_profiler.config import AuthConfig


class CountingCredential:
    """Counts how many interactive sign-ins would occur."""

    instances = 0
    token_calls = 0

    def __init__(self, **kwargs):
        CountingCredential.instances += 1

    def get_token(self, scope):
        CountingCredential.token_calls += 1
        return type("T", (), {"token": "tok", "expires_on": 9_999_999_999})()


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    auth_mod.clear_token_cache()
    CountingCredential.instances = 0
    CountingCredential.token_calls = 0
    import azure.identity as azid

    monkeypatch.setattr(azid, "InteractiveBrowserCredential", CountingCredential, raising=False)
    yield
    auth_mod.clear_token_cache()


def test_single_interactive_signin_for_many_calls() -> None:
    cfg = AuthConfig(mode="interactive_browser")
    tokens = [auth_mod.acquire_token(cfg) for _ in range(10)]
    assert CountingCredential.instances == 1, "must not re-prompt MFA per call"
    assert CountingCredential.token_calls == 1, "valid token must be served from cache"
    assert all(t.as_odbc_struct() == tokens[0].as_odbc_struct() for t in tokens)


def test_expired_token_renews_silently_without_new_credential() -> None:
    cfg = AuthConfig(mode="interactive_browser")
    auth_mod.acquire_token(cfg)
    # force expiry: rewrite the cached expiry to the past
    key = (cfg.mode, cfg.tenant_id, cfg.client_id)
    token, _ = auth_mod._token_cache[key]
    auth_mod._token_cache[key] = (token, 0.0)

    auth_mod.acquire_token(cfg)
    assert CountingCredential.instances == 1, "silent renewal must reuse the credential"
    assert CountingCredential.token_calls == 2


def test_force_refresh_bypasses_cache() -> None:
    cfg = AuthConfig(mode="interactive_browser")
    auth_mod.acquire_token(cfg)
    auth_mod.acquire_token(cfg, force_refresh=True)
    assert CountingCredential.token_calls == 2
    assert CountingCredential.instances == 1


def test_clear_cache_forces_new_signin() -> None:
    cfg = AuthConfig(mode="interactive_browser")
    auth_mod.acquire_token(cfg)
    auth_mod.clear_token_cache()
    auth_mod.acquire_token(cfg)
    assert CountingCredential.instances == 2


def test_token_never_stringifies() -> None:
    cfg = AuthConfig(mode="interactive_browser")
    tok = auth_mod.acquire_token(cfg)
    assert "tok" not in repr(tok) and "tok" not in str(tok)
