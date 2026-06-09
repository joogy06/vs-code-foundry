"""tool-inbox — kit_inbox_list / kit_inbox_resolve.

Reads ~/.vs-code-personal-os/inbox/<source-ws>/*.json escalations,
surfaces them, and on resolve archives the source file into
inbox/<src>/resolved/ + writes a reply envelope to outbox/<src>/.

Spec contract: docs/kit-functional-spec.md §Coordination protocols →
Protocol 3.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ._common import (
    ToolContext,
    error_result,
    now_iso,
    optional_str,
    require_str,
    success_result,
    update_checkpoint,
)
from .outbox import _normalize_ws_id, kit_queue_prompt


_VALID_DECISIONS = ("yes", "no", "note")


def kit_inbox_list(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    """List unresolved escalation envelopes across all source workspaces."""
    filter_src = optional_str(args, "source_workspace", max_len=64)
    if filter_src:
        try:
            filter_src = _normalize_ws_id(filter_src)
        except ValueError as e:
            return error_result(str(e))

    inbox_root = ctx.state_dir / "inbox"
    if not inbox_root.exists():
        return success_result(escalations=[], count=0)

    out: list[dict[str, Any]] = []
    for src_dir in sorted(inbox_root.iterdir()):
        if not src_dir.is_dir() or src_dir.name == "resolved":
            continue
        if filter_src and src_dir.name != filter_src:
            continue
        for f in sorted(src_dir.glob("*.json")):
            try:
                env = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            out.append({
                "escalation_id": f.stem,
                "escalation_path": str(f),
                **{k: env.get(k) for k in (
                    "from_workspace", "from_persona", "priority", "subject",
                    "created_at", "expires_after_h", "body_md", "context_link",
                )},
            })
    return success_result(escalations=out, count=len(out))


def kit_inbox_resolve(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    """Resolve an escalation: archive the source, write a reply envelope."""
    try:
        escalation_id = require_str(args, "escalation_id", max_len=200)
        decision = require_str(args, "decision", max_len=16).lower()
    except ValueError as e:
        return error_result(str(e))

    if decision not in _VALID_DECISIONS:
        return error_result(
            f"invalid decision {decision!r}; expected one of {_VALID_DECISIONS}"
        )

    note = optional_str(args, "note", max_len=20000) or ""
    if decision == "note" and not note:
        return error_result("decision='note' requires non-empty note")

    # Locate the source escalation file.
    inbox_root = ctx.state_dir / "inbox"
    src_path: Path | None = None
    src_ws: str | None = None
    if inbox_root.exists():
        for src_dir in inbox_root.iterdir():
            if not src_dir.is_dir() or src_dir.name == "resolved":
                continue
            candidate = src_dir / f"{escalation_id}.json"
            if candidate.exists():
                src_path = candidate
                src_ws = src_dir.name
                break
    if src_path is None or src_ws is None:
        return error_result(f"escalation {escalation_id!r} not found", code="not_found")

    try:
        env = json.loads(src_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        return error_result(f"failed to read escalation: {e}", code="io_error")

    # Move the source file into resolved/ with a resolution note appended.
    resolved_dir = inbox_root / src_ws / "resolved"
    resolved_dir.mkdir(parents=True, exist_ok=True)
    resolved_path = resolved_dir / f"{escalation_id}.json"
    env["resolution"] = {
        "decision": decision,
        "note": note,
        "resolved_at": now_iso(),
    }
    try:
        resolved_path.write_text(
            json.dumps(env, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        os.unlink(src_path)
    except OSError as e:
        return error_result(f"failed to archive escalation: {e}", code="io_error")

    # Compose a reply envelope and write it to the source workspace's outbox.
    reply_body = _compose_reply_body(env, decision, note)
    reply_subject = f"Re: {env.get('subject', '(no subject)')}"
    reply_args = {
        "target_workspace": src_ws,
        "target_persona": env.get("from_persona"),
        "subject": reply_subject,
        "body_md": reply_body,
        "priority": env.get("priority", "normal"),
        "expires_after_h": 168,  # 7 days
    }
    reply = kit_queue_prompt(ctx, reply_args)
    # `kit_queue_prompt` already wrote its own events.jsonl entry; layer the
    # inbox_resolve on top so the audit trail is complete.

    ctx.events.append(
        "inbox_resolve",
        session_id=ctx.session_id,
        args={
            "escalation_id": escalation_id,
            "source_workspace": src_ws,
            "decision": decision,
        },
        result=str(resolved_path),
    )
    update_checkpoint(
        ctx,
        last_action="inbox_resolve",
        focus_workspace=src_ws,
        focus_summary=f"Resolved {escalation_id} as {decision}",
    )

    return success_result(
        escalation_id=escalation_id,
        source_workspace=src_ws,
        decision=decision,
        resolved_path=str(resolved_path),
        reply=reply,
    )


def _compose_reply_body(env: dict[str, Any], decision: str, note: str) -> str:
    lines = [
        f"# KIT resolution — `{decision}`",
        "",
        f"Original from: `{env.get('from_persona', '—')}` in workspace `{env.get('from_workspace', '—')}`.",
        f"Original subject: {env.get('subject', '(no subject)')}",
        "",
        "## Decision",
        "",
        f"**{decision}**",
        "",
    ]
    if note:
        lines += ["## Note from user", "", note, ""]
    lines += [
        "## Original message",
        "",
        env.get("body_md", "(none)"),
    ]
    return "\n".join(lines) + "\n"


HANDLERS = {
    "kit_inbox_list": kit_inbox_list,
    "kit_inbox_resolve": kit_inbox_resolve,
}
