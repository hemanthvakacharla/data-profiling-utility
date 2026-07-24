"""Application settings (env-driven). No secrets are hard-coded or logged."""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DPU_", env_file=".env", extra="ignore")

    app_name: str = "Data Profiling Utility"
    app_version: str = "0.1.0"
    environment: str = "dev"  # dev | qa | prod

    # session / cookies
    session_secret: str = "dev-only-change-me"
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:4173"]

    # Microsoft Entra ID (Auth Code + PKCE). Empty in dev; required for real MFA.
    entra_tenant_id: str = ""
    entra_client_id: str = ""
    entra_client_secret: str = ""  # optional; PKCE public client if empty
    entra_redirect_uri: str = "http://localhost:5173/auth/callback"
    entra_scopes: list[str] = ["User.Read"]

    # Dev auth bypass — ISOLATED, never enabled in prod (guarded at startup).
    dev_auth_enabled: bool = True

    # SQL Login is disabled by default; only via explicit config (Section 5.3).
    sql_auth_enabled: bool = False

    # Demo mode: use the in-memory synthetic data source (no SQL Server needed).
    # Also auto-selected when the user connects to server "demo".
    demo_mode: bool = False

    # LamLog store. ":memory:" for dev; a file path to persist.
    lamlog_db_path: str = ":memory:"

    # Local metadata cache (offline browsing). File path persists across restarts.
    metadata_db_path: str = ":memory:"

    # Microsoft Fabric notebook execution (optional). Disabled by default: with
    # fabric_enabled False or no workspace id, dpu.fabric.get_executor() returns
    # the DryRunExecutor and nothing leaves the process.
    fabric_enabled: bool = False
    fabric_workspace_id: str = ""
    fabric_lakehouse_id: str = ""
    fabric_notebook_ids: dict[str, str] = {}  # notebook name -> Fabric item id

    # Durable profiling requests/results (history + chat data source).
    results_db_path: str = ":memory:"

    def is_prod(self) -> bool:
        return self.environment.lower() in {"prod", "production"}


@lru_cache
def get_settings() -> Settings:
    return Settings()
