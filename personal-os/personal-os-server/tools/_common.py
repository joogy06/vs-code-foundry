"""Shared helpers for MCP tool handlers.

A handler is a callable with the signature:

    handler(ctx: ToolContext, args: dict) -> dict | str

Returning a dict yields a JSON-RPC content block of type "text" with the
canonicalized JSON; returning a str yields a "text" block verbatim.

ToolContext carries the wired-up KitDB / EventLog / SessionState / config
so handlers don't have to plumb them through every call.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable


@dataclass
class ToolContext:
    """Runtime context passed to every tool handler."""

    db: Any                  # personal_os_server.db.KitDB
    events: Any              # personal_os_server.events.EventLog
    state: Any               # personal_os_server.state.SessionState
    session_id: str
    state_dir: Path
    workspace_root: Path
    config: dict[str, Any]


Handler = Callable[[ToolContext, dict[str, Any]], Any]


def now_iso() -> str:
    """ISO 8601 UTC, second precision, Z suffix."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def now_iso_ms() -> str:
    """ISO 8601 UTC, ms precision, Z suffix."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def tool_result(payload: Any, *, is_error: bool = False) -> dict[str, Any]:
    """Wrap a handler return into the MCP tools/call content envelope."""
    if isinstance(payload, str):
        text = payload
    else:
        text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)
    return {
        "content": [{"type": "text", "text": text}],
        "isError": is_error,
    }


def error_result(msg: str, *, code: str = "invalid_args") -> dict[str, Any]:
    """Structured error envelope (success=False)."""
    return tool_result({"success": False, "code": code, "error": msg}, is_error=True)


def success_result(**payload: Any) -> dict[str, Any]:
    """Structured success envelope (success=True)."""
    return tool_result({"success": True, **payload})


def require_str(args: dict[str, Any], key: str, *, max_len: int = 4096) -> str:
    """Validate and return a required string field."""
    val = args.get(key)
    if not isinstance(val, str) or not val:
        raise ValueError(f"missing or empty required arg {key!r}")
    if len(val) > max_len:
        raise ValueError(f"{key!r} exceeds max length {max_len}")
    return val


def optional_str(args: dict[str, Any], key: str, *, max_len: int = 4096) -> str | None:
    val = args.get(key)
    if val is None or val == "":
        return None
    if not isinstance(val, str):
        raise ValueError(f"{key!r} must be a string")
    if len(val) > max_len:
        raise ValueError(f"{key!r} exceeds max length {max_len}")
    return val


def optional_int(args: dict[str, Any], key: str) -> int | None:
    val = args.get(key)
    if val is None:
        return None
    if isinstance(val, bool):
        raise ValueError(f"{key!r} must be int")
    if not isinstance(val, int):
        try:
            return int(val)
        except (TypeError, ValueError):
            raise ValueError(f"{key!r} must be int")
    return int(val)


def update_checkpoint(
    ctx: ToolContext,
    *,
    last_action: str,
    focus_task_id: int | None = None,
    focus_workspace: str | None = None,
    focus_summary: str | None = None,
) -> None:
    """Refresh the last-session.json checkpoint after a tool call."""
    record: dict[str, Any] = {
        "session_id": ctx.session_id,
        "started_at": ctx.config.get("session_started_at", now_iso()),
        "last_action_at": now_iso(),
        "last_action": last_action,
        "current_focus": {
            "task_id": focus_task_id,
            "workspace": focus_workspace or "vs-code-personal-os",
            "summary": focus_summary or "",
        },
        "recent_events": [
            {"ts": e.get("ts", ""), "action": e.get("action", ""), "summary": e.get("result", "")}
            for e in ctx.events.tail(5)
        ],
        "scratchpad_path": str(ctx.state.scratchpad_path(ctx.session_id)),
    }
    ctx.state.write_checkpoint(record)
