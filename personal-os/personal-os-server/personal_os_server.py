#!/usr/bin/env python3
"""personal-os-server — KIT v0.1 stdio MCP server.

Speaks JSON-RPC 2.0 over stdin/stdout. Targets the MCP 2025-11-25 protocol
version. Stdlib only (per AGENTS.md R8).

Lifecycle:

1. On startup, set up the state dir tree, open kit.db (WAL), open
   events.jsonl (append), read last-session.json.
2. On `initialize` request, advertise 14 KIT tools + a tasks capability
   (forge's M3 fix is the precedent — declare both `tools.tasks: true` and
   top-level `tasks: {}`).
3. Enumerate personas with the 200ms time cap (best-effort, never fatal).
4. Write the morning brief atomically to `workspace_root/morning-brief.md`.
5. Dispatch `tools/call` to the matching handler.
6. Shut down cleanly on stdin EOF.

The server is intentionally synchronous — MCP stdio is one frame at a time,
and KIT's per-call latency budget (<500ms typical) is comfortable even
without async dispatch.

Spec: docs/kit-functional-spec.md §Runtime model and §MCP tool surface.
"""

from __future__ import annotations

import json
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# personal-os-server/ has a dash in its name and cannot be a Python package.
# We work around this by putting the dir on sys.path so its modules are
# importable as top-level names (db, events, state, brief, tools). The
# 'tools/' subdir IS a proper package (no dash) so relative imports inside
# tools/ work as usual.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import db as _db_mod                   # type: ignore[import-not-found]
import events as _events_mod           # type: ignore[import-not-found]
import state as _state_mod             # type: ignore[import-not-found]
from tools._common import ToolContext  # type: ignore[import-not-found]
from tools import tasks as _tasks      # type: ignore[import-not-found]
from tools import status as _status    # type: ignore[import-not-found]
from tools import bootstrap as _boot   # type: ignore[import-not-found]
from tools import outbox as _outbox    # type: ignore[import-not-found]
from tools import inbox as _inbox      # type: ignore[import-not-found]
from tools import prefs as _prefs      # type: ignore[import-not-found]
from tools import registry as _reg     # type: ignore[import-not-found]


PROTOCOL_VERSION = "2025-11-25"
SERVER_NAME = "personal-os"
SERVER_VERSION = "0.1.0"

JSONRPC_PARSE_ERROR = -32700
JSONRPC_INVALID_REQUEST = -32600
JSONRPC_METHOD_NOT_FOUND = -32601
JSONRPC_INVALID_PARAMS = -32602
JSONRPC_INTERNAL_ERROR = -32603

log = logging.getLogger("personal-os-server")


# ---------------------------------------------------------- tool registration


def _build_tool_handlers() -> dict[str, Any]:
    """Collect every tool handler dict into a single name -> callable map."""
    handlers: dict[str, Any] = {}
    for mod in (_tasks, _status, _boot, _outbox, _inbox, _prefs, _reg):
        for name, fn in mod.HANDLERS.items():
            if name in handlers:
                raise RuntimeError(f"duplicate tool name {name!r}")
            handlers[name] = fn
    return handlers


def _tool_schemas() -> list[dict[str, Any]]:
    """Static JSON-Schema-shaped descriptors for the 14 KIT tools."""

    def t(name: str, description: str, properties: dict[str, Any],
          required: list[str] | None = None, read_only: bool = False) -> dict[str, Any]:
        schema: dict[str, Any] = {
            "name": name,
            "description": description,
            "inputSchema": {
                "type": "object",
                "properties": properties,
                "additionalProperties": False,
            },
        }
        if required:
            schema["inputSchema"]["required"] = required
        if read_only:
            schema["annotations"] = {"readOnlyHint": True}
        return schema

    str_field = {"type": "string"}
    int_field = {"type": "integer"}
    return [
        t("kit_health",
          "Pre-flight check: state dirs, kit.db PRAGMAs, foundry presence, wiki presence.",
          {}, read_only=True),
        t("kit_status",
          "Render the current morning brief markdown inline (no disk write).",
          {}, read_only=True),
        t("kit_refresh",
          "Recompute and atomically rewrite morning-brief.md in the workspace root.",
          {}),
        t("kit_task_create",
          "Create a KIT task. Required: title.",
          {
              "title": str_field,
              "workspace_id": str_field,
              "priority": int_field,
              "due_at": str_field,
              "source": str_field,
              "source_ref": str_field,
              "notes": str_field,
          },
          required=["title"]),
        t("kit_task_update",
          "Update a KIT task's fields by id.",
          {
              "task_id": int_field,
              "status": str_field,
              "title": str_field,
              "priority": int_field,
              "due_at": str_field,
              "notes": str_field,
          },
          required=["task_id"]),
        t("kit_task_list",
          "List KIT tasks; filter by status / workspace_id / due_before.",
          {
              "status": str_field,
              "workspace_id": str_field,
              "due_before": str_field,
              "limit": int_field,
          },
          read_only=True),
        t("kit_scaffold_project",
          "Drop a workspace bundle (PROJECT/HANDOVER/tasks/AGENTS/README) into target_dir.",
          {
              "target_dir": str_field,
              "project_name": str_field,
              "brief": str_field,
              "force": {"type": "boolean"},
              "open_vscode": {"type": "boolean"},
          },
          required=["target_dir", "project_name", "brief"]),
        t("kit_queue_prompt",
          "Write a JSON prompt envelope to outbox/<target_workspace>/.",
          {
              "target_workspace": str_field,
              "target_persona": str_field,
              "subject": str_field,
              "body_md": str_field,
              "priority": str_field,
              "expires_after_h": int_field,
          },
          required=["target_workspace", "subject", "body_md"]),
        t("kit_outbox_show",
          "List pending outbox envelopes across target workspaces (or one).",
          {"target_workspace": str_field},
          read_only=True),
        t("kit_inbox_list",
          "List unresolved escalation envelopes.",
          {"source_workspace": str_field},
          read_only=True),
        t("kit_inbox_resolve",
          "Resolve an escalation (yes|no|note); archives source + writes reply envelope.",
          {
              "escalation_id": str_field,
              "decision": str_field,
              "note": str_field,
          },
          required=["escalation_id", "decision"]),
        t("kit_note_preference",
          "Explicit preference capture; writes to ~/wiki-local/personal/.",
          {
              "category": str_field,
              "value": str_field,
              "why": str_field,
          },
          required=["category", "value"]),
        t("kit_resume",
          "Return 'where you left off' summary from last-session.json + event tail.",
          {}, read_only=True),
        t("kit_register_workspace",
          "Register a foundry workspace path under a short id.",
          {
              "path": str_field,
              "id": str_field,
              "tags": {"type": "array", "items": str_field},
          },
          required=["path", "id"]),
    ]


