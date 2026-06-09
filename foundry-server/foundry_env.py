#!/usr/bin/env python3
"""
foundry_env.py — shared capability scanner for the env-adaptive cascade (v0.4).

ONE stdlib-only module imported by the installer, the MCP server, the standalone
refresh script, and the foundry_capabilities tool. It:

  * probes a fixed set of CLI binaries with a hard 2s-per-binary timeout
    (presence + path + version only — NEVER auth state, NEVER secrets);
  * computes an environment tier (0 native-copilot / 1 copilot-cli / 2 external
    AI CLIs) from the probe results;
  * builds a schema-v1 capabilities manifest (presence-only, with an explicit
    disclaimer that presence != reachability/auth);
  * writes the manifest atomically (tmp in the same dir + os.replace), so a
    reader never sees a partial file;
  * reads the manifest back, quarantining a corrupt file and degrading to a
    safe default rather than ever raising.

Design: docs/plans/2026-06-06-env-adaptive-cascade-design.md (C1 / §3 / §4 / §5).
Constraints: R8 (Python 3.10+, stdlib only — no third-party imports anywhere),
R14 (manifest is a presence hint, never a routing authority, never secrets).

The module is import-safe and side-effect-free at import time; all filesystem
work happens inside the explicit IO functions.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Manifest schema version. Bump only on a breaking shape change; readers that
# see an unknown version treat the manifest like a corrupt one (safe default).
SCHEMA_VERSION = 1

# Foundry version stamped into the manifest. Kept in sync with foundry_server's
# VERSION at release (WP-9 bumps both sites to "0.4.0").
FOUNDRY_VERSION = "0.5.0"

# Hard per-binary probe bound (seconds). Naïve sequential 5s probes could stall
# first start; 2s keeps worst-case scan small (design §0 finding 5, §7).
PROBE_TIMEOUT_S = 2

# Presence-only disclaimer baked into every manifest (R14).
DISCLAIMER = "presence-detected, not a reachability/auth guarantee"

# Default binaries probed. `code` = VS Code CLI; `copilot` = GitHub Copilot CLI;
# `codex` / `gemini` / `agy` = external AI CLIs (gemini retires 2026-06-18 — agy
# is its successor; both probed so no schema change is needed at cutover);
# `claude` = optional bridge; `git` = environment sanity.
DEFAULT_PROBE_TARGETS: tuple[str, ...] = (
    "code",
    "copilot",
    "codex",
    "gemini",
    "agy",
    "claude",
    "git",
)

# External AI CLIs whose presence unlocks Tier 2 (cross-CLI challenge). A single
# one is enough — the Tier-2 floor degrades cross-CLI to cross-model otherwise.
_EXTERNAL_AI_CLIS: tuple[str, ...] = ("codex", "gemini", "agy")


# ---------------------------------------------------------------------------
# DEFAULT_SAFE_MANIFEST — the conservative fallback (tier 0, "scanning").
#
# Returned whenever the real manifest is missing, corrupt, or a scan is still in
# flight. Over-conservative routing (always floor) is the worst case — never a
# dead call (design §5 E1/E2/E11). Built fresh each call so callers never share
# or mutate a module-level dict.
# ---------------------------------------------------------------------------

def DEFAULT_SAFE_MANIFEST() -> dict[str, Any]:
    """Return a fresh tier-0 safe-default manifest (status: scanning)."""
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": _now_iso(),
        "source": "safe-default",
        "foundry_version": FOUNDRY_VERSION,
        "disclaimer": DISCLAIMER,
        "status": "scanning",
        "safe_default": True,
        "tools": {
            name: _absent_tool_entry(name)
            for name in DEFAULT_PROBE_TARGETS
        },
        "capabilities": {
            "external_ai_clis": False,
            "copilot_cli_dispatch": False,
            "native_subagents_assumed": True,
        },
        "tier": 0,
        "tier_label": _tier_label(0),
    }


def _now_iso() -> str:
    """UTC, second precision, trailing Z — ISO-8601 (matches foundry_server)."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _absent_tool_entry(name: str) -> dict[str, Any]:
    """A tool entry for a binary that is absent / not yet probed."""
    entry: dict[str, Any] = {"available": False, "path": None, "version": None}
    if name == "claude":
        # The optional Claude bridge tracks a second flag; presence != enabled.
        entry["bridge_enabled"] = False
    return entry


