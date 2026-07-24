"""Run the DPU profiling notebooks on Microsoft Fabric.

Only ONE Fabric endpoint family is used — the documented notebook job-instances
resource:

    POST .../workspaces/{ws}/items/{notebook}/jobs/instances?jobType=RunNotebook
    GET  .../workspaces/{ws}/items/{notebook}/jobs/instances/{jobInstanceId}
    POST .../workspaces/{ws}/items/{notebook}/jobs/instances/{jobInstanceId}/cancel

Nothing beyond that is invented; where the exact response shape is uncertain the
code tolerates both variants and says so in a comment.

Auth: a `token_provider` callable returns a bearer token on demand. A raw token
is NEVER accepted as a notebook parameter and is never logged — see
`_scrub_parameters`.

UNVERIFIED: this module has never run against a real Fabric workspace. The
`DryRunExecutor` (no network) is the default whenever Fabric is not configured,
so the app and the test-suite work without a workspace.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

FABRIC_API_ROOT = "https://api.fabric.microsoft.com/v1"

#: Fabric job states -> our vocabulary. Anything unknown maps to "running" so a
#: new/unrecognised state is never mistaken for a terminal one.
_STATE_MAP = {
    "notstarted": "created",
    "created": "created",
    "queued": "created",
    "inprogress": "running",
    "running": "running",
    "completed": "completed",
    "succeeded": "completed",
    "deduped": "completed",  # Fabric de-duplicated an identical job; treat as done
    "failed": "failed",
    "cancelled": "cancelled",
    "canceled": "cancelled",
}
TERMINAL = {"completed", "failed", "cancelled"}

#: Parameter names that must never leave this process, whatever a caller passes.
_FORBIDDEN_PARAMS = ("password", "pwd", "token", "secret", "credential", "connection_string")


class FabricError(RuntimeError):
    """Base error for Fabric submission/polling problems."""


class FabricDependencyError(FabricError):
    """`requests` is not installed."""


class FabricNotConfiguredError(FabricError):
    """Workspace id, notebook id or token provider is missing."""


def map_state(fabric_state: str | None) -> str:
    """Fabric job status -> created|running|completed|failed|cancelled."""
    return _STATE_MAP.get(str(fabric_state or "").strip().lower(), "running")


def _scrub_parameters(parameters: dict[str, Any]) -> dict[str, Any]:
    """Drop anything secret-shaped. Notebooks authenticate with the Fabric
    runtime identity, so a secret parameter is always a mistake, never a need."""
    return {
        k: v for k, v in (parameters or {}).items()
        if not any(bad in k.lower() for bad in _FORBIDDEN_PARAMS)
    }


def _as_job_parameters(parameters: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Fabric wants {"name": {"value": v, "type": "string"}}. Lists/dicts are
    JSON-encoded to strings — the notebooks accept both forms."""
    import json

    typed: dict[str, dict[str, Any]] = {}
    for key, value in _scrub_parameters(parameters).items():
        if value is None:
            continue
        if isinstance(value, bool):
            typed[key] = {"value": value, "type": "bool"}
        elif isinstance(value, int):
            typed[key] = {"value": value, "type": "int"}
        elif isinstance(value, float):
            typed[key] = {"value": value, "type": "float"}
        elif isinstance(value, (list, dict)):
            typed[key] = {"value": json.dumps(value), "type": "string"}
        else:
            typed[key] = {"value": str(value), "type": "string"}
    return typed


