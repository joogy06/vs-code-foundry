"""tool-bootstrap — kit_scaffold_project.

Drops a workspace bundle (PROJECT/HANDOVER/tasks/AGENTS/README + minor
boilerplate) into a target dir, interpolates {{placeholders}}, optionally
launches VS Code on it.

Spec contract: docs/kit-functional-spec.md §Pillar B.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ._common import (
    ToolContext,
    error_result,
    optional_str,
    require_str,
    success_result,
    update_checkpoint,
)

# Mapping of template-source filename -> target filename relative to the new
# project's root. CLAUDE.md is created as a symlink to AGENTS.md after copy.
_BUNDLE_FILES = {
    "PROJECT_template.md": "PROJECT.md",
    "HANDOVER_template.md": "HANDOVER.md",
    "tasks_template.md": "tasks.md",
    "AGENTS_template.md": "AGENTS.md",
    "README_template.md": "README.md",
    "gitignore_template": ".gitignore",
    "gitattributes_template": ".gitattributes",
}

_PLACEHOLDER_RE = re.compile(r"\{\{([A-Z_][A-Z0-9_]*)\}\}")


def _interpolate(text: str, placeholders: dict[str, str]) -> str:
    def replace(m: re.Match[str]) -> str:
        key = m.group(1)
        return placeholders.get(key, m.group(0))
    return _PLACEHOLDER_RE.sub(replace, text)


def _templates_dir() -> Path:
    # personal-os-server/tools/bootstrap.py  → repo_root/templates/
    return Path(__file__).resolve().parents[2] / "templates"


def kit_scaffold_project(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    """Scaffold a new workspace bundle at target_dir."""
    try:
        target_dir = Path(require_str(args, "target_dir", max_len=4096)).expanduser().resolve()
        project_name = require_str(args, "project_name", max_len=200)
        brief = require_str(args, "brief", max_len=20000)
    except ValueError as e:
        return error_result(str(e))

    force = bool(args.get("force"))
    open_vscode = bool(args.get("open_vscode", False))

    templates = _templates_dir()
    if not templates.exists():
        return error_result(f"templates directory missing: {templates}", code="config_error")

    # Refuse to overwrite a non-empty target unless --force.
    if target_dir.exists():
        if any(target_dir.iterdir()) and not force:
            return error_result(
                f"target_dir {target_dir} is non-empty (pass force=true to override)",
                code="target_not_empty",
            )

    target_dir.mkdir(parents=True, exist_ok=True)

    placeholders = {
        "PROJECT_NAME": project_name,
        "BRIEF": brief,
        "DATE": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "PYTHON_EXECUTABLE": "",  # not used by bundle templates
    }

    written: list[str] = []
    for src_name, dst_name in _BUNDLE_FILES.items():
        src = templates / src_name
        if not src.exists():
            continue
        try:
            content = src.read_text(encoding="utf-8")
        except OSError as e:
            return error_result(f"failed to read {src}: {e}", code="io_error")
        rendered = _interpolate(content, placeholders)
        dst = target_dir / dst_name
        dst.write_text(rendered, encoding="utf-8")
        written.append(str(dst))

    # CLAUDE.md → AGENTS.md symlink (matches the convention in this repo).
    claude_link = target_dir / "CLAUDE.md"
    if not claude_link.exists():
        try:
            os.symlink("AGENTS.md", claude_link)
            written.append(str(claude_link))
        except OSError:
            # Windows without dev-mode may not allow symlinks; fall back
            # to a plain text pointer.
            claude_link.write_text("> See [AGENTS.md](AGENTS.md).\n", encoding="utf-8")
            written.append(str(claude_link))

    # Minimal .wiki/ starter
    wiki_dir = target_dir / ".wiki"
    wiki_dir.mkdir(exist_ok=True)
    (wiki_dir / "WIKI.md").write_text(
        f"# {project_name} — wiki\n\nLocal markdown wiki.\n",
        encoding="utf-8",
    )
    written.append(str(wiki_dir / "WIKI.md"))

    # Optional VS Code launch — best-effort, never raises.
    vscode_launched = False
    vscode_error: str | None = None
    if open_vscode:
        code_exe = shutil.which("code") or shutil.which("code-insiders")
        if code_exe:
            try:
                subprocess.Popen(
                    [code_exe, "--new-window", str(target_dir)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                vscode_launched = True
            except OSError as e:
                vscode_error = str(e)
        else:
            vscode_error = "code executable not on PATH"

    ctx.events.append(
        "scaffold_project",
        session_id=ctx.session_id,
        args={"target_dir": str(target_dir), "project_name": project_name},
        result=f"{len(written)} files",
    )
    update_checkpoint(
        ctx,
        last_action="scaffold_project",
        focus_summary=f"Scaffolded {project_name} at {target_dir}",
    )

    return success_result(
        target_dir=str(target_dir),
        files_written=written,
        files_count=len(written),
        vscode_launched=vscode_launched,
        vscode_error=vscode_error,
    )


HANDLERS = {
    "kit_scaffold_project": kit_scaffold_project,
}