# ---------------------------------------------------------------------------
# Probing
# ---------------------------------------------------------------------------

def probe_binary(name: str, *, timeout: int = PROBE_TIMEOUT_S) -> dict[str, Any]:
    """Probe one binary by bare name. Bounded, never raises.

    shutil.which resolves the path; a bounded `<name> --version` confirms it is
    executable. `shell=False` (list argv) — no shell interpolation. On absence,
    timeout, or any error, returns an available:False entry with an `error` tag
    where useful. NEVER captures or returns auth state or secrets (R14).
    """
    entry = _absent_tool_entry(name)
    try:
        path = shutil.which(name)
    except Exception as exc:  # extremely defensive — which() should not raise
        entry["error"] = f"which-failed: {exc}"
        return entry
    if not path:
        return entry
    entry["path"] = path
    try:
        result = subprocess.run(
            [name, "--version"],
            capture_output=True,
            text=True,
            timeout=timeout,
            shell=False,
        )
    except subprocess.TimeoutExpired:
        entry["available"] = False
        entry["error"] = "timeout"
        return entry
    except Exception as exc:
        entry["available"] = False
        entry["error"] = f"probe-failed: {exc}"
        return entry
    # First line only, length-capped — a version string, not arbitrary output.
    raw = (result.stdout or result.stderr or "").strip()
    version = raw.split("\n", 1)[0][:120] if raw else None
    entry["available"] = result.returncode == 0
    entry["version"] = version if entry["available"] else None
    return entry


def probe_all(
    targets: tuple[str, ...] | list[str] = DEFAULT_PROBE_TARGETS,
    *,
    timeout: int = PROBE_TIMEOUT_S,
) -> dict[str, dict[str, Any]]:
    """Probe every target binary. Returns {name: tool_entry}. Never raises."""
    return {name: probe_binary(name, timeout=timeout) for name in targets}


# ---------------------------------------------------------------------------
# Tier computation
# ---------------------------------------------------------------------------

def _available(tools: dict[str, dict[str, Any]], name: str) -> bool:
    entry = tools.get(name) or {}
    return bool(entry.get("available"))


def compute_tier(tools: dict[str, dict[str, Any]]) -> int:
    """Compute the environment tier from probe results.

      * Tier 2 — at least one external AI CLI (codex / gemini / agy) present:
        genuine cross-CLI challenge is available.
      * Tier 1 — no external AI CLI, but the Copilot CLI is present
        (copilot-CLI dispatch path; treated identically to Tier 0 in v0.4 —
        the tier label is informational/observability only, design §4).
      * Tier 0 — none of the above: native VS Code subagents on the Copilot
        catalog are the floor.
    """
    if any(_available(tools, cli) for cli in _EXTERNAL_AI_CLIS):
        return 2
    if _available(tools, "copilot"):
        return 1
    return 0


def _tier_label(tier: int) -> str:
    return {
        0: "tier-0-native-copilot",
        1: "tier-1-copilot-cli",
        2: "tier-2-external-clis",
    }.get(tier, "tier-0-native-copilot")


# ---------------------------------------------------------------------------
# Manifest construction
# ---------------------------------------------------------------------------

