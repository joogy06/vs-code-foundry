"""tool-prefs — kit_note_preference.

Explicit-only personalization capture (v0.1). Writes to a shared user wiki at
`~/wiki-local/personal/` and registers it in `~/.wiki-registry.yaml` with
`role: shared`.

Spec contract: docs/kit-functional-spec.md §Pillar D — Personalization
(explicit-only in v0.1).

No passive observation, no pattern detection. The chat persona invokes this
only when the user explicitly asks ("remember I prefer X").
"""

from __future__ import annotations

import os
import re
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


_CATEGORY_RE = re.compile(r"^[a-z][a-z0-9-]{0,30}$")
_WIKI_DIR = Path("~/wiki-local/personal").expanduser()
_WIKI_REGISTRY = Path("~/.wiki-registry.yaml").expanduser()


def _ensure_wiki() -> tuple[Path, bool]:
    """Ensure the wiki dir + bootstrap files exist. Returns (dir, created)."""
    created = False
    if not _WIKI_DIR.exists():
        _WIKI_DIR.mkdir(parents=True, exist_ok=True)
        created = True

    wiki_md = _WIKI_DIR / "WIKI.md"
    if not wiki_md.exists():
        wiki_md.write_text(
            "# Personal wiki\n\n"
            "Cross-tool shared preferences and decisions captured via KIT and\n"
            "any other tool that reads `~/wiki-local/personal/`.\n\n"
            "## Pages\n\n"
            "- [`kit-profile.md`](kit-profile.md) — current confirmed preferences\n"
            "- [`kit-changelog.md`](kit-changelog.md) — append-only history\n",
            encoding="utf-8",
        )
        created = True

    profile = _WIKI_DIR / "kit-profile.md"
    if not profile.exists():
        profile.write_text(
            "# KIT profile — confirmed preferences\n\n"
            "_Captured via `@kit remember <text>` (explicit-only in v0.1)._\n\n",
            encoding="utf-8",
        )
        created = True

    changelog = _WIKI_DIR / "kit-changelog.md"
    if not changelog.exists():
        changelog.write_text(
            "# KIT changelog — preference history (append-only)\n\n",
            encoding="utf-8",
        )
        created = True

    return _WIKI_DIR, created


def _ensure_registry() -> bool:
    """Append a shared-role registration to ~/.wiki-registry.yaml if absent.

    The format is a minimal hand-written YAML stub — stdlib doesn't ship a
    YAML parser, and KIT's only contract with the registry is that the
    wiki path is recorded somewhere a human or another tool can find.
    Returns True if a new line was appended.
    """
    target = str(_WIKI_DIR)
    if _WIKI_REGISTRY.exists():
        try:
            content = _WIKI_REGISTRY.read_text(encoding="utf-8")
        except OSError:
            content = ""
        if target in content:
            return False
        # Append a YAML list entry. We don't parse — just write a block that
        # any YAML reader will accept as additional entries.
        addition = (
            "\n# Auto-registered by KIT v0.1 (personal-os-server)\n"
            "- id: personal\n"
            "  path: " + target + "\n"
            "  role: shared\n"
            "  registered_at: " + now_iso() + "\n"
        )
        with _WIKI_REGISTRY.open("a", encoding="utf-8") as fp:
            fp.write(addition)
        return True

    _WIKI_REGISTRY.write_text(
        "# Wiki registry — discovered by Codex, Claude, Obsidian, KIT.\n"
        "wikis:\n"
        "- id: personal\n"
        "  path: " + target + "\n"
        "  role: shared\n"
        "  registered_at: " + now_iso() + "\n",
        encoding="utf-8",
    )
    return True


def _append_changelog(category: str, value: str, why: str | None) -> Path:
    changelog = _WIKI_DIR / "kit-changelog.md"
    ts = now_iso()
    entry = f"\n## {ts} — {category}\n\n**Value**: {value}\n"
    if why:
        entry += f"\n**Why**: {why}\n"
    with changelog.open("a", encoding="utf-8") as fp:
        fp.write(entry)
    return changelog


_CATEGORY_HEADER_RE_TPL = r"^## {category}\s*$"


def _upsert_profile_category(category: str, value: str, why: str | None) -> Path:
    """Replace the section under `## <category>` (or append a new one)."""
    profile = _WIKI_DIR / "kit-profile.md"
    body = profile.read_text(encoding="utf-8") if profile.exists() else ""
    header = f"## {category}"
    section = f"\n{header}\n\n{value.strip()}\n"
    if why:
        section += f"\n_Why: {why.strip()}_\n"

    pattern = re.compile(
        rf"(^{re.escape(header)}\s*$)(.*?)(?=^## |\Z)",
        re.MULTILINE | re.DOTALL,
    )
    if pattern.search(body):
        new_body = pattern.sub(section.rstrip() + "\n", body)
    else:
        sep = "" if body.endswith("\n") or not body else "\n"
        new_body = body + sep + section

    profile.write_text(new_body, encoding="utf-8")
    return profile


def kit_note_preference(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    """Capture an explicit preference; write to the user-shared wiki."""
    try:
        category = require_str(args, "category", max_len=40)
        value = require_str(args, "value", max_len=4000)
    except ValueError as e:
        return error_result(str(e))

    why = optional_str(args, "why", max_len=2000)

    cat = category.strip().lower().replace(" ", "-")
    if not _CATEGORY_RE.match(cat):
        return error_result(
            f"invalid category {category!r}; must match {_CATEGORY_RE.pattern}"
        )

    _, wiki_bootstrapped = _ensure_wiki()
    registry_added = _ensure_registry()
    profile = _upsert_profile_category(cat, value, why)
    changelog = _append_changelog(cat, value, why)

    ctx.events.append(
        "confirm_preference",
        session_id=ctx.session_id,
        args={"category": cat, "value": value[:200]},
        result=str(profile),
    )
    update_checkpoint(
        ctx,
        last_action="note_preference",
        focus_summary=f"Recorded preference: {cat}",
    )

    return success_result(
        category=cat,
        wiki_dir=str(_WIKI_DIR),
        profile_path=str(profile),
        changelog_path=str(changelog),
        wiki_bootstrapped=wiki_bootstrapped,
        registry_added=registry_added,
    )


HANDLERS = {
    "kit_note_preference": kit_note_preference,
}