class FabricNotebookExecutor:
    """Submit / poll / cancel a notebook job over the Fabric REST API."""

    def __init__(
        self,
        workspace_id: str,
        notebook_ids: dict[str, str],
        token_provider: Callable[[], str],
        lakehouse_id: str | None = None,
        timeout_seconds: int = 30,
        api_root: str = FABRIC_API_ROOT,
    ) -> None:
        if not workspace_id:
            raise FabricNotConfiguredError("fabric_workspace_id is not set")
        if not callable(token_provider):
            raise FabricNotConfiguredError("token_provider must be callable")
        self.workspace_id = workspace_id
        self.notebook_ids = dict(notebook_ids or {})
        self.token_provider = token_provider
        self.lakehouse_id = lakehouse_id
        self.timeout_seconds = timeout_seconds
        self.api_root = api_root.rstrip("/")
        # job_id -> notebook item id, so get_status/cancel need only the job id.
        self._jobs: dict[str, str] = {}

    # -- plumbing --------------------------------------------------------
    @staticmethod
    def _requests():
        """Imported lazily: the app must start without the HTTP dependency."""
        try:
            import requests
        except ImportError as exc:  # pragma: no cover - environment dependent
            raise FabricDependencyError(
                "the 'requests' package is required for Fabric execution"
            ) from exc
        return requests

    def _headers(self) -> dict[str, str]:
        # The token is used here and nowhere else. It is never logged or stored.
        return {
            "Authorization": f"Bearer {self.token_provider()}",
            "Content-Type": "application/json",
        }

    def _notebook_id(self, notebook: str) -> str:
        item_id = self.notebook_ids.get(notebook)
        if not item_id:
            raise FabricNotConfiguredError(f"no Fabric item id configured for notebook {notebook!r}")
        return item_id

    def _instances_url(self, notebook_id: str) -> str:
        return f"{self.api_root}/workspaces/{self.workspace_id}/items/{notebook_id}/jobs/instances"

    # -- API -------------------------------------------------------------
    def submit(self, notebook: str, parameters: dict[str, Any]) -> str:
        """Start a notebook run; returns the Fabric job instance id."""
        requests = self._requests()
        notebook_id = self._notebook_id(notebook)
        body: dict[str, Any] = {
            "executionData": {"parameters": _as_job_parameters(parameters)}
        }
        if self.lakehouse_id:
            # Default lakehouse for the run. UNVERIFIED shape: Fabric documents
            # `defaultLakehouse` inside executionData for RunNotebook jobs.
            body["executionData"]["defaultLakehouse"] = {"id": self.lakehouse_id}

        resp = requests.post(
            self._instances_url(notebook_id),
            params={"jobType": "RunNotebook"},
            headers=self._headers(),
            json=body,
            timeout=self.timeout_seconds,
        )
        if resp.status_code not in (200, 201, 202):
            raise FabricError(f"Fabric job submit failed with HTTP {resp.status_code}")

        # Documented behaviour: 202 Accepted + a Location header pointing at the
        # new job instance. Some responses also carry a JSON body with "id";
        # both are accepted, header first.
        job_id = ""
        location = resp.headers.get("Location") or resp.headers.get("location") or ""
        if location:
            job_id = location.rstrip("/").rsplit("/", 1)[-1].split("?")[0]
        if not job_id:
            try:
                job_id = str((resp.json() or {}).get("id") or "")
            except ValueError:
                job_id = ""
        if not job_id:
            raise FabricError("Fabric job submit returned no job instance id")
        self._jobs[job_id] = notebook_id
        return job_id

    def get_status(self, job_id: str, notebook: str | None = None) -> dict[str, Any]:
        """Job status in OUR vocabulary: created|running|completed|failed|cancelled."""
        requests = self._requests()
        notebook_id = self._jobs.get(job_id) or (self._notebook_id(notebook) if notebook else None)
        if not notebook_id:
            raise FabricNotConfiguredError(
                f"unknown job {job_id!r}: pass notebook= so the item id can be resolved"
            )
        resp = requests.get(
            f"{self._instances_url(notebook_id)}/{job_id}",
            headers=self._headers(),
            timeout=self.timeout_seconds,
        )
        if resp.status_code != 200:
            raise FabricError(f"Fabric job status failed with HTTP {resp.status_code}")
        data = resp.json() or {}
        status = map_state(data.get("status"))
        # failureReason is a Fabric object; only its safe message is surfaced.
        failure = data.get("failureReason") or {}
        return {
            "job_id": job_id,
            "status": status,
            "fabric_status": data.get("status"),
            "start_time": data.get("startTimeUtc"),
            "end_time": data.get("endTimeUtc"),
            "error_code": failure.get("errorCode") if isinstance(failure, dict) else None,
            "safe_error_message": (
                str(failure.get("message"))[:500] if isinstance(failure, dict) and failure.get("message")
                else None
            ),
        }

    def cancel(self, job_id: str, notebook: str | None = None) -> bool:
        """Best-effort cancel. Returns True when Fabric accepted the request."""
        requests = self._requests()
        notebook_id = self._jobs.get(job_id) or (self._notebook_id(notebook) if notebook else None)
        if not notebook_id:
            raise FabricNotConfiguredError(
                f"unknown job {job_id!r}: pass notebook= so the item id can be resolved"
            )
        resp = requests.post(
            f"{self._instances_url(notebook_id)}/{job_id}/cancel",
            headers=self._headers(),
            timeout=self.timeout_seconds,
        )
        return resp.status_code in (200, 202)


