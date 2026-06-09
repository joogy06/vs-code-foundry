"""tool-status — kit_status / kit_refresh / kit_health.

Composes a render_context for `morning-brief.render()` from the live DB,
event log, session state, and (when present) foundry status files. The
morning-brief module is a pure renderer; this module is where the I/O
lives.

Spec contract: docs/kit-functional-spec.md §Surface 1 — morning-brief.md.
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Import the sibling 'brief' module. Because personal-os-server/ has a dash
# in its name it cannot be a Python package — we rely on the server's
# main entry adding personal-os-server/ to sys.path, so 'brief' is
# importable as a top-level module.
import brief  # type: ignore[import-not-found,import-untyped]
from ._common import (
    ToolContext,
    error_result,
    now_iso,
    success_result,
    update_checkpoint,
)


def _ago(iso_ts: str) -> str:
    """Human-readable 'N minutes ago' for a UTC ISO timestamp."""
    if not iso_ts:
        return "—"
    try:
        dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
    except ValueError:
        return iso_ts
    delta = datetime.now(timezone.utc) - dt
    secs = int(delta.total_seconds())
    if secs < 60:
        return f"{secs}s ago"
    if secs < 3600:
        return f"{secs // 60}m ago"
    if secs < 86400:
        return f"{secs // 3600}h ago"
    return f"{secs // 86400}d ago"


def _build_context(ctx: ToolContext) -> dict[str, Any]:
    """Compose the render_context dict for `brief.render()`."""
    today_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    end_of_day = today_iso + "T23:59:59Z"

    # Tasks due today (pending/in_progress with due_at <= end of today)
    today_rows = ctx.db.query(
        """
        SELECT workspace_id, title, due_at, status
        FROM tasks
        WHERE status IN ('pending','in_progress','blocked')
          AND due_at IS NOT NULL
          AND due_at <= ?
        ORDER BY priority DESC, due_at ASC LIMIT 20
        """,
        (end_of_day,),
    )
    today = [
        {"workspace": r["workspace_id"] or "—", "title": r["title"], "due_at": r["due_at"]}
        for r in today_rows
    ]

    # Overdue
    overdue_rows = ctx.db.query(
        """
        SELECT workspace_id, title, due_at
        FROM tasks
        WHERE status IN ('pending','in_progress','blocked')
          AND due_at IS NOT NULL
          AND due_at < ?
        ORDER BY due_at ASC LIMIT 20
        """,
        (today_iso + "T00:00:00Z",),
    )
    overdue = [
        {"workspace": r["workspace_id"] or "—", "title": r["title"], "due_at": r["due_at"]}
        for r in overdue_rows
    ]

    workspaces = _foundry_workspaces(ctx)
    needs_you = _inbox_pending(ctx)
    pending_out = _outbox_pending(ctx)
    resume = ctx.state.resume_summary()

    return {
        "focus": [],
        "today": today,
        "overdue": overdue,
        "workspaces": workspaces,
        "needs_you": needs_you,
        "pending_out": pending_out,
        "kit_noticed": [],
        "resume": resume,
    }


def _foundry_workspaces(ctx: ToolContext) -> list[dict[str, Any]]:
    """List registered workspaces with last-touch and agent-in-flight when
    a foundry status file is present."""
    wsfile = ctx.state_dir / "workspaces.json"
    if not wsfile.exists():
        return []
    try:
        registry = json.loads(wsfile.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    foundry_home = Path(os.environ.get("FOUNDRY_HOME") or os.path.expanduser("~/.vs-code-foundry"))
    foundry_status_dir = foundry_home / "status"
    out: list[dict[str, Any]] = []
    for ws_id, meta in (registry.get("workspaces") or {}).items():
        agent = None
        touch = meta.get("registered_at", "")
        status_file = foundry_status_dir / f"{ws_id}.json"
        if status_file.exists():
            try:
                st = json.loads(status_file.read_text(encoding="utf-8"))
                agent = st.get("agent_in_progress")
                touch = st.get("updated_at", touch)
            except (OSError, json.JSONDecodeError):
                pass
        out.append({
            "id": ws_id,
            "last_touch_ago": _ago(touch),
            "agent_in_progress": agent,
        })
    return out


def _inbox_pending(ctx: ToolContext) -> list[dict[str, Any]]:
    """Scan inbox/<src>/*.json for unresolved escalations."""
    inbox_root = ctx.state_dir / "inbox"
    if not inbox_root.exists():
        return []
    out: list[dict[str, Any]] = []
    for src_dir in sorted(inbox_root.iterdir()):
        if not src_dir.is_dir() or src_dir.name == "resolved":
            continue
        for f in sorted(src_dir.glob("*.json")):
            try:
                env = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            out.append({
                "source_workspace": env.get("from_workspace", src_dir.name),
                "persona": env.get("from_persona", "—"),
                "summary": env.get("subject", ""),
                "queued_ago": _ago(env.get("created_at", "")),
                "escalation_id": f.stem,
            })
    return out


def _outbox_pending(ctx: ToolContext) -> list[dict[str, Any]]:
    """Scan outbox/<target>/*.json for unconsumed queued prompts."""
    outbox_root = ctx.state_dir / "outbox"
    if not outbox_root.exists():
        return []
    out: list[dict[str, Any]] = []
    now = datetime.now(timezone.utc)
    for tgt_dir in sorted(outbox_root.iterdir()):
        if not tgt_dir.is_dir() or tgt_dir.name == "consumed":
            continue
        for f in sorted(tgt_dir.glob("*.json")):
            try:
                env = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            # honor expires_after_h
            created = env.get("created_at", "")
            expires_h = env.get("expires_after_h")
            if created and isinstance(expires_h, (int, float)) and expires_h > 0:
                try:
                    cdt = datetime.fromisoformat(created.replace("Z", "+00:00"))
                    if (now - cdt).total_seconds() > expires_h * 3600:
                        continue
                except ValueError:
                    pass
            out.append({
                "target_workspace": env.get("to_workspace", tgt_dir.name),
                "target_persona": env.get("to_persona"),
                "subject": env.get("subject", ""),
                "queued_ago": _ago(created),
                "prompt_id": f.stem,
            })
    return out


# ----------------------------------------------------------------- handlers


def kit_status(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    """Render the morning brief markdown inline (no disk write)."""
    context = _build_context(ctx)
    md = brief.render(context)
    update_checkpoint(ctx, last_action="status_view")
    return success_result(markdown=md, sections=list(context.keys()))


def kit_refresh(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    """Recompute and atomically rewrite workspace_root/morning-brief.md."""
    context = _build_context(ctx)
    brief_path, md = brief.write_brief(ctx.workspace_root, context)
    ctx.events.append(
        "refresh_brief",
        session_id=ctx.session_id,
        args={"brief_path": str(brief_path)},
        result="rewritten",
    )
    update_checkpoint(ctx, last_action="refresh_brief")
    return success_result(
        brief_path=str(brief_path),
        bytes_written=len(md.encode("utf-8")),
        sections=list(context.keys()),
    )


def kit_health(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    """Pre-flight check: state dirs, db sanity, foundry detected, wiki bound."""
    foundry_home = Path(os.environ.get("FOUNDRY_HOME") or os.path.expanduser("~/.vs-code-foundry"))
    foundry_tasks_db = foundry_home / "tasks.db"
    wiki_dir = Path("~/wiki-local/personal").expanduser()
    wiki_registry = Path("~/.wiki-registry.yaml").expanduser()

    db_ok = True
    db_pragmas: dict[str, Any] = {}
    try:
        db_pragmas["journal_mode"] = ctx.db.pragma("journal_mode")
        db_pragmas["user_version"] = ctx.db.pragma("user_version")
        db_pragmas["busy_timeout"] = ctx.db.pragma("busy_timeout")
    except sqlite3.Error as e:
        db_ok = False
        db_pragmas["error"] = str(e)

    payload = {
        "state_dir": str(ctx.state_dir),
        "state_dir_present": ctx.state_dir.exists(),
        "kit_db_path": str(ctx.db.db_path),
        "kit_db_ok": db_ok,
        "kit_db_pragmas": db_pragmas,
        "workspace_root": str(ctx.workspace_root),
        "foundry_present": foundry_home.exists(),
        "foundry_tasks_db_present": foundry_tasks_db.exists(),
        "wiki_dir_present": wiki_dir.exists(),
        "wiki_registry_present": wiki_registry.exists(),
        "python_executable": sys.executable,
        "checked_at": now_iso(),
    }
    return success_result(**payload)


HANDLERS = {
    "kit_status": kit_status,
    "kit_refresh": kit_refresh,
    "kit_health": kit_health,
}