def build_manifest(
    tools: dict[str, dict[str, Any]] | None = None,
    *,
    source: str = "server-first-start",
    targets: tuple[str, ...] | list[str] = DEFAULT_PROBE_TARGETS,
) -> dict[str, Any]:
    """Build a schema-v1 manifest from probe results (probing if not supplied).

    `source` is one of installer | server-first-start | manual-refresh. The
    manifest is presence-only: it records availability/path/version and a small
    capabilities summary, NEVER secrets or auth state (R14).
    """
    if tools is None:
        tools = probe_all(targets)
    tier = compute_tier(tools)
    capabilities = {
        "external_ai_clis": any(
            _available(tools, cli) for cli in _EXTERNAL_AI_CLIS
        ),
        "copilot_cli_dispatch": _available(tools, "copilot"),
        "native_subagents_assumed": True,
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": _now_iso(),
        "source": source,
        "foundry_version": FOUNDRY_VERSION,
        "disclaimer": DISCLAIMER,
        "tools": tools,
        "capabilities": capabilities,
        "tier": tier,
        "tier_label": _tier_label(tier),
    }


# ---------------------------------------------------------------------------
# Manifest IO
# ---------------------------------------------------------------------------

def manifest_path(foundry_home: Path | str) -> Path:
    """Resolve the capabilities.json path under a foundry home directory."""
    return Path(foundry_home) / "capabilities.json"


def write_manifest_atomic(
    manifest: dict[str, Any], foundry_home: Path | str
) -> dict[str, Any]:
    """Atomically write the manifest to <foundry_home>/capabilities.json.

    Writes a temp file in the SAME directory (so os.replace is an atomic rename
    on POSIX and on NTFS same-volume), fsyncs it, then renames over the target.
    A reader therefore never observes a partially-written file (design §5 E3).

    On an unwritable directory, does NOT raise: logs to stderr, stamps the
    in-memory manifest with persisted: False, and returns it so the caller can
    run with a session-only manifest (design §5 E4).
    """
    target = manifest_path(foundry_home)
    payload = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(
            f".{target.name}.tmp.{os.getpid()}."
            f"{int(datetime.now(timezone.utc).timestamp() * 1e6)}"
        )
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(str(tmp), str(target))
        result = dict(manifest)
        result["persisted"] = True
        return result
    except OSError as exc:
        # Best-effort cleanup of a stranded tmp, then degrade in-memory.
        try:
            if "tmp" in dir() and Path(tmp).exists():  # type: ignore[possibly-undefined]
                Path(tmp).unlink()  # type: ignore[possibly-undefined]
        except OSError:
            pass
        import sys
        sys.stderr.write(
            f"[foundry-env] manifest write failed ({target}): {exc}; "
            f"using in-memory manifest for this session\n"
        )
        result = dict(manifest)
        result["persisted"] = False
        return result


def read_manifest(foundry_home: Path | str) -> dict[str, Any]:
    """Read capabilities.json, degrading safely. NEVER raises.

      * Missing file        -> DEFAULT_SAFE_MANIFEST().
      * Corrupt / bad schema -> quarantine-rename the file to
        capabilities.json.corrupt-<ts> and return DEFAULT_SAFE_MANIFEST()
        (design §5 E2). Quarantine failure is swallowed; the safe default is
        still returned.
    """
    target = manifest_path(foundry_home)
    if not target.is_file():
        return DEFAULT_SAFE_MANIFEST()
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        _quarantine(target)
        return DEFAULT_SAFE_MANIFEST()
    if not isinstance(data, dict) or data.get("schema_version") != SCHEMA_VERSION:
        _quarantine(target)
        return DEFAULT_SAFE_MANIFEST()
    return data


def _quarantine(target: Path) -> None:
    """Rename a corrupt manifest aside. Best-effort; never raises."""
    try:
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        target.replace(target.with_name(f"{target.name}.corrupt-{ts}"))
    except OSError:
        pass


# ---------------------------------------------------------------------------
# Convenience: probe + build + write in one call (installer / refresh use this).
# ---------------------------------------------------------------------------

def scan_and_write(
    foundry_home: Path | str,
    *,
    source: str = "server-first-start",
    targets: tuple[str, ...] | list[str] = DEFAULT_PROBE_TARGETS,
) -> dict[str, Any]:
    """Probe, build a manifest, and write it atomically. Returns the manifest
    (with a `persisted` flag). Never raises on IO failure (degrades in-memory).
    """
    manifest = build_manifest(source=source, targets=targets)
    return write_manifest_atomic(manifest, foundry_home)
