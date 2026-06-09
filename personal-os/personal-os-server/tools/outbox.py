"""tool-outbox — kit_queue_prompt / kit_outbox_show.

Writes JSON envelope files under
    ~/.vs-code-personal-os/outbox/<target-workspace>/<ISO-timestamp>-<seq>.json

and lists pending envelopes for the morning-brief / chat surface.

Spec contract: docs/kit-functional-spec.md §Pillar C; §Coordination
protocols → Protocol 3.
"""

from __future__ import annotations

import json
import os
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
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

_WS_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,62}$")
_seq_lock = threading.Lock()
_seq_state: dict[str, tuple[str, int]] = {}  # target_ws -> (second_bucket, counter)


def _normalize_ws_id(ws_id: str) -> str:
    """Lowercase, validate against the workspace-id grammar."""
    ws = ws_id.strip().lower()
    if not _WS_ID_RE.match(ws):
        raise ValueError(
            f"workspace id {ws_id!r} must match [a-z0-9][a-z0-9._-]{{0,62}}"
        )
    return ws


def _next_seq(target_ws: str) -> tuple[str, int]:
    """Generate a monotonic (second_bucket, seq) within a single process.

    `second_bucket` is the ISO timestamp truncated to seconds (compact form
    'YYYYMMDDTHHMMSS'). Within the same second for the same target, seq
    increments; a new second resets to 1.
    """
    now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    with _seq_lock:
        bucket, counter = _seq_state.get(target_ws, ("", 0))
        if bucket == now:
            counter += 1
        else:
            counter = 1
        _seq_state[target_ws] = (now, counter)
    return now, counter


def kit_queue_prompt(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    """Write a JSON prompt envelope into outbox/<target-ws>/."""
    try:
        target_ws = _normalize_ws_id(require_str(args, "target_workspace", max_len=64))
        subject = require_str(args, "subject", max_len=500)
        body_md = require_str(args, "body_md", max_len=200_000)
    except ValueError as e:
        return error_result(str(e))

    target_persona = optional_str(args, "target_persona", max_len=64)
    priority = (optional_str(args, "priority", max_len=16) or "normal").lower()
    if priority not in ("low", "normal", "high"):
        return error_result(f"invalid priority {priority!r}; expected low|normal|high")
    expires_after_h = optional_int(args, "expires_after_h") or 24
    if expires_after_h < 1 or expires_after_h > 30 * 24:
        return error_result("expires_after_h must be in [1, 720]")

    bucket, seq = _next_seq(target_ws)
    fname = f"{bucket}-{seq:03d}.json"

    outbox_dir = ctx.state_dir / "outbox" / target_ws
    outbox_dir.mkdir(parents=True, exist_ok=True)
    path = outbox_dir / fname

    envelope = {
        "version": 1,
        "from_workspace": "vs-code-personal-os",
        "from_persona": "kit",
        "to_workspace": target_ws,
        "to_persona": target_persona,
        "priority": priority,
        "expires_after_h": expires_after_h,
        "created_at": now_iso(),
        "subject": subject,
        "body_md": body_md,
    }

    # Atomic write.
    tmp = path.with_suffix(".json.tmp")
    try:
        with tmp.open("w", encoding="utf-8") as fp:
            json.dump(envelope, fp, ensure_ascii=False, indent=2, sort_keys=True)
            fp.flush()
            try:
                os.fsync(fp.fileno())
            except OSError:
                pass
        os.replace(tmp, path)
    except OSError as e:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        return error_result(f"failed to write envelope: {e}", code="io_error")

    # Record the delegation.
    deleg_id = ctx.db.execute(
        """
        INSERT INTO delegations
          (session_id, target_workspace, target_persona, prompt_path, queued_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (ctx.session_id, target_ws, target_persona, str(path.relative_to(ctx.state_dir)), now_iso()),
    )

    ctx.events.append(
        "queue_prompt",
        session_id=ctx.session_id,
        args={
            "target_workspace": target_ws,
            "target_persona": target_persona,
            "prompt_path": str(path),
        },
        result=f"deleg#{deleg_id}",
    )
    update_checkpoint(
        ctx,
        last_action="queue_prompt",
        focus_workspace=target_ws,
        focus_summary=f"Queued: {subject}",
    )

    return success_result(
        prompt_path=str(path),
        delegation_id=deleg_id,
        envelope=envelope,
    )


def kit_outbox_show(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    """List pending outbox envelopes across all target workspaces (or one)."""
    filter_ws = optional_str(args, "target_workspace", max_len=64)
    if filter_ws:
        try:
            filter_ws = _normalize_ws_id(filter_ws)
        except ValueError as e:
            return error_result(str(e))

    outbox_root = ctx.state_dir / "outbox"
    if not outbox_root.exists():
        return success_result(prompts=[], count=0)

    now = datetime.now(timezone.utc)
    out: list[dict[str, Any]] = []
    for tgt_dir in sorted(outbox_root.iterdir()):
        if not tgt_dir.is_dir() or tgt_dir.name == "consumed":
            continue
        if filter_ws and tgt_dir.name != filter_ws:
            continue
        for f in sorted(tgt_dir.glob("*.json")):
            try:
                env = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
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
                "prompt_id": f.stem,
                "prompt_path": str(f),
                **{k: env.get(k) for k in (
                    "to_workspace", "to_persona", "priority", "subject",
                    "created_at", "expires_after_h", "body_md",
                )},
            })
    return success_result(prompts=out, count=len(out))


HANDLERS = {
    "kit_queue_prompt": kit_queue_prompt,
    "kit_outbox_show": kit_outbox_show,
}
