#!/usr/bin/env python3
"""install-personal-os — cross-platform Python installer for KIT v0.1.

Creates the KIT state tree, deploys the workspace template (with
.vscode/mcp.json pointing at the ABSOLUTE Python path — R5), and copies the
persona body and copilot-instructions into the workspace.

Stdlib only (R8). Idempotent: re-runs are no-ops.

CLI:
    python3 install-personal-os.py [--yes] [--prefix DIR]
                                   [--workspace-dir DIR] [--skip-smoke]

`--prefix` overrides the KIT state directory (default ~/.vs-code-personal-os).
`--workspace-dir` overrides the workspace location
(default ~/personal-os-workspace).
`--yes` skips interactive confirmation.
`--skip-smoke` skips the post-install smoke test.

On Linux this is the full install path. The Windows-hardened .cmd/.ps1
wrapper layer is out of scope for v0.1 (see AGENTS.md note about not
shipping Windows installers in this build).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


_REPO_ROOT = Path(__file__).resolve().parents[1]
_TEMPLATES = _REPO_ROOT / "templates"
_SERVER_DIR = _REPO_ROOT / "personal-os-server"
_SERVER_ENTRY = _SERVER_DIR / "personal_os_server.py"


def _detect_python_executable() -> str:
    """Return an absolute python executable path (R5).

    Prefers sys.executable (the interpreter running this script). Falls
    back to PATH lookup. NEVER returns the bare string 'python3'.
    """
    cand = sys.executable
    if cand and os.path.isabs(cand) and os.path.exists(cand):
        return cand
    for name in ("python3", "python", "py"):
        found = shutil.which(name)
        if found:
            return os.path.abspath(found)
    raise SystemExit("could not locate a Python executable (looked for python3, python, py)")


def _confirm(question: str, *, default_yes: bool = True, assume_yes: bool = False) -> bool:
    if assume_yes:
        return True
    suffix = " [Y/n] " if default_yes else " [y/N] "
    try:
        answer = input(question + suffix).strip().lower()
    except EOFError:
        return default_yes
    if not answer:
        return default_yes
    return answer in ("y", "yes")


def _write_text_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _interpolate(text: str, vars_: dict[str, str]) -> str:
    pat = re.compile(r"\{\{([A-Z_][A-Z0-9_]*)\}\}")

    def repl(m: re.Match[str]) -> str:
        return vars_.get(m.group(1), m.group(0))
    return pat.sub(repl, text)


def _ensure_state_tree(state_dir: Path) -> list[str]:
    """Create the canonical ~/.vs-code-personal-os/ subtree."""
    created: list[str] = []
    paths = [
        state_dir,
        state_dir / "state",
        state_dir / "state" / "scratchpad",
        state_dir / "outbox",
        state_dir / "inbox",
        state_dir / "cache",
    ]
    for p in paths:
        if not p.exists():
            p.mkdir(parents=True, exist_ok=True)
            created.append(str(p))
    config_path = state_dir / "config.json"
    if not config_path.exists():
        _write_text_atomic(config_path, json.dumps(
            {
                "version": 1,
                "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "workspace_default": "~/personal-os-workspace",
            },
            indent=2,
        ) + "\n")
        created.append(str(config_path))
    return created


def _deploy_workspace(
    *,
    workspace_dir: Path,
    state_dir: Path,
    python_exe: str,
    persona_body_src: Path,
    force: bool,
) -> list[str]:
    """Deploy the personal-os workspace files (.vscode + .github + agents)."""
    written: list[str] = []
    workspace_dir.mkdir(parents=True, exist_ok=True)

    placeholders = {
        "PYTHON_EXECUTABLE": python_exe,
        "PERSONAL_OS_SERVER_PATH": str(_SERVER_ENTRY),
        "PERSONAL_OS_HOME": str(state_dir),
        "WORKSPACE_ROOT": str(workspace_dir),
    }

    # .vscode/mcp.json with absolute python path (R5 — validated below).
    mcp_src = _TEMPLATES / ".vscode" / "mcp.json"
    mcp_dst = workspace_dir / ".vscode" / "mcp.json"
    if mcp_dst.exists() and not force:
        # honor user-edited mcp.json
        pass
    else:
        _write_text_atomic(mcp_dst, _interpolate(mcp_src.read_text(encoding="utf-8"), placeholders))
        written.append(str(mcp_dst))

    # .vscode/tasks.json + settings.json
    for fname in ("tasks.json", "settings.json"):
        src = _TEMPLATES / ".vscode" / fname
        dst = workspace_dir / ".vscode" / fname
        if not dst.exists() or force:
            _write_text_atomic(dst, _interpolate(src.read_text(encoding="utf-8"), placeholders))
            written.append(str(dst))

    # .github/copilot-instructions.md
    src = _TEMPLATES / ".github" / "copilot-instructions.md"
    dst = workspace_dir / ".github" / "copilot-instructions.md"
    if not dst.exists() or force:
        _write_text_atomic(dst, src.read_text(encoding="utf-8"))
        written.append(str(dst))

    # .github/agents/kit.agent.md (verbatim copy of the canonical body)
    dst = workspace_dir / ".github" / "agents" / "kit.agent.md"
    if not dst.exists() or force:
        _write_text_atomic(dst, persona_body_src.read_text(encoding="utf-8"))
        written.append(str(dst))

    # Touch a starter morning-brief so VS Code's tasks.json runOn folderOpen
    # has something to focus on. The server will overwrite this on its
    # first initialize.
    brief = workspace_dir / "morning-brief.md"
    if not brief.exists():
        _write_text_atomic(
            brief,
            "# KIT — morning brief (initial)\n\n"
            "_The personal-os MCP server will rewrite this on its first "
            "`initialize` handshake. Open Copilot Chat and run `@kit status` to "
            "trigger a refresh._\n",
        )
        written.append(str(brief))

    return written


def _validate_mcp_json(mcp_path: Path, expected_python: str) -> None:
    """Hard-fail if .vscode/mcp.json contains the bare string 'python3' (R5)."""
    if not mcp_path.exists():
        raise SystemExit(f"expected mcp.json at {mcp_path}")
    raw = mcp_path.read_text(encoding="utf-8")
    data = json.loads(raw)
    cmd = data.get("servers", {}).get("personal-os", {}).get("command")
    if not cmd:
        raise SystemExit(f"mcp.json missing servers.personal-os.command at {mcp_path}")
    if cmd == "python3" or cmd == "python":
        raise SystemExit(
            f"R5 violation: mcp.json command is {cmd!r} — must be an absolute path. "
            f"Expected: {expected_python}"
        )
    if not os.path.isabs(cmd):
        raise SystemExit(f"R5 violation: mcp.json command {cmd!r} is not absolute")


def _run_smoke(python_exe: str, state_dir: Path) -> tuple[bool, str]:
    smoke = _SERVER_DIR / "smoke_runner.py"
    if not smoke.exists():
        return False, f"smoke_runner.py not found at {smoke}"
    env = os.environ.copy()
    # Use a sandbox state dir so the smoke doesn't trample real state.
    sandbox = state_dir / "smoke-sandbox"
    sandbox.mkdir(parents=True, exist_ok=True)
    env["PERSONAL_OS_HOME"] = str(sandbox)
    env["PERSONAL_OS_WORKSPACE_ROOT"] = str(sandbox / "workspace")
    try:
        proc = subprocess.run(
            [python_exe, str(smoke), "--server-path", str(_SERVER_ENTRY),
             "--state-dir", str(sandbox), "--timeout-s", "30"],
            capture_output=True, text=True, env=env, timeout=60,
        )
    except subprocess.TimeoutExpired:
        return False, "smoke runner timed out"
    if proc.returncode == 0:
        return True, proc.stdout + proc.stderr
    return False, proc.stdout + proc.stderr


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Install KIT v0.1 (personal-os-server).")
    parser.add_argument("--yes", action="store_true", help="non-interactive")
    parser.add_argument("--prefix", type=Path, help="state dir override")
    parser.add_argument("--workspace-dir", type=Path, help="workspace location")
    parser.add_argument("--skip-smoke", action="store_true", help="skip post-install smoke")
    parser.add_argument("--force", action="store_true", help="overwrite existing workspace files")
    args = parser.parse_args(argv)

    python_exe = _detect_python_executable()
    state_dir = (args.prefix or Path("~/.vs-code-personal-os")).expanduser().resolve()
    workspace_dir = (args.workspace_dir or Path("~/personal-os-workspace")).expanduser().resolve()
    # Persona body: post-2026-05-18 merge into vs-code-foundry, kit.agent.md
    # is hoisted to the foundry-repo-root agents/ dir. In the legacy standalone
    # vs-code-personal-os layout it lives at personal-os/agents/. Try the
    # hoisted location first (canonical post-merge), fall back to the legacy
    # path (kept working for users who clone the archived standalone repo).
    persona_body_src = _REPO_ROOT.parent / "agents" / "kit.agent.md"
    if not persona_body_src.exists():
        persona_body_src = _REPO_ROOT / "agents" / "kit.agent.md"

    print(f"KIT v0.1 install — python: {python_exe}")
    print(f"  state dir: {state_dir}")
    print(f"  workspace: {workspace_dir}")
    print(f"  server:    {_SERVER_ENTRY}")
    print(f"  templates: {_TEMPLATES}")

    if not persona_body_src.exists():
        raise SystemExit(f"missing persona body: {persona_body_src}")
    if not _TEMPLATES.exists():
        raise SystemExit(f"missing templates dir: {_TEMPLATES}")
    if not _SERVER_ENTRY.exists():
        raise SystemExit(f"missing server entry: {_SERVER_ENTRY}")

    if not _confirm("Proceed?", assume_yes=args.yes):
        print("Aborted.")
        return 1

    created = _ensure_state_tree(state_dir)
    deployed = _deploy_workspace(
        workspace_dir=workspace_dir,
        state_dir=state_dir,
        python_exe=python_exe,
        persona_body_src=persona_body_src,
        force=args.force,
    )

    mcp_path = workspace_dir / ".vscode" / "mcp.json"
    _validate_mcp_json(mcp_path, python_exe)

    print()
    print(f"  state tree: {len(created)} entries created")
    for c in created:
        print(f"    + {c}")
    print(f"  workspace:  {len(deployed)} files written")
    for d in deployed:
        print(f"    + {d}")

    smoke_status = "skipped"
    if not args.skip_smoke:
        ok, log = _run_smoke(python_exe, state_dir)
        smoke_status = "PASS" if ok else "FAIL"
        print(f"\n  smoke:      {smoke_status}")
        if not ok:
            print("---")
            print(log)
            print("---")
            return 2

    print(f"\nDone. Open VS Code on {workspace_dir} and `@kit status` in Copilot Chat.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