class DryRunExecutor:
    """No-network stand-in used whenever Fabric is not configured.

    Records submissions in memory and reports them completed on the first poll,
    so the API, the UI and the tests behave sensibly without a workspace.
    """

    def __init__(self) -> None:
        self.submissions: list[dict[str, Any]] = []
        self._status: dict[str, str] = {}

    def submit(self, notebook: str, parameters: dict[str, Any]) -> str:
        job_id = "dryrun-" + uuid.uuid4().hex
        # Secrets are scrubbed here too: a dry run must not become a place where
        # a stray credential is retained.
        self.submissions.append({
            "job_id": job_id, "notebook": notebook,
            "parameters": _scrub_parameters(parameters),
        })
        self._status[job_id] = "created"
        return job_id

    def get_status(self, job_id: str, notebook: str | None = None) -> dict[str, Any]:
        current = self._status.get(job_id)
        if current is None:
            return {"job_id": job_id, "status": "failed", "dry_run": True,
                    "error_code": "UnknownJob", "safe_error_message": "unknown job id"}
        if current == "created":
            self._status[job_id] = current = "completed"
        return {"job_id": job_id, "status": current, "dry_run": True,
                "error_code": None, "safe_error_message": None}

    def cancel(self, job_id: str, notebook: str | None = None) -> bool:
        if job_id not in self._status:
            return False
        self._status[job_id] = "cancelled"
        return True


def get_executor(settings: Any, token_provider: Callable[[], str] | None = None):
    """FabricNotebookExecutor when Fabric is configured, DryRunExecutor otherwise.

    Dry run is the DEFAULT: no workspace id (or fabric_enabled False, or no
    token provider) means nothing is sent anywhere.
    """
    workspace_id = getattr(settings, "fabric_workspace_id", "") or ""
    if not getattr(settings, "fabric_enabled", False) or not workspace_id or token_provider is None:
        return DryRunExecutor()
    return FabricNotebookExecutor(
        workspace_id=workspace_id,
        notebook_ids=getattr(settings, "fabric_notebook_ids", {}) or {},
        token_provider=token_provider,
        lakehouse_id=getattr(settings, "fabric_lakehouse_id", "") or None,
    )


if __name__ == "__main__":  # self-check: no network, no Fabric, no pytest
    from types import SimpleNamespace

    ex = DryRunExecutor()
    job = ex.submit("02_single_table_profiling", {"table_name": "t", "password": "hunter2"})
    assert ex.submissions[0]["parameters"] == {"table_name": "t"}, "secret parameter leaked"
    assert ex.get_status(job)["status"] == "completed"
    assert ex.cancel(job) is True
    assert ex.get_status(job)["status"] == "cancelled"
    assert ex.get_status("nope")["status"] == "failed"

    assert map_state("NotStarted") == "created"
    assert map_state("InProgress") == "running"
    assert map_state("Completed") == "completed"
    assert map_state("Failed") == "failed"
    assert map_state("Cancelled") == "cancelled"
    assert map_state("SomethingNew") == "running", "unknown states must not look terminal"

    typed = _as_job_parameters({"max_rows": 10, "full_scan": True, "table_list": [{"a": 1}],
                                "access_token": "x", "rate": 1.5, "skip": None})
    assert typed["max_rows"] == {"value": 10, "type": "int"}
    assert typed["full_scan"] == {"value": True, "type": "bool"}
    assert typed["rate"]["type"] == "float"
    assert typed["table_list"]["type"] == "string"
    assert "access_token" not in typed and "skip" not in typed

    assert isinstance(get_executor(SimpleNamespace(fabric_enabled=False)), DryRunExecutor)
    assert isinstance(
        get_executor(SimpleNamespace(fabric_enabled=True, fabric_workspace_id=""), lambda: "t"),
        DryRunExecutor,
    )
    real = get_executor(
        SimpleNamespace(fabric_enabled=True, fabric_workspace_id="ws",
                        fabric_notebook_ids={"01_metadata_refresh": "nb1"},
                        fabric_lakehouse_id="lh"),
        lambda: "token",
    )
    assert isinstance(real, FabricNotebookExecutor)
    try:
        real._notebook_id("99_missing")
        raise AssertionError("missing notebook id must raise")
    except FabricNotConfiguredError:
        pass
    print("fabric executor self-check OK")
