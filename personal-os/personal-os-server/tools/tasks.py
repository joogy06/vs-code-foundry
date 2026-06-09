"""tool-tasks — kit_task_create / kit_task_update / kit_task_list.

Spec contract: docs/kit-functional-spec.md §kit.db schema → tasks table.
"""

from __future__ import annotations

from typing import Any

from ._common import (
    ToolContext,
    error_result,
    now_iso,
    optional_int,
    optional_str,
    require_str,
    success_result,
    update_checkpoint,
)

VALID_STATUSES = ("pending", "in_progress", "blocked", "done", "cancelled")


def kit_task_create(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    """Create a task. Required: title. Optional: workspace_id, priority,
    due_at, source, source_ref, notes."""
    try:
        title = require_str(args, "title", max_len=500)
    except ValueError as e:
        return error_result(str(e))

    workspace_id = optional_str(args, "workspace_id", max_len=64)
    priority = optional_int(args, "priority") or 0
    due_at = optional_str(args, "due_at", max_len=64)
    source = optional_str(args, "source", max_len=64) or "user"
    source_ref = optional_str(args, "source_ref", max_len=256)
    notes = optional_str(args, "notes", max_len=8000)

    if source not in ("user", "foundry", "jira", "confluence"):
        return error_result(f"invalid source {source!r}")

    ts = now_iso()
    task_id = ctx.db.execute(
        """
        INSERT INTO tasks
          (workspace_id, title, status, priority, due_at, source, source_ref, notes, created_at, updated_at)
        VALUES (?, ?, 'pending', ?, ?, ?, ?, ?, ?, ?)
        """,
        (workspace_id, title, priority, due_at, source, source_ref, notes, ts, ts),
    )
    ctx.events.append(
        "task_create",
        session_id=ctx.session_id,
        args={"task_id": task_id, "title": title, "workspace_id": workspace_id},
        result=f"task#{task_id}",
    )
    update_checkpoint(
        ctx,
        last_action="task_create",
        focus_task_id=task_id,
        focus_workspace=workspace_id or "vs-code-personal-os",
        focus_summary=title,
    )
    return success_result(task_id=task_id, title=title, status="pending")


def kit_task_update(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    """Update fields on an existing task. Required: task_id."""
    task_id = optional_int(args, "task_id")
    if task_id is None or task_id <= 0:
        return error_result("missing or invalid task_id")

    existing = ctx.db.query_one("SELECT id FROM tasks WHERE id = ?", (task_id,))
    if not existing:
        return error_result(f"task#{task_id} not found", code="not_found")

    sets: list[str] = []
    params: list[Any] = []

    status = optional_str(args, "status", max_len=32)
    if status is not None:
        if status not in VALID_STATUSES:
            return error_result(f"invalid status {status!r}; expected one of {VALID_STATUSES}")
        sets.append("status = ?")
        params.append(status)

    title = optional_str(args, "title", max_len=500)
    if title is not None:
        sets.append("title = ?")
        params.append(title)

    priority = optional_int(args, "priority")
    if priority is not None:
        sets.append("priority = ?")
        params.append(priority)

    due_at = optional_str(args, "due_at", max_len=64)
    if due_at is not None:
        sets.append("due_at = ?")
        params.append(due_at)

    notes = optional_str(args, "notes", max_len=8000)
    if notes is not None:
        sets.append("notes = ?")
        params.append(notes)

    if not sets:
        return error_result("no fields to update")

    sets.append("updated_at = ?")
    params.append(now_iso())
    params.append(task_id)

    ctx.db.execute(
        f"UPDATE tasks SET {', '.join(sets)} WHERE id = ?",
        params,
    )
    ctx.events.append(
        "task_update",
        session_id=ctx.session_id,
        args={"task_id": task_id, "fields": [s.split(" = ")[0] for s in sets]},
        result=f"task#{task_id}",
    )
    update_checkpoint(
        ctx,
        last_action="task_update",
        focus_task_id=task_id,
        focus_summary=title or "",
    )
    return success_result(task_id=task_id, updated_fields=[s.split(" = ")[0] for s in sets if " = ?" in s])


def kit_task_list(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    """List tasks filtered by status / workspace_id / due_before."""
    where: list[str] = []
    params: list[Any] = []

    status = optional_str(args, "status", max_len=32)
    if status is not None:
        if status not in VALID_STATUSES:
            return error_result(f"invalid status {status!r}")
        where.append("status = ?")
        params.append(status)

    workspace_id = optional_str(args, "workspace_id", max_len=64)
    if workspace_id is not None:
        where.append("workspace_id = ?")
        params.append(workspace_id)

    due_before = optional_str(args, "due_before", max_len=64)
    if due_before is not None:
        where.append("(due_at IS NOT NULL AND due_at <= ?)")
        params.append(due_before)

    limit = optional_int(args, "limit") or 200
    if limit < 1 or limit > 1000:
        limit = 200

    sql = "SELECT id, workspace_id, title, status, priority, due_at, source, notes, created_at, updated_at FROM tasks"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY priority DESC, due_at IS NULL, due_at ASC, id ASC LIMIT ?"
    params.append(limit)

    rows = ctx.db.query(sql, params)
    return success_result(tasks=rows, count=len(rows))


HANDLERS = {
    "kit_task_create": kit_task_create,
    "kit_task_update": kit_task_update,
    "kit_task_list": kit_task_list,
}
