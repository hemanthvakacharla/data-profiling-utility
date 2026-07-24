"""Guided profiling chat routes. Answers come from the local metadata cache and
persisted profiling results only — no source-data queries, no generated SQL."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from ..auth.models import AuthUser
from ..lamlog import EventType, LamLog
from ..web.deps import get_correlation_id, get_lamlog, require_user
from ..web.envelope import ApiError, ErrorCode, ok
from .intents import suggestions_for
from .service import answer

router = APIRouter(prefix="/api/chat", tags=["chat"])

# in-memory sessions (chat context is not sensitive; runs are persisted elsewhere)
_SESSIONS: dict[str, dict] = {}


class ChatContext(BaseModel):
    database: str | None = None
    schema_name: str | None = None
    table: str | None = None
    connection_id: str = "default"


class ChatMessage(BaseModel):
    session_id: str
    message: str


def _session(session_id: str) -> dict:
    s = _SESSIONS.get(session_id)
    if s is None:
        raise ApiError(ErrorCode.VALIDATION_ERROR, "Chat session not found", http_status=404)
    return s


@router.post("/session")
def create_session(request: Request, user: AuthUser = Depends(require_user),
                   correlation_id: str = Depends(get_correlation_id)):
    sid = "chat-" + uuid.uuid4().hex
    _SESSIONS[sid] = {"session_id": sid, "user_id": user.user_id,
                      "context": {"connection_id": "default"}, "messages": []}
    return ok({
        "session_id": sid,
        "welcome": "What profiling information would you like to know?",
        "suggestions": suggestions_for("root"),
        "context": _SESSIONS[sid]["context"],
    }, correlation_id)


@router.get("/context")
def get_context(session_id: str, user: AuthUser = Depends(require_user),
                correlation_id: str = Depends(get_correlation_id)):
    return ok(_session(session_id)["context"], correlation_id)


@router.post("/context")
def set_context(session_id: str, ctx: ChatContext, request: Request,
                user: AuthUser = Depends(require_user),
                correlation_id: str = Depends(get_correlation_id)):
    """Set database/schema/table from the guided dropdowns."""
    s = _session(session_id)
    incoming = {k: v for k, v in
                {"database": ctx.database, "schema": ctx.schema_name,
                 "table": ctx.table, "connection_id": ctx.connection_id}.items()
                if v is not None}
    s["context"].update(incoming)
    level = ("table" if s["context"].get("table") else
             "schema" if s["context"].get("schema") else
             "database" if s["context"].get("database") else "root")
    return ok({"context": s["context"], "suggestions": suggestions_for(level)}, correlation_id)


@router.get("/suggestions")
def get_suggestions(session_id: str, user: AuthUser = Depends(require_user),
                    correlation_id: str = Depends(get_correlation_id)):
    ctx = _session(session_id)["context"]
    level = ("table" if ctx.get("table") else "schema" if ctx.get("schema")
             else "database" if ctx.get("database") else "root")
    return ok({"suggestions": suggestions_for(level), "context": ctx}, correlation_id)


@router.post("/message")
def post_message(msg: ChatMessage, request: Request,
                 user: AuthUser = Depends(require_user),
                 lamlog: LamLog = Depends(get_lamlog),
                 correlation_id: str = Depends(get_correlation_id)):
    s = _session(msg.session_id)
    ctx = s["context"]
    result = answer(
        msg.message, ctx,
        request.app.state.metadata_store, request.app.state.results_store,
        ctx.get("connection_id", "default"),
    )
    if result.get("context"):
        ctx.update({k: v for k, v in result["context"].items() if v is not None})
    s["messages"].append({"role": "user", "text": msg.message})
    s["messages"].append({"role": "assistant", "text": result["answer"],
                          "intent": result["intent"]})
    lamlog.info(EventType.HEALTH_CHECK, "chat-message", correlation_id=correlation_id,
                user_id=user.user_id, status=result["intent"],
                database=ctx.get("database"), db_schema=ctx.get("schema"),
                object_name=ctx.get("table"))
    result["context"] = ctx
    return ok(result, correlation_id)


@router.get("/history")
def history(session_id: str, user: AuthUser = Depends(require_user),
            correlation_id: str = Depends(get_correlation_id)):
    return ok({"messages": _session(session_id)["messages"]}, correlation_id)
