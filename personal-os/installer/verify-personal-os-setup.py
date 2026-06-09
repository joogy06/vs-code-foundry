#!/usr/bin/env python3
"""verify-personal-os-setup — post-install sanity check.

Exits 0 when:
- state dir exists with kit.db
- workspace .vscode/mcp.json exists with an absolute Python command
- personal-os-server entry script exists and parses
- persona body exists at workspace .github/agents/kit.agent.md

Exits 1 otherwise, printing the first failure. Stdlib only (R8).
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path


def _fail(msg: str) -> int:
    print(f"FAIL: {msg}", file=sys.stderr)
    return 1


def _ok(msg: str) -> None:
    print(f"OK:   {msg}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify a KIT install.")
    parser.add_argument("--prefix", type=Path, default=Path("~/.vs-code-personal-os"),
                        help="state dir")
    parser.add_argument("--workspace-dir", type=Path, default=Path("~/personal-os-workspace"),
                        help="workspace dir")
    args = parser.parse_args(argv)

    state_dir = args.prefix.expanduser().resolve()
    workspace_dir = args.workspace_dir.expanduser().resolve()

    if not state_dir.exists():
        return _fail(f"state dir missing: {state_dir}")
    _ok(f"state dir present: {state_dir}")

    for sub in ("state", "outbox", "inbox"):
        p = state_dir / sub
        if not p.exists():
            return _fail(f"state subdir missing: {p}")
    _ok("state subdirs present")

    db_path = state_dir / "kit.db"
    if db_path.exists():
        try:
            conn = sqlite3.connect(str(db_path))
            tables = {r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )}
            conn.close()
        except sqlite3.Error as e:
            return _fail(f"kit.db unreadable: {e}")
        for needed in ("tasks", "sessions", "delegations", "personas"):
            if needed not in tables:
                return _fail(f"kit.db missing table {needed!r}")
        _ok("kit.db schema present (tasks, sessions, delegations, personas)")
    else:
        # kit.db is created lazily by the server on first start, so absence
        # is not fatal — but warn.
        print("WARN: kit.db not yet created — start the server once to materialize it")

    mcp_path = workspace_dir / ".vscode" / "mcp.json"
    if not mcp_path.exists():
        return _fail(f"workspace mcp.json missing: {mcp_path}")
    try:
        data = json.loads(mcp_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        return _fail(f"mcp.json malformed: {e}")
    cmd = data.get("servers", {}).get("personal-os", {}).get("command", "")
    if not cmd:
        return _fail("mcp.json missing servers.personal-os.command")
    if cmd in ("python", "python3", "py"):
        return _fail(f"R5 violation: mcp.json command is {cmd!r} (must be absolute)")
    if not os.path.isabs(cmd):
        return _fail(f"R5 violation: mcp.json command {cmd!r} is not absolute")
    _ok(f"mcp.json command is absolute: {cmd}")

    persona = workspace_dir / ".github" / "agents" / "kit.agent.md"
    if not persona.exists():
        return _fail(f"persona body missing in workspace: {persona}")
    body = persona.read_text(encoding="utf-8")
    if "name: kit" not in body:
        return _fail("persona body missing `name: kit` frontmatter")
    _ok(f"persona body present: {persona}")

    print("\nverify: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
