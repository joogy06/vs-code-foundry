#!/usr/bin/env python3
"""
refresh_capabilities.py — standalone manual capability refresh (v0.4, C3).

The explicit-refresh affordance for the env-adaptive cascade. Scan cadence is
first-run-only (no TTL, no auto-rescan, design §0); this script is the ONLY way
a user (or a persona via runInTerminal) re-probes the environment and rewrites
the capabilities manifest after the machine changes (a CLI installed/removed, an
auth refreshed). It:

  * reads the OLD manifest (safe default if missing/corrupt);
  * re-probes via foundry_env.probe_all();
  * rebuilds + atomically rewrites the manifest (source="manual-refresh");
  * prints the old->new tier delta and per-binary availability changes
    (ALWAYS prints, even when nothing changed — confirmation, not silence).

Deployed beside foundry_server.py at <home>/server/. Typical invocation:

    python3 ~/.vs-code-foundry/server/refresh_capabilities.py

Constraints: R8 (Python 3.10+, stdlib only). Synchronous by design (<5s, §7) —
unlike the server's first-start scan, the user is waiting on this one.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# foundry_env ships beside this script. Import directly; fall back to a path
# insert if invoked from an unusual working directory.
try:
    import foundry_env
except ImportError:  # pragma: no cover - defensive path-insert fallback
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import foundry_env


def _default_home() -> Path:
    """Resolve the foundry home the same way the server does ($FOUNDRY_HOME)."""
    import os
    if env := os.environ.get("FOUNDRY_HOME"):
        return Path(env).resolve()
    return Path.home() / ".vs-code-foundry"


def _availability(manifest: dict) -> dict[str, bool]:
    """Map {binary: available} from a manifest's tools block."""
    return {
        name: bool((entry or {}).get("available"))
        for name, entry in (manifest.get("tools") or {}).items()
    }


def refresh(foundry_home: Path) -> dict:
    """Re-probe + atomically rewrite the manifest; return the new manifest.

    Reads the old manifest first (for the delta), then scans and writes the new
    one. Never raises on IO failure — foundry_env.scan_and_write degrades to an
    in-memory manifest with persisted: False.
    """
    old = foundry_env.read_manifest(foundry_home)
    new = foundry_env.scan_and_write(foundry_home, source="manual-refresh")
    _print_delta(old, new)
    return new


def _print_delta(old: dict, new: dict) -> None:
    """Print the old->new tier delta + per-binary availability changes.

    Always prints a tier line (even when unchanged). Per-binary lines are only
    printed for binaries whose availability flipped; an explicit "no changes"
    line is printed when nothing flipped.
    """
    old_tier, new_tier = old.get("tier"), new.get("tier")
    if old_tier == new_tier:
        print(f"tier: {new_tier} ({new.get('tier_label')}) — unchanged")
    else:
        print(
            f"tier: {old_tier} ({old.get('tier_label')}) -> "
            f"{new_tier} ({new.get('tier_label')})"
        )

    old_av, new_av = _availability(old), _availability(new)
    changed = False
    for name in sorted(set(old_av) | set(new_av)):
        before, after = old_av.get(name, False), new_av.get(name, False)
        if before != after:
            changed = True
            arrow = "+ now available" if after else "- now unavailable"
            print(f"  {name}: {arrow}")
    if not changed:
        print("  binaries: no availability changes")

    if new.get("persisted") is False:
        print(
            "WARNING: manifest could not be persisted (unwritable home?); "
            "this refresh is in-memory only.",
            file=sys.stderr,
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Re-probe the environment and rewrite the foundry "
        "capabilities manifest (manual refresh; first-run-only cadence "
        "otherwise)."
    )
    parser.add_argument(
        "--foundry-home",
        default=None,
        help="Foundry home dir (default: $FOUNDRY_HOME or ~/.vs-code-foundry)",
    )
    args = parser.parse_args(argv)
    home = Path(args.foundry_home).resolve() if args.foundry_home else _default_home()
    refresh(home)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