# --------------------------------------------------------------- server core


class PersonalOsServer:
    """Stdio JSON-RPC dispatcher with KIT-specific lifecycle."""

    def __init__(
        self,
        state_dir: Path,
        workspace_root: Path,
        *,
        stdin: Any = None,
        stdout: Any = None,
    ) -> None:
        self.state_dir = state_dir
        self.workspace_root = workspace_root
        self.stdin = stdin or sys.stdin
        self.stdout = stdout or sys.stdout

        self.state_dir.mkdir(parents=True, exist_ok=True)
        (self.state_dir / "state").mkdir(exist_ok=True)
        (self.state_dir / "outbox").mkdir(exist_ok=True)
        (self.state_dir / "inbox").mkdir(exist_ok=True)

        self.db = _db_mod.KitDB(self.state_dir / "kit.db")
        self.events = _events_mod.EventLog(self.state_dir / "events.jsonl")
        self.state = _state_mod.SessionState(self.state_dir / "state")
        self.session_id = self._mint_session_id()
        self.session_started_at = _now_iso()
        self.handlers = _build_tool_handlers()
        self.tool_schemas = _tool_schemas()
        self._initialized = False
        self._brief_written = False

        # Record session in DB.
        self.db.execute(
            "INSERT OR REPLACE INTO sessions (id, started_at) VALUES (?, ?)",
            (self.session_id, self.session_started_at),
        )
        self.events.append(
            "session_start",
            session_id=self.session_id,
            args={"state_dir": str(self.state_dir), "workspace_root": str(self.workspace_root)},
            result="started",
        )

    # ------------------------------------------------------------- helpers

    @staticmethod
    def _mint_session_id() -> str:
        return "sess-" + datetime.now(timezone.utc).strftime("%Y-%m-%d-%H%M")

    def _tool_context(self) -> ToolContext:
        return ToolContext(
            db=self.db,
            events=self.events,
            state=self.state,
            session_id=self.session_id,
            state_dir=self.state_dir,
            workspace_root=self.workspace_root,
            config={"session_started_at": self.session_started_at},
        )

    # ------------------------------------------------------------- dispatch

    def handle_initialize(self, params: dict[str, Any] | None) -> dict[str, Any]:
        self._initialized = True

        # Best-effort persona enumeration (never fatal).
        try:
            _reg.enumerate_personas(self._tool_context())
        except Exception as e:  # pragma: no cover — defensive
            log.warning("persona enumeration failed: %s", e)

        # Best-effort morning-brief on initialize.
        try:
            _status.kit_refresh(self._tool_context(), {})
            self._brief_written = True
        except Exception as e:
            log.warning("initial morning-brief write failed: %s", e)

        return {
            "protocolVersion": PROTOCOL_VERSION,
            "serverInfo": {
                "name": SERVER_NAME,
                "version": SERVER_VERSION,
            },
            "capabilities": {
                "tools": {
                    "listChanged": False,
                    "tasks": True,  # MCP Tasks primitive advertised
                },
                "tasks": {},
            },
            "instructions": (
                "KIT — Universal-altitude personal command desk. "
                "On first @kit invocation of session, emit the morning brief inline "
                "before answering. Reads workspace_root/morning-brief.md."
            ),
        }

    def handle_tools_list(self, params: dict[str, Any] | None) -> dict[str, Any]:
        return {"tools": self.tool_schemas}

    def handle_tools_call(self, params: dict[str, Any] | None) -> dict[str, Any]:
        params = params or {}
        name = params.get("name")
        args = params.get("arguments") or {}
        if not isinstance(name, str):
            raise _JsonRpcError(JSONRPC_INVALID_PARAMS, "tools/call requires string name")
        if not isinstance(args, dict):
            raise _JsonRpcError(JSONRPC_INVALID_PARAMS, "tools/call arguments must be an object")
        handler = self.handlers.get(name)
        if handler is None:
            raise _JsonRpcError(JSONRPC_METHOD_NOT_FOUND, f"unknown tool {name!r}")
        ctx = self._tool_context()
        try:
            return handler(ctx, args)
        except Exception as e:
            log.exception("tool handler %s raised", name)
            return {
                "content": [{
                    "type": "text",
                    "text": json.dumps({
                        "success": False,
                        "code": "handler_error",
                        "error": str(e),
                    }, indent=2),
                }],
                "isError": True,
            }

    def handle_ping(self, params: dict[str, Any] | None) -> dict[str, Any]:
        return {}

    def handle_shutdown(self, params: dict[str, Any] | None) -> dict[str, Any]:
        self.events.append(
            "session_end",
            session_id=self.session_id,
            args={},
            result="clean",
        )
        self.db.execute(
            "UPDATE sessions SET ended_at = ?, ended_reason = 'clean' WHERE id = ?",
            (_now_iso(), self.session_id),
        )
        return {}

    # ----------------------------------------------------------- IO loop

    def run(self) -> int:
        """Read JSON-RPC frames from stdin, write replies to stdout."""
        for line in self.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError as e:
                self._send_error(None, JSONRPC_PARSE_ERROR, f"parse error: {e}")
                continue

            if not isinstance(msg, dict):
                self._send_error(None, JSONRPC_INVALID_REQUEST, "request must be an object")
                continue

            req_id = msg.get("id")
            method = msg.get("method")
            params = msg.get("params")

            # Notifications (no id) — process and don't reply.
            is_notification = req_id is None and "id" not in msg

            if not isinstance(method, str):
                if not is_notification:
                    self._send_error(req_id, JSONRPC_INVALID_REQUEST, "method must be a string")
                continue

            try:
                result = self._dispatch(method, params)
            except _JsonRpcError as e:
                if not is_notification:
                    self._send_error(req_id, e.code, e.message)
                continue
            except Exception as e:
                log.exception("internal error handling %s", method)
                if not is_notification:
                    self._send_error(req_id, JSONRPC_INTERNAL_ERROR, str(e))
                continue

            if not is_notification:
                self._send_result(req_id, result)

            if method == "shutdown":
                break

        # Final session_end if not already written by shutdown.
        try:
            self.db.execute(
                "UPDATE sessions SET ended_at = COALESCE(ended_at, ?), "
                "ended_reason = COALESCE(ended_reason, 'unknown') WHERE id = ?",
                (_now_iso(), self.session_id),
            )
        except Exception:  # pragma: no cover
            pass
        return 0

    def _dispatch(self, method: str, params: dict[str, Any] | None) -> Any:
        if method == "initialize":
            return self.handle_initialize(params)
        if method == "tools/list":
            return self.handle_tools_list(params)
        if method == "tools/call":
            return self.handle_tools_call(params)
        if method == "ping":
            return self.handle_ping(params)
        if method == "shutdown":
            return self.handle_shutdown(params)
        if method == "notifications/initialized":
            return None
        raise _JsonRpcError(JSONRPC_METHOD_NOT_FOUND, f"unknown method {method!r}")

    def _send_result(self, req_id: Any, result: Any) -> None:
        msg = {"jsonrpc": "2.0", "id": req_id, "result": result}
        self.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
        self.stdout.flush()

    def _send_error(self, req_id: Any, code: int, message: str) -> None:
        msg = {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": code, "message": message},
        }
        self.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
        self.stdout.flush()


class _JsonRpcError(Exception):
    def __init__(self, code: int, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ------------------------------------------------------------------ entrypoint


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=os.environ.get("PERSONAL_OS_LOG_LEVEL", "WARNING"),
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
        stream=sys.stderr,
    )

    # Default to ~/.vs-code-foundry/personal-os/ post-2026-05-18 merge.
    # PERSONAL_OS_HOME env var still respected as override.
    # FOUNDRY_HOME env var controls the parent (parent + "/personal-os/").
    state_dir_env = os.environ.get("PERSONAL_OS_HOME")
    if not state_dir_env:
        foundry_home = os.environ.get("FOUNDRY_HOME") or os.path.expanduser("~/.vs-code-foundry")
        state_dir_env = os.path.join(foundry_home, "personal-os")
    state_dir = Path(state_dir_env)
    workspace_root = Path(
        os.environ.get("PERSONAL_OS_WORKSPACE_ROOT")
        or os.getcwd()
    )

    server = PersonalOsServer(state_dir, workspace_root)
    return server.run()


if __name__ == "__main__":
    raise SystemExit(main())
