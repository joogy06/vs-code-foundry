"""tool-registry — kit_register_workspace, kit_resume, and the persona-zoo
enumeration guard.

The persona enumeration is the safety-critical bit (Persona enumeration
safety § of the spec):

- 200ms hard wall-clock cap
- Filename allowlist `[a-z][a-z0-9_-]{0,30}\\.agent\\.md`
- Frontmatter is parsed as PLAIN TEXT (never eval'd / yaml.load)
- Required fields: name, description, target
- name must match `[a-z0-9_-]{1,30}`; nothing else gets through
- Missing agents dir is silent (foundry not installed = standalone mode)
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import time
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


PERSONA_ENUM_TIME_CAP_MS = 200
_FILENAME_RE = re.compile(r"^[a-z][a-z0-9_-]{0,30}\.agent\.md$")
_NAME_RE = re.compile(r"^[a-z0-9_-]{1,30}$")
_CTRL_CHARS_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_WORKSPACE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,62}$")

_REQUIRED_FRONTMATTER_FIELDS = ("name", "description", "target")


# ----------------------------------------------------------- persona enum


def _parse_frontmatter(text: str) -> dict[str, str] | None:
    """Return a flat string->string dict of the YAML frontmatter, or None
    if absent. Never executes any input — just splits on lines."""
    if not text.startswith("---\n") and not text.startswith("---\r\n"):
        return None
    end = text.find("\n---", 4)
    if end < 0:
        return None
    block = text[4:end]
    out: dict[str, str] = {}
    current_key: str | None = None
    for raw in block.splitlines():
        line = raw.rstrip()
        if not line or line.lstrip().startswith("#"):
            continue
        # We only care about top-level scalar `key: value` pairs. Lists and
        # nested dicts are ignored (e.g. `tools:` list, `model:` list).
        if line.startswith(" ") or line.startswith("\t") or line.startswith("-"):
            current_key = None
            continue
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        key = key.strip().lower()
        value = value.strip().strip("'").strip('"')
        if not value:
            current_key = key
            continue
        out[key] = value
        current_key = None
    return out


def _enumerate_dir(
    agents_dir: Path,
    workspace_id: str,
    *,
    time_budget_ms: int,
    started_at: float,
    warnings: list[str],
) -> list[dict[str, str]]:
    """Enumerate one agents dir under the time budget; append warnings."""
    found: list[dict[str, str]] = []
    if not agents_dir.exists():
        return found
    try:
        entries = sorted(agents_dir.iterdir())
    except OSError as e:
        warnings.append(f"cannot list {agents_dir}: {e}")
        return found

    for entry in entries:
        elapsed_ms = (time.monotonic() - started_at) * 1000.0
        if elapsed_ms >= time_budget_ms:
            warnings.append(
                f"persona enumeration timed out at {len(found)} agents "
                f"in {agents_dir} (cap {time_budget_ms}ms)"
            )
            break

        if not entry.is_file():
            continue
        if not _FILENAME_RE.match(entry.name):
            warnings.append(f"skipping {entry.name}: filename not allowlisted")
            continue

        try:
            text = entry.read_text(encoding="utf-8", errors="strict")
        except (OSError, UnicodeDecodeError) as e:
            warnings.append(f"cannot read {entry.name}: {e}")
            continue

        fm = _parse_frontmatter(text)
        if not fm:
            warnings.append(f"skipping {entry.name}: no parseable frontmatter")
            continue

        missing = [k for k in _REQUIRED_FRONTMATTER_FIELDS if k not in fm]
        if missing:
            warnings.append(
                f"skipping {entry.name}: missing frontmatter fields {missing}"
            )
            continue

        name = fm.get("name", "")
        if not _NAME_RE.match(name):
            warnings.append(
                f"skipping {entry.name}: name {name!r} fails allowlist"
            )
            continue

        # Reject control chars in any frontmatter string field.
        bad = [k for k, v in fm.items() if _CTRL_CHARS_RE.search(v)]
        if bad:
            warnings.append(
                f"skipping {entry.name}: control characters in {bad}"
            )
            continue

        desc = fm.get("description", "")
        if len(desc) > 500:
            warnings.append(f"skipping {entry.name}: description > 500 chars")
            continue
        target = fm.get("target", "")
        if len(target) > 30:
            warnings.append(f"skipping {entry.name}: target > 30 chars")
            continue

        # filename stem must match name (defensive — prevents an agent
        # claiming the slot of another persona).
        if entry.stem.replace(".agent", "") != name:
            warnings.append(
                f"skipping {entry.name}: name {name!r} != filename stem"
            )
            continue

        found.append({
            "workspace_id": workspace_id,
            "persona_name": name,
            "agent_file_path": str(entry),
            "description": desc,
            "target": target,
        })

    return found


def enumerate_personas(ctx: ToolContext) -> dict[str, Any]:
    """Validated time-capped enum across the unified foundry agents dir.

    Writes ${state_dir}/personas-registry.json atomically.
    Batches `last_seen` updates into kit.db.personas in one transaction.
    """
    started = time.monotonic()
    warnings: list[str] = []
    all_personas: list[dict[str, str]] = []

    # All personas live in the foundry agents dir post-2026-05-18 merge.
    # The personal-os subsystem no longer has a separate agents/ tree;
    # kit.agent.md sits alongside foundry/forge/bob/alf/pa.
    agents_dir = Path(
        os.environ.get("FOUNDRY_HOME") or os.path.expanduser("~/.vs-code-foundry")
    ) / "agents"
    personas = _enumerate_dir(
        agents_dir, "vs-code-foundry",
        time_budget_ms=PERSONA_ENUM_TIME_CAP_MS,
        started_at=started, warnings=warnings,
    )
    all_personas.extend(personas)

    elapsed_ms = (time.monotonic() - started) * 1000.0

    # Write registry atomically.
    registry_path = ctx.state_dir / "personas-registry.json"
    registry_payload = {
        "version": 1,
        "generated_at": now_iso(),
        "elapsed_ms": round(elapsed_ms, 2),
        "personas": all_personas,
        "warnings": warnings,
    }
    fd, tmp_name = tempfile.mkstemp(
        prefix="personas-registry.", suffix=".tmp", dir=str(ctx.state_dir),
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fp:
            json.dump(registry_payload, fp, ensure_ascii=False, indent=2, sort_keys=True)
            fp.flush()
            try:
                os.fsync(fp.fileno())
            except OSError:
                pass
        os.replace(tmp_name, registry_path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise

    # Batched last_seen update — one transaction.
    seen_at = now_iso()
    if all_personas:
        ctx.db.executemany(
            """
            INSERT INTO personas (workspace_id, persona_name, agent_file_path, last_seen)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(workspace_id, persona_name) DO UPDATE SET
              agent_file_path = excluded.agent_file_path,
              last_seen = excluded.last_seen
            """,
            [
                (p["workspace_id"], p["persona_name"], p["agent_file_path"], seen_at)
                for p in all_personas
            ],
        )

    ctx.events.append(
        "enumerate_personas",
        session_id=ctx.session_id,
        args={"count": len(all_personas), "elapsed_ms": round(elapsed_ms, 2)},
        result=f"{len(all_personas)} personas, {len(warnings)} warnings",
    )

    return {
        "personas": all_personas,
        "warnings": warnings,
        "elapsed_ms": elapsed_ms,
        "registry_path": str(registry_path),
    }


# ---------------------------------------------------------- workspace registry


def kit_register_workspace(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    """Add (or update) a workspace entry in workspaces.json."""
    try:
        path = require_str(args, "path", max_len=4096)
        ws_id = require_str(args, "id", max_len=64).strip().lower()
    except ValueError as e:
        return error_result(str(e))

    if not _WORKSPACE_ID_RE.match(ws_id):
        return error_result(
            f"workspace id {ws_id!r} must match [a-z0-9][a-z0-9._-]{{0,62}}"
        )

    ws_path = Path(path).expanduser()
    tags_raw = args.get("tags") or []
    if not isinstance(tags_raw, list):
        return error_result("tags must be a list of strings")
    tags = [str(t)[:64] for t in tags_raw if isinstance(t, str)]

    registry_path = ctx.state_dir / "workspaces.json"
    if registry_path.exists():
        try:
            registry = json.loads(registry_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            registry = {"version": 1, "workspaces": {}}
    else:
        registry = {"version": 1, "workspaces": {}}

    workspaces = registry.setdefault("workspaces", {})
    entry_existed = ws_id in workspaces
    workspaces[ws_id] = {
        "path": str(ws_path),
        "foundry_tasks_db": str(Path("~/.vs-code-foundry/tasks.db").expanduser()),
        "registered_at": workspaces.get(ws_id, {}).get("registered_at") or now_iso(),
        "updated_at": now_iso(),
        "tags": tags,
    }

    fd, tmp_name = tempfile.mkstemp(
        prefix="workspaces.", suffix=".tmp", dir=str(ctx.state_dir),
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fp:
            json.dump(registry, fp, ensure_ascii=False, indent=2, sort_keys=True)
            fp.flush()
            try:
                os.fsync(fp.fileno())
            except OSError:
                pass
        os.replace(tmp_name, registry_path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise

    ctx.events.append(
        "register_workspace",
        session_id=ctx.session_id,
        args={"workspace_id": ws_id, "path": str(ws_path), "updated": entry_existed},
        result=ws_id,
    )
    update_checkpoint(
        ctx,
        last_action="register_workspace",
        focus_workspace=ws_id,
        focus_summary=f"Registered workspace {ws_id}",
    )

    return success_result(
        workspace_id=ws_id,
        path=str(ws_path),
        updated=entry_existed,
        registry_path=str(registry_path),
    )


def kit_resume(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    """Return a 'where you left off' summary from the checkpoint + event tail."""
    summary = ctx.state.resume_summary() or {
        "session_id": ctx.session_id,
        "last_action_at": None,
        "last_action": None,
        "focus_summary": "",
        "focus_task_id": None,
        "focus_workspace": "",
        "scratchpad_path": str(ctx.state.scratchpad_path(ctx.session_id)),
        "recent_events": [],
    }
    tail = ctx.events.tail(20)
    ctx.events.append(
        "resume_session",
        session_id=ctx.session_id,
        args={},
        result=f"events-tail={len(tail)}",
    )
    update_checkpoint(ctx, last_action="resume_session")
    return success_result(resume=summary, recent_events=tail)


HANDLERS = {
    "kit_register_workspace": kit_register_workspace,
    "kit_resume": kit_resume,
}
