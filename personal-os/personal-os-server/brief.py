"""morning-brief — pure renderer for morning-brief.md.

Receives a fully composed `render_context` dict from tool-status (which
does the kit-db / session-state / foundry reads) and emits markdown.

Atomic write via tempfile + os.replace. The render is deterministic — the
inline @kit emit and the file on disk are byte-identical.

Spec contract: docs/kit-functional-spec.md §Surface 1 — morning-brief.md.
"""

from __future__ import annotations

import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Empty-state placeholders kept short and section-specific so the brief still
# reads cleanly when KIT has nothing to surface.
_EMPTY_STATE = {
    "focus": "_(none pinned)_",
    "today": "_(no tasks due today)_",
    "overdue": "_(none)_",
    "workspaces": "_(no workspaces registered — use `@kit register workspace <path> <id>`)_",
    "needs_you": "_(nothing waiting)_",
    "kit_noticed": "_(no pending observations)_",
    "pending_out": "_(no queued prompts)_",
}


def render(context: dict[str, Any], *, generated_at: str | None = None) -> str:
    """Render the morning-brief markdown.

    `context` keys (all optional — empty values render the empty-state line):

        focus:        list[str]   — pinned priority bullets
        today:        list[dict]  — {workspace, title, due_at}
        overdue:      list[dict]  — {workspace, title, due_at}
        workspaces:   list[dict]  — {id, last_touch_ago, agent_in_progress|idle}
        needs_you:    list[dict]  — {source_workspace, persona, summary, queued_ago, escalation_id}
        kit_noticed:  list[dict]  — {observation_text, observation_id}
        pending_out:  list[dict]  — {target_workspace, target_persona, subject, queued_ago, prompt_id}
        resume:       dict|None   — output of SessionState.resume_summary()
    """
    if generated_at is None:
        generated_at = _now_iso_human()

    parts: list[str] = []
    parts.append(f"# KIT — morning brief — {generated_at}\n")

    resume = context.get("resume")
    if resume:
        parts.append(_render_resume(resume))

    parts.append("## Focus today (from your pinned priorities)\n")
    parts.append(_render_focus(context.get("focus") or []))

    parts.append("## Today's tasks\n")
    parts.append(_render_task_list(context.get("today") or [], _EMPTY_STATE["today"]))

    parts.append("## Overdue\n")
    parts.append(_render_task_list(context.get("overdue") or [], _EMPTY_STATE["overdue"]))

    parts.append("## Workspaces in flight\n")
    parts.append(_render_workspaces(context.get("workspaces") or []))

    needs = context.get("needs_you") or []
    parts.append(f"## Needs you ({len(needs)})\n")
    parts.append(_render_needs_you(needs))

    parts.append("## Pending out\n")
    parts.append(_render_pending_out(context.get("pending_out") or []))

    parts.append("## KIT noticed\n")
    parts.append(_render_kit_noticed(context.get("kit_noticed") or []))

    return "\n".join(parts).rstrip() + "\n"


def write_brief(
    workspace_root: str | Path,
    context: dict[str, Any],
    *,
    generated_at: str | None = None,
) -> tuple[Path, str]:
    """Render and atomically write `workspace_root/morning-brief.md`.

    Returns (brief_path, brief_markdown). The string equals the file
    contents byte-for-byte.
    """
    md = render(context, generated_at=generated_at)
    ws_root = Path(workspace_root)
    ws_root.mkdir(parents=True, exist_ok=True)
    target = ws_root / "morning-brief.md"

    fd, tmp_name = tempfile.mkstemp(
        prefix=".morning-brief.",
        suffix=".tmp",
        dir=str(ws_root),
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fp:
            fp.write(md)
            fp.flush()
            try:
                os.fsync(fp.fileno())
            except OSError:
                pass
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return target, md


# ----------------------------------------------------------------- section helpers


def _now_iso_human() -> str:
    """Return a human-readable timestamp like '2026-05-12 09:14 UTC'."""
    return datetime.now(timezone.utc).strftime("%a %Y-%m-%d %H:%M UTC")


def _render_resume(resume: dict[str, Any]) -> str:
    last_at = resume.get("last_action_at", "")
    last_action = resume.get("last_action", "")
    focus_summary = resume.get("focus_summary", "")
    scratchpad = resume.get("scratchpad_path", "")
    lines = [
        f"## Resuming from {last_at}\n",
        f"You were: {focus_summary or '_(no focus recorded)_'}",
        f"Last action: `{last_action}`",
    ]
    if scratchpad:
        lines.append(f"Scratchpad: `{scratchpad}`")
    return "\n".join(lines) + "\n"


def _render_focus(focus: list[str]) -> str:
    if not focus:
        return f"{_EMPTY_STATE['focus']}\n"
    return "\n".join(f"- {line}" for line in focus) + "\n"


def _render_task_list(tasks: list[dict[str, Any]], empty: str) -> str:
    if not tasks:
        return f"{empty}\n"
    lines: list[str] = []
    for t in tasks:
        ws = t.get("workspace") or t.get("workspace_id") or "—"
        title = t.get("title", "")
        due = t.get("due_at") or t.get("due") or "—"
        lines.append(f"- [ ] ({ws}) {title}     due {due}")
    return "\n".join(lines) + "\n"


def _render_workspaces(workspaces: list[dict[str, Any]]) -> str:
    if not workspaces:
        return f"{_EMPTY_STATE['workspaces']}\n"
    lines: list[str] = []
    for w in workspaces:
        ws_id = w.get("id", "—")
        touch = w.get("last_touch_ago", "—")
        agent = w.get("agent_in_progress") or "idle"
        lines.append(f"- {ws_id}     last touch {touch}     {agent}")
    return "\n".join(lines) + "\n"


def _render_needs_you(needs: list[dict[str, Any]]) -> str:
    if not needs:
        return f"{_EMPTY_STATE['needs_you']}\n"
    lines: list[str] = []
    for n in needs:
        src = n.get("source_workspace", "—")
        persona = n.get("persona", "—")
        summary = n.get("summary", "")
        ago = n.get("queued_ago", "—")
        esc_id = n.get("escalation_id", "")
        suffix = f" — `{esc_id}`" if esc_id else ""
        lines.append(f"- {src}: {persona} blocked on {summary} (queued {ago}){suffix}")
    return "\n".join(lines) + "\n"


def _render_pending_out(items: list[dict[str, Any]]) -> str:
    if not items:
        return f"{_EMPTY_STATE['pending_out']}\n"
    lines: list[str] = []
    for it in items:
        tgt = it.get("target_workspace", "—")
        persona = it.get("target_persona") or "—"
        subj = it.get("subject", "")
        ago = it.get("queued_ago", "—")
        pid = it.get("prompt_id", "")
        suffix = f" — `{pid}`" if pid else ""
        lines.append(f"- → {tgt} ({persona}): {subj} (queued {ago}){suffix}")
    return "\n".join(lines) + "\n"


def _render_kit_noticed(observations: list[dict[str, Any]]) -> str:
    if not observations:
        return f"{_EMPTY_STATE['kit_noticed']}\n"
    lines: list[str] = []
    for o in observations:
        text = o.get("observation_text", "")
        oid = o.get("observation_id", "")
        suffix = f" — `{oid}`" if oid else ""
        lines.append(f"- {text}; want me to remember? [y/n]{suffix}")
    return "\n".join(lines) + "\n"
