#!/usr/bin/env python3
"""
VS Code Foundry installer.

Cross-platform: invokes the same logic from `install-foundry.sh` (POSIX) and
`install-foundry.ps1` (Windows). Installs to user-chosen paths; NEVER touches
~/.claude/.

Since v0.3.0 (2026-05-18 personal-os merge): installs BOTH foundry-server and
personal-os-server by default. Fail-fasts on legacy ~/.vs-code-personal-os/.

Usage:
    python3 install-foundry.py                       # interactive
    python3 install-foundry.py --yes                 # accept all defaults
    python3 install-foundry.py --prefix /custom/path # override Foundry home
    python3 install-foundry.py --workspace /path/to/repo  # install to specific workspace
    python3 install-foundry.py --enable-claude-bridge    # opt in to Claude bridge
    python3 install-foundry.py --skip-smoke              # don't run post-install smoke test
    python3 install-foundry.py --no-personal-os          # opt OUT of personal-os subsystem
    python3 install-foundry.py --migrate-legacy          # auto-move ~/.vs-code-personal-os/ -> personal-os/
    python3 install-foundry.py --agent-scope workspace   # commit personas to <ws>/.github/agents/ (opt-in)
    python3 install-foundry.py --no-workspace-agents     # alias: --agent-scope global (no workspace agents)
"""

import argparse
import atexit
import hashlib
import json
import locale
import os
import platform
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from datetime import datetime, timezone

SCRIPT_DIR = Path(__file__).resolve().parent
SOURCE_ROOT = SCRIPT_DIR.parent  # vs-code-foundry/

DEFAULT_FOUNDRY_HOME = Path.home() / ".vs-code-foundry"


def _import_foundry_env():
    """Import foundry_env from the repo checkout's foundry-server/ dir.

    The installer builds the capabilities manifest with the SAME scanner module
    the server uses (one schema, one source of truth — design §3 C4). R8: the
    module is stdlib-only, so importing it adds no dependency.
    """
    fs_dir = str(SOURCE_ROOT / "foundry-server")
    if fs_dir not in sys.path:
        sys.path.insert(0, fs_dir)
    import foundry_env  # noqa: E402
    return foundry_env

# Fallback README dropped into <workspace>/.github/skills/ by
# install_workspace_skills_scaffold(). Used if templates/.github/skills/README.md
# is missing from the source tree (defensive — the template is shipped).
WORKSPACE_SKILLS_README_TEMPLATE = """# Workspace Agent Skills

Drop project-specific `SKILL.md` files here. Microsoft Visual Studio Copilot
(Insiders, 2026-05-13+) and GitHub Copilot CLI auto-discover skills from this
path. The agentskills.io specification is the canonical format.

## Layout

    .github/skills/
      my-skill-name/
        SKILL.md           # the skill definition (frontmatter + body)
        templates/         # optional supporting files
        examples/          # optional supporting files
      another-skill/
        SKILL.md

## What goes here vs. elsewhere

- `.github/skills/` (this directory) — **workspace-level skills** scoped to
  this project. Auto-discovered by MS Copilot per the agentskills.io spec.
- `.github/agents/` (sibling) — **personas / agents**, e.g., `@foundry`,
  `@forge`, `@bob`, `@alf`, `@pa`. Different layer; agents orchestrate work
  and may invoke skills.
- `~/.copilot/skills/` — **global skills** available across all workspaces.
  Foundry's `vs-code-copilot-foundry` family installs here.
- `~/.claude/skills/` — Claude Code's global skills; also auto-read by VS
  Copilot Insiders per the MS announcement.

## See also

- https://devblogs.microsoft.com/visualstudio/agent-skills-in-visual-studio/
- https://agentskills.io/specification
- https://github.com/github/awesome-copilot — curated community skills
"""


def banner(msg: str):
    print("=" * 60)
    print(msg)
    print("=" * 60)


def info(msg: str):
    print(f"  -> {msg}")


def warn(msg: str):
    print(f"  ! {msg}", file=sys.stderr)


def err(msg: str):
    print(f"  ERROR: {msg}", file=sys.stderr)


# ===========================================================================
# Install logging (diagnostic) — tee the console to a durable UTF-8 log file.
#
# Every console line (banner/info/warn/err/print, prompt echoes, captured
# subprocess summaries, tracebacks) is mirrored into
#   <foundry_home>/logs/install-<UTC-timestamp>.log
# plus a structured ENVIRONMENT block and a per-location AGENT-DISCOVERY
# snapshot that are written to the file ONLY (never the console). Purpose: when
# a user reports "duplicate agents" or a smoke failure, the log shows exactly
# what the environment looked like (incl. the cp1252-vs-UTF-8 encoding seam that
# mojibakes em-dashes) and what each Copilot-scanned directory held before and
# after the reconcile.
#
# R8: stdlib only. R2: the ~/.claude/agents/ snapshot is METADATA-ONLY (name +
# size + mtime via os.stat) — never an open()/content read/hash. The log file is
# UTF-8 with errors='backslashreplace' so cp1252 / mojibake bytes are preserved
# legibly, and every sink write is best-effort so a logging failure can never
# break the install.
# ===========================================================================


class _LogSink:
    """A write target shared by the stdout + stderr tees.

    Buffers in memory until a file is attached, so the earliest banner/prompt
    lines (emitted before the foundry home is known) are not lost — they flush
    to the file the moment attach_file() runs.
    """

    def __init__(self):
        self._buf: list[str] = []
        self._fh = None

    def write(self, data: str) -> None:
        if self._fh is not None:
            try:
                self._fh.write(data)
            except Exception:
                pass
        else:
            self._buf.append(data)

    def flush(self) -> None:
        if self._fh is not None:
            try:
                self._fh.flush()
            except Exception:
                pass

    def attach_file(self, fh) -> None:
        self._fh = fh
        if self._buf:
            try:
                fh.write("".join(self._buf))
                fh.flush()
            except Exception:
                pass
            self._buf = []

    def close(self) -> None:
        if self._fh is not None:
            try:
                self._fh.flush()
                self._fh.close()
            except Exception:
                pass
            self._fh = None


class _Tee:
    """Wrap a real stream (stdout/stderr) so every write also reaches a shared
    _LogSink. Best-effort: a sink failure never breaks console output."""

    def __init__(self, base, sink: _LogSink):
        self._base = base
        self._sink = sink

    def write(self, data):
        n = self._base.write(data)
        self._sink.write(data)
        return n

    def flush(self):
        self._base.flush()
        self._sink.flush()

    def isatty(self):
        try:
            return self._base.isatty()
        except Exception:
            return False

    def __getattr__(self, name):
        return getattr(self._base, name)


_LOG_SINK: _LogSink | None = None
_LOG_PATH: Path | None = None
_ORIG_STDOUT_ENCODING: str | None = None


def _install_tees() -> None:
    """Replace sys.stdout/stderr with tees feeding a shared in-memory sink.

    Called at the very top of main() so even the first banner is captured. The
    sink buffers until init_install_log() attaches a file.
    """
    global _LOG_SINK, _ORIG_STDOUT_ENCODING
    if _LOG_SINK is not None:
        return
    _ORIG_STDOUT_ENCODING = getattr(sys.stdout, "encoding", None)
    _LOG_SINK = _LogSink()
    sys.stdout = _Tee(sys.stdout, _LOG_SINK)
    sys.stderr = _Tee(sys.stderr, _LOG_SINK)


def log_only(msg: str = "") -> None:
    """Write a line to the log file ONLY (not the console)."""
    if _LOG_SINK is not None:
        _LOG_SINK.write(msg + "\n")


def init_install_log(foundry_home: Path, args) -> Path | None:
    """Open <foundry_home>/logs/install-<ts>.log, attach it to the sink, flush
    the buffered preamble, and write the ENVIRONMENT block.

    Falls back to the system temp dir if the foundry home is not writable.
    Returns the log path (or None on total failure). Best-effort — never raises
    into the install flow.
    """
    global _LOG_PATH
    if _LOG_SINK is None:
        return None
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    fname = f"install-{ts}.log"
    candidates: list[Path] = []
    try:
        candidates.append(foundry_home / "logs" / fname)
    except Exception:
        pass
    candidates.append(Path(tempfile.gettempdir()) / "vs-code-foundry" / fname)
    fh = None
    for cand in candidates:
        try:
            cand.parent.mkdir(parents=True, exist_ok=True)
            # buffering=1 → line-buffered: each '\n' flushes, so a mid-install
            # crash still leaves a complete-up-to-the-failure log on disk.
            fh = open(cand, "w", encoding="utf-8", errors="backslashreplace",
                      buffering=1)
            _LOG_PATH = cand
            break
        except OSError:
            continue
    if fh is None:
        return None
    _LOG_SINK.attach_file(fh)
    atexit.register(close_install_log)
    _write_environment_block(foundry_home, args)
    return _LOG_PATH


def close_install_log() -> None:
    """Flush + close the log file (idempotent). Registered via atexit so every
    exit path — normal return, sys.exit(4) on smoke fail, Ctrl-C — is covered."""
    if _LOG_SINK is not None:
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        log_only("")
        log_only(f"[install log closed {stamp}]")
        _LOG_SINK.close()


def _write_environment_block(foundry_home: Path, args) -> None:
    """Record platform / encoding / interpreter / resolved args into the log
    (file-only). The encoding fields are load-bearing: a cp1252-vs-UTF-8
    mismatch is the root of the Windows mojibake the personal-os smoke
    assertion trips over."""
    def line(k, v):
        log_only(f"  {k:<26} {v}")
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    log_only("=" * 60)
    log_only(f"ENVIRONMENT  (recorded {stamp})")
    log_only("=" * 60)
    line("reconcile version", RECONCILE_VERSION)
    line("platform", platform.platform())
    line("python", sys.version.replace("\n", " "))
    line("sys.executable", sys.executable)
    line("os.name", os.name)
    line("cwd", _safe(lambda: Path.cwd()))
    line("script dir", SCRIPT_DIR)
    line("source root", SOURCE_ROOT)
    line("home (Path.home)", _safe(lambda: Path.home()))
    line("env HOME", os.environ.get("HOME", "(unset)"))
    line("env USERPROFILE", os.environ.get("USERPROFILE", "(unset)"))
    log_only("  -- encoding (mojibake diagnosis) --")
    line("stdout.encoding (orig)", _ORIG_STDOUT_ENCODING)
    line("getdefaultencoding", sys.getdefaultencoding())
    line("filesystemencoding", sys.getfilesystemencoding())
    line("locale.preferred", _safe(lambda: locale.getpreferredencoding(False)))
    line("env PYTHONIOENCODING", os.environ.get("PYTHONIOENCODING", "(unset)"))
    line("env PYTHONUTF8", os.environ.get("PYTHONUTF8", "(unset)"))
    line("env PYTHONLEGACYWINDOWSSTDIO",
         os.environ.get("PYTHONLEGACYWINDOWSSTDIO", "(unset)"))
    line("env LANG", os.environ.get("LANG", "(unset)"))
    line("env LC_ALL", os.environ.get("LC_ALL", "(unset)"))
    log_only("  -- resolved options --")
    line("foundry_home", foundry_home)
    try:
        for k, v in sorted(vars(args).items()):
            line(f"arg.{k}", v)
    except Exception:
        pass
    log_only("")


def _safe(fn):
    """Call fn(), returning its value or a '(error: …)' string — so the env
    block never raises while probing a flaky attribute."""
    try:
        return fn()
    except Exception as e:  # pragma: no cover - defensive
        return f"(error: {e})"


def _snapshot_agent_dir(root: Path, metadata_only: bool) -> list[str]:
    """Describe the *.agent.md / *.md files in `root`.

    metadata_only=True (the ~/.claude/agents/ R2 boundary): name + size + mtime
    via os.stat ONLY — never reads or hashes content. Foundry-managed roots get
    a short content sha256 so identical-vs-edited copies are distinguishable.
    """
    try:
        if not root.exists():
            return [f"    (absent)"]
    except OSError as e:
        return [f"    (stat error: {e})"]
    seen: set[str] = set()
    files: list[Path] = []
    for pat in ("*.agent.md", "*.md"):
        try:
            for p in sorted(root.glob(pat)):
                if p.name not in seen and p.is_file():
                    seen.add(p.name)
                    files.append(p)
        except OSError:
            continue
    if not files:
        return [f"    (empty)"]
    out: list[str] = []
    for p in files:
        try:
            st = p.stat()
            size = st.st_size
            mtime = datetime.fromtimestamp(
                st.st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        except OSError:
            out.append(f"    {p.name:<24} (stat failed)")
            continue
        if metadata_only:
            out.append(f"    {p.name:<24} {size:>7}b  {mtime}  [metadata-only]")
        else:
            digest = _sha256_file(p)
            short = digest[:12] if digest else "????????????"
            out.append(f"    {p.name:<24} {size:>7}b  {mtime}  sha256:{short}")
    return out


def _cwd_ancestors_with_agents(max_up: int = 5) -> list[Path]:
    """Walk up from cwd (incl. cwd) up to max_up parents, returning every
    `.github/agents` dir found. Catches the stale workspace persona dir Copilot
    scans when the repo is open even though the workspace install was DECLINED
    (the decline-path blind spot behind the 'duplicate agents' report)."""
    out: list[Path] = []
    try:
        cur = Path.cwd().resolve()
    except OSError:
        return out
    for _ in range(max_up + 1):
        cand = cur / ".github" / "agents"
        try:
            if cand.is_dir():
                out.append(cand)
        except OSError:
            pass
        if cur.parent == cur:
            break
        cur = cur.parent
    return out


def log_agent_discovery_snapshot(label: str, foundry_home: Path,
                                 workspace: Path | None) -> None:
    """Log the contents of EVERY agent-discovery location (file-only).

    This is the core diagnostic for the 'duplicate agents' class of report: it
    shows exactly which directories Copilot would scan and what each holds, so a
    duplication source (stale workspace dir, ~/.claude collision, bookkeeping
    double-scan) is visible at a glance. R2: ~/.claude/agents/ is snapshotted
    METADATA-ONLY (no content read).
    """
    if _LOG_SINK is None:
        return
    home = _safe(lambda: Path.home())
    log_only("=" * 60)
    log_only(f"AGENT DISCOVERY SNAPSHOT — {label}")
    log_only("=" * 60)
    locs: list[tuple[str, Path, bool]] = []
    if isinstance(home, Path):
        locs.append(("~/.copilot/agents (Copilot global)",
                     home / ".copilot" / "agents", False))
        locs.append(("<foundry_home>/agents (bookkeeping)",
                     foundry_home / "agents", False))
        locs.append(("~/.claude/agents (R2 metadata-only)",
                     home / ".claude" / "agents", True))
    if workspace is not None:
        locs.append(("<chosen ws>/.github/agents",
                     workspace / ".github" / "agents", False))
    seen_keys: set[str] = set()
    for _, root, _m in locs:
        try:
            seen_keys.add(str(root.resolve()))
        except OSError:
            pass
    for anc in _cwd_ancestors_with_agents():
        try:
            key = str(anc.resolve())
        except OSError:
            continue
        if key not in seen_keys:
            seen_keys.add(key)
            locs.append(("<cwd ancestor> .github/agents (decline-path check)",
                         anc, False))
    for name, root, meta in locs:
        log_only(f"  [{name}]")
        log_only(f"    path: {root}")
        for ln in _snapshot_agent_dir(root, meta):
            log_only(ln)
    log_only("")


# ===========================================================================
# agent_reconcile — safe dedup + cleanup-on-run for persona deployments
# (design 2026-06-08-installer-agent-reconcile-design.md, §3-§5; v0.5.1)
#
# Load-bearing safety section. The installer DELETES files here, so every
# delete is fail-closed: a file is removed ONLY if it can be PROVEN to be an
# unmodified foundry-shipped persona (by content hash), in a foundry-managed
# directory, that is a plain file, never under ~/.claude/. Any uncertainty or
# error -> PRESERVE + warn. Deploy-before-delete: a crash leaves duplicates,
# never missing personas. Stdlib only (R8: hashlib/os/stat/shutil/pathlib/json).
# ===========================================================================

# The marker an HTML comment carries in every foundry-managed persona body
# (inserted by WP-0 after the frontmatter close — invisible in Copilot
# rendering, does not perturb the tripwire-gated frontmatter, does NOT match
# foundry_(codex|gemini)). A delete candidate MUST bear this marker (§3.A #5).
FOUNDRY_SENTINEL = ("<!-- vs-code-foundry-persona: managed by "
                    "install-foundry.py; do not hand-edit in "
                    "~/.copilot/agents -->")

# Known foundry persona names (basename = "<persona>.agent.md"). Used by the
# ownership guard (§3.A #4). A basename outside this set is never a delete
# candidate.
KNOWN_PERSONA_NAMES = frozenset({
    "foundry", "forge", "bob", "alf", "pa", "kit",
    "challenger", "analyst", "proposer", "steelman",
})

# KNOWN_PERSONA_HASHES — SHA-256 of the EXACT bytes foundry shipped for each
# persona across prior releases (computed at build time from
# `git show <rev>:agents/<p>.agent.md` over v0.3.x tags + v0.4.0(b266b9f) +
# v0.5.0(2dc8d5b)) PLUS the current sentinel-bearing v0.5.1 bytes. This is what
# lets first-run migration (§3.C) safely clean the user's CURRENT (pre-sentinel)
# duplicates: a pre-existing file whose hash is in this table is provably an
# unmodified foundry persona. Anything else (edited / user-authored / unknown)
# is preserved for manual review, never auto-deleted. Personas absent in a rev
# were skipped by the generator (proposer/steelman >= v0.5.0; challenger/analyst
# >= v0.4.0; the 6 coordinators >= v0.3.x).
KNOWN_PERSONA_HASHES: dict[str, frozenset[str]] = {
    "foundry": frozenset({
        "7d9d10fccdf89ea6fbdb84f7f01b84814c69ac7b0880afb40ff7bf1f877e537e",  # v0.5.0
        "958123013fc585ab966f7cdfefca3f85f04793e575950e209855bc8803780411",  # v0.5.1-current
        "c49c7f43948037ea63c0c60f27deea2e1aebba94eca91032e8bb693a3dba7850",  # v0.3.0, v0.3.1, v0.3.2, v0.3.3
        "d0e60fa4eae4668e99a84307ae7835d3e12b36f84f61657df3a7cbc2d8a64c8a",  # v0.4.0
    }),
    "forge": frozenset({
        "96e93e46519bd8d654da5c7b1c63ee7ae1bc52e37f3260dc68dd969adc8bfc78",  # v0.5.0
        "c4c05f0d18446f28ade460c4dedd44c974dc860c311aa0a760f68696729b762d",  # v0.3.0, v0.3.1, v0.3.2, v0.3.3
        "c754beca3b59bb69a7ec3b3eb5ebf2f95ff699a5377b5a89d3a76595d0e35e49",  # v0.4.0
        "e0f3de03a8657b7c9a701ebf641f408ac9d73cdb2f9a6ffcf37b8a693544653a",  # v0.5.1-current
    }),
    "bob": frozenset({
        "303982bef9a921b9278105018070c6c5cc766b8d62272a9afd6f36456fcc23f5",  # v0.3.0, v0.3.1, v0.3.2, v0.3.3
        "4d8e04e6c0644e6057f75319654ac7413d52a33001d59d37ce0d284fa90d9d44",  # v0.5.1-current
        "9b85f5e7fa0ae8a08b4599bda1607130398ace1fda94f90b451769d9a3c1d699",  # v0.5.0
        "dc06327b21cc67eee586250a0ff0409902f47caf5b2642f8f6ec5ea772f4203f",  # v0.4.0
    }),
    "alf": frozenset({
        "4f96cdd4c2b9451cc4854410668e42fbf04dc2b6ed4d09e09b15444e73870c67",  # v0.4.0
        "51c5c5cd707eb467ce6e35c50d4662bc7b03e98fb38ff1c18d1bfae48e6998c6",  # v0.5.1-current
        "81889903684aeeb749c97960aaa74f8003d667c44737b6dd282bbf4f29d5a8dc",  # v0.3.0, v0.3.1, v0.3.2, v0.3.3
        "f760852e5b942c6eb0c3cf0f9c89e3945022701693cc07b5662570dcf8b4abe6",  # v0.5.0
    }),
    "pa": frozenset({
        "0426f509df58253619c25b5751e0af3a71278d209122e4c611ca5058104cef80",  # v0.5.1-current
        "14bd21f1ee630cbae6e4ee6dc0a339a3c8038ef73f0378db031a168834a319f1",  # v0.4.0, v0.5.0
        "7c78a9f04fc11dae36590a9fd4e1f74a97dbd480b5b160b24ab6f38ee2aeacc3",  # v0.3.0, v0.3.1, v0.3.2, v0.3.3
    }),
    "kit": frozenset({
        "24b9d83031f3955fb6729a3863c36056bef03a869318e0bd255a73931b4d1fd5",  # v0.4.0, v0.5.0
        "b10da498d8eb645d76f54c44976f53bc84d02d58a18ea9d4864319a9855b0b3c",  # v0.5.1-current
        "b6d548e7be2add77341340f3f6a0f48a82131cfcd36b762893c6991dac030bf7",  # v0.3.0, v0.3.1, v0.3.2, v0.3.3
    }),
    "challenger": frozenset({
        "25f7049265da2d52de5199a290db34ba5fe1606787897b9cec7a6b66326fd799",  # v0.5.1-current
        "e09c25e335392ba03074f6f3162c3a3de9a109c94e7338581ac1eb4cc9f9465a",  # v0.4.0
        "f3b082ca22534cfa1e844b5e4c7a6837ffc10f7f651c15189f33b8f3539852f9",  # v0.5.0
    }),
    "analyst": frozenset({
        "7a3cc274c1b00a5195e3d8687dd6bea8e82468a5b3abede1dd1bef7c991f7e0b",  # v0.4.0
        "9ee407eecc7185e5e2a788e594bc18e27e592ee3c6af77eca1e79e60366b8003",  # v0.5.1-current
        "c89ff67c7cc92057758024507762713eda1bb36774897c379af89d58af72d9c0",  # v0.5.0
    }),
    "proposer": frozenset({
        "56502487d01e7e7c8bcf9016ef6a55666d9b9a31fc54f5ff077c93d60fe3378f",  # v0.5.0
        "a811bc1518045657bdd74f3c1ad9a46f65dec7ea7302985c8ecd034f908790da",  # v0.5.1-current
    }),
    "steelman": frozenset({
        "634367cfc27fcdbbab80895d48abf3e8576716dfd1f2f3df9e973bef6e237e1c",  # v0.5.1-current
        "cebd698a7441993064161b0b14ae7fd43cf2cabb98b59648e3878f4fad07becd",  # v0.5.0
    }),
}

# Flat union of every known foundry persona hash (any release). Used by
# safe_write (§3.B #2) to decide whether an existing destination is a
# hash-known foundry file (overwrite in place) vs an unmanaged/user file
# (back up first).
_ALL_KNOWN_HASHES = frozenset().union(*KNOWN_PERSONA_HASHES.values())

MANIFEST_SCHEMA_VERSION = 1
MANIFEST_FILENAME = "installed-agents.json"
RECONCILE_VERSION = "0.5.1"

# read_manifest() tri-state sentinel (design §3.5 / Codex #6). A MISSING manifest
# (None) means a genuine first install → hash-only first-run migration may run.
# An INVALID manifest (corrupt/truncated/unknown-schema/wrong-shape) is a SAFETY
# event, NOT a first install: it is quarantined AND drives ZERO deletions this
# run (first-run migration is suppressed). Returning the SAME None for both would
# silently re-enable the destructive first-run path on a corrupt manifest — the
# latent bug this split closes. Use `is` identity checks against this sentinel.
MANIFEST_INVALID = object()

# root_kind values stored in the manifest. 'workspace' entries additionally
# carry the normalized absolute workspace path.
ROOT_KIND_GLOBAL = "global"
ROOT_KIND_BOOKKEEPING = "bookkeeping"
ROOT_KIND_WORKSPACE = "workspace"


def persona_name_for_basename(basename: str) -> str | None:
    """Return the foundry persona name for a basename, or None.

    Matches case-insensitively via os.path.normcase against the EXACT
    '<persona>.agent.md' shape. A case variant like 'Bob.Agent.MD' normalizes
    to the same key on Windows (normcase lowercases) but is only adopted if it
    is ALSO the recorded manifest entry — the unmanaged-case-variant guard
    lives in safe_delete_candidate (§3.A #4 / E7), not here.
    """
    nc = os.path.normcase(basename)
    for name in KNOWN_PERSONA_NAMES:
        if nc == os.path.normcase(f"{name}.agent.md"):
            return name
    return None


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str | None:
    """SHA-256 hex of a file's bytes, or None on any read error (fail-closed)."""
    try:
        return _sha256_bytes(path.read_bytes())
    except OSError:
        return None


def _has_reparse_point(path: Path) -> bool:
    """True if path is a Windows reparse point (junction / mount / some symlinks).

    Uses the FILE_ATTRIBUTE_REPARSE_POINT bit exposed in st_file_attributes
    (Windows only). On POSIX the attribute is absent -> returns False (symlinks
    are caught separately by is_symlink / S_ISLNK). Fail-closed: any stat error
    is treated by the CALLER as 'unsafe'.
    """
    try:
        st = os.lstat(path)
    except OSError:
        return False
    attrs = getattr(st, "st_file_attributes", 0)
    reparse = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return bool(attrs & reparse)


def _is_plain_regular_file(path: Path) -> bool:
    """True iff path is a regular file that is NOT a symlink or reparse point.

    Uses os.lstat (does NOT follow symlinks) + stat.S_ISREG, then rejects
    Windows reparse points. Any OSError -> False (fail-closed).
    """
    try:
        st = os.lstat(path)
    except OSError:
        return False
    if not stat.S_ISREG(st.st_mode):
        return False
    if path.is_symlink():
        return False
    if _has_reparse_point(path):
        return False
    return True


def _managed_root_is_safe(root: Path) -> bool:
    """True iff the managed root exists, is a real directory, and is NOT a
    symlink / junction / reparse point (check the ROOT, not just the leaf —
    design §3.A #2 / Codex moderate). Any OSError -> False (fail-closed).
    """
    try:
        if not root.exists():
            return False
        if root.is_symlink():
            return False
        if _has_reparse_point(root):
            return False
        st = os.lstat(root)
        return stat.S_ISDIR(st.st_mode)
    except OSError:
        return False


def _within_root(path: Path, root: Path) -> bool:
    """True iff `path` is contained directly in `root` (recomputed containment).

    Both are resolved WITHOUT following the leaf through a symlink target: we
    compare the parent dir's resolved form against the root's resolved form, and
    require path.name to be a single component. This prevents a traversal
    basename ('../../x') from escaping the managed root.
    """
    try:
        # Reject any basename that is not a single path component.
        if path.name in ("", ".", "..") or os.sep in path.name or (
                os.altsep and os.altsep in path.name):
            return False
        root_res = root.resolve()
        parent_res = path.parent.resolve()
        return parent_res == root_res
    except OSError:
        return False


def backup_dir_for(root_kind: str, foundry_home: Path,
                   workspace_path: Path | None, ts: str) -> Path:
    """Backup directory for a delete/overwrite, ALWAYS outside any managed root
    (design §3.A): ${FOUNDRY_HOME}/.foundry-backup/<ts>/<root_kind>/ for
    global+bookkeeping; <ws>/.foundry-backup/<ts>/workspace/ for workspace.
    """
    if root_kind == ROOT_KIND_WORKSPACE:
        if workspace_path is None:
            # Defensive: never anchor a workspace backup under a managed root.
            base = foundry_home / ".foundry-backup" / ts / "workspace"
        else:
            base = workspace_path / ".foundry-backup" / ts / "workspace"
    else:
        base = foundry_home / ".foundry-backup" / ts / root_kind
    return base


def _backup_file(src: Path, backup_dir: Path) -> Path | None:
    """Copy `src` into `backup_dir` (created if needed). Returns the backup path,
    or None on failure (caller decides whether that blocks the operation).
    """
    try:
        backup_dir.mkdir(parents=True, exist_ok=True)
        dest = backup_dir / src.name
        shutil.copy2(src, dest)
        return dest
    except OSError as e:
        warn(f"Could not back up {src} to {backup_dir}: {e}")
        return None


def manifest_path(foundry_home: Path) -> Path:
    return foundry_home / MANIFEST_FILENAME


def _quarantine_manifest(path: Path, reason: str) -> None:
    """Move a corrupt/unknown-schema manifest aside (fail-closed, §E2)."""
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dead = path.with_name(f"{path.name}.corrupt-{ts}")
    try:
        shutil.move(str(path), str(dead))
        warn(f"Manifest {path} {reason}; quarantined to {dead}. "
             f"Zero deletions this run (fail-closed); manifest will be rebuilt.")
    except OSError as e:
        warn(f"Manifest {path} {reason}; could not quarantine ({e}). "
             f"Zero deletions this run (fail-closed).")


def read_manifest(foundry_home: Path):
    """Read + validate installed-agents.json. Tri-state return (design §3.5):

      - VALID   → the manifest dict (normal upgrade path).
      - MISSING → ``None`` (no file on disk) → genuine first install; the caller
        MAY run hash-only first-run migration via KNOWN_PERSONA_HASHES.
      - INVALID → the ``MANIFEST_INVALID`` sentinel (corrupt / truncated /
        unknown-schema / wrong-shape). The file is QUARANTINED and the caller
        performs ZERO deletions this run — and CRUCIALLY does NOT run first-run
        migration (a corrupt manifest is not a clean first install). Use `is`
        identity to discriminate INVALID from a VALID dict / MISSING None.

    Fail-closed (§E1/§E2/§3.5): the historical bug returned the SAME None for
    both MISSING and INVALID, so a corrupt manifest silently re-enabled the
    hash-only first-run delete path. The sentinel closes that hole.
    """
    path = manifest_path(foundry_home)
    if not path.exists():
        return None  # MISSING — genuine first install.
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as e:
        # Present-but-unreadable is an uncertainty, NOT a clean first install →
        # treat as INVALID (zero deletions), never as MISSING.
        warn(f"Could not read manifest {path} ({e}); treating as INVALID "
             f"(fail-closed, zero deletions this run).")
        return MANIFEST_INVALID
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        _quarantine_manifest(path, "is corrupt/truncated (not valid JSON)")
        return MANIFEST_INVALID
    if not isinstance(data, dict):
        _quarantine_manifest(path, "is not a JSON object")
        return MANIFEST_INVALID
    if data.get("schema_version") != MANIFEST_SCHEMA_VERSION:
        _quarantine_manifest(
            path, f"has unknown schema_version {data.get('schema_version')!r}")
        return MANIFEST_INVALID
    entries = data.get("entries")
    if not isinstance(entries, list):
        _quarantine_manifest(path, "has a malformed 'entries' field")
        return MANIFEST_INVALID
    # Validate each entry shape; a single bad entry fails the whole manifest
    # closed (we will not partially trust it).
    for ent in entries:
        if not isinstance(ent, dict):
            _quarantine_manifest(path, "has a non-object entry")
            return MANIFEST_INVALID
        if ent.get("root_kind") not in (
                ROOT_KIND_GLOBAL, ROOT_KIND_BOOKKEEPING, ROOT_KIND_WORKSPACE):
            _quarantine_manifest(path, "has an entry with an unknown root_kind")
            return MANIFEST_INVALID
        if not isinstance(ent.get("basename"), str) or not ent["basename"]:
            _quarantine_manifest(path, "has an entry with a missing basename")
            return MANIFEST_INVALID
        if not isinstance(ent.get("sha256"), str) or len(ent["sha256"]) != 64:
            _quarantine_manifest(path, "has an entry with a malformed sha256")
            return MANIFEST_INVALID
        if ent["root_kind"] == ROOT_KIND_WORKSPACE and not isinstance(
                ent.get("workspace_path"), str):
            _quarantine_manifest(
                path, "has a workspace entry without a workspace_path")
            return MANIFEST_INVALID
    data.setdefault("cleanup_failed", [])
    return data


def write_manifest_atomic(foundry_home: Path, scope: str,
                          entries: list[dict],
                          cleanup_failed: list[str] | None = None) -> None:
    """Atomically write installed-agents.json (tmp + os.replace).

    `entries` are normalized dicts {root_kind, basename, persona, sha256
    [, workspace_path]}. Paths are NEVER stored — always recomputed from
    (root_kind[, workspace_path], basename) at read time.
    """
    foundry_home.mkdir(parents=True, exist_ok=True)
    manifest = {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "foundry_version": RECONCILE_VERSION,
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "agent_scope": scope,
        "entries": entries,
        "cleanup_failed": list(cleanup_failed or []),
    }
    path = manifest_path(foundry_home)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def safe_write(src: Path, dest: Path, root_kind: str, foundry_home: Path,
               workspace_path: Path | None, ts: str) -> str | None:
    """Atomic, ownership-aware deploy of `src` -> `dest` (design §3.B).

    Returns the sha256 hex of the bytes written (for the manifest entry), or
    None on failure.

      1. If `dest` is a symlink/reparse point -> refuse to follow; back it up,
         then replace with a regular file (never write THROUGH a symlink).
      2. If `dest` is a regular file but NOT a hash-known foundry file -> it is
         user/unmanaged -> back it up before overwriting (no silent clobber).
      3. Write atomically: dest.tmp then os.replace.
      4. Return sha256(bytes written).
    """
    try:
        src_bytes = src.read_bytes()
    except OSError as e:
        err(f"Cannot read source persona {src}: {e}")
        return None

    dest.parent.mkdir(parents=True, exist_ok=True)

    if dest.exists() or dest.is_symlink():
        is_symlinkish = dest.is_symlink() or _has_reparse_point(dest)
        if is_symlinkish:
            # §3.B #1 — never write through a symlink/reparse point.
            bdir = backup_dir_for(root_kind, foundry_home, workspace_path, ts)
            # A dangling symlink can't be copy2'd; best-effort backup, then
            # remove the link itself (NOT its target).
            if dest.exists():
                _backup_file(dest, bdir)
            try:
                dest.unlink()
                warn(f"{dest} was a symlink/reparse point — removed the link "
                     f"(not its target) and writing a regular file instead.")
            except OSError as e:
                err(f"Could not remove symlink at {dest} ({e}); skipping write.")
                return None
        elif _is_plain_regular_file(dest):
            # §3.B #2 — back up an unmanaged/hash-unknown destination first.
            current = _sha256_file(dest)
            if current is None or current not in _ALL_KNOWN_HASHES:
                bdir = backup_dir_for(root_kind, foundry_home, workspace_path, ts)
                bpath = _backup_file(dest, bdir)
                if bpath is not None:
                    warn(f"{dest} is an unmanaged/edited file — backed up to "
                         f"{bpath} before overwriting.")

    # §3.B #3 — atomic write.
    tmp = dest.with_name(dest.name + ".tmp")
    try:
        tmp.write_bytes(src_bytes)
        os.replace(tmp, dest)
    except OSError as e:
        err(f"Could not write {dest}: {e}")
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass
        return None
    return _sha256_bytes(src_bytes)


def safe_delete_candidate(path: Path, entry: dict, managed_root: Path,
                          foundry_home: Path,
                          workspace_path: Path | None,
                          ts: str) -> tuple[str, str]:
    """Decide whether to DELETE or PRESERVE a candidate file (design §3.A).

    Returns ("DELETE", "") if ALL six conditions hold, else
    ("PRESERVE", "<reason>"). Fail-closed: any error/uncertainty -> PRESERVE.

    This function performs the BACKUP + unlink itself on a DELETE decision
    (so the destructive insurance is inseparable from the decision). On an
    unlink failure it returns PRESERVE with a 'cleanup_failed' reason so the
    caller keeps the manifest entry and reports "dedup incomplete" (§E5).

    Conditions (ALL required):
      1. `entry` is present for this (root_kind, basename); `path` is RECOMPUTED
         as managed_root / basename and contained in the managed root (never a
         raw stored path).
      2. `path` resolves inside the managed root AND the managed root itself is
         not a symlink/junction/reparse point.
      3. `path` is a regular file (not symlink / reparse point).
      4. basename matches a known foundry persona name + exact '.agent.md'
         (case-folded via os.path.normcase); an unmanaged case variant -> PRESERVE.
      5. file content bears the FOUNDRY_SENTINEL marker.
      6. sha256(current bytes) == entry['sha256'].
    """
    basename = entry.get("basename", "")

    # (2-pre) managed root must be safe (checked before touching the leaf).
    if not _managed_root_is_safe(managed_root):
        return "PRESERVE", f"managed root unsafe (missing/symlink/reparse): {managed_root}"

    # (1) recompute the path; never trust a stored one.
    recomputed = managed_root / basename
    if path != recomputed:
        # Caller should always pass the recomputed path; defensive guard.
        path = recomputed
    if not _within_root(path, managed_root):
        return "PRESERVE", f"path escapes managed root (traversal?): {basename!r}"

    # (4) ownership: known persona basename + exact extension, case-folded.
    persona = persona_name_for_basename(basename)
    if persona is None:
        return "PRESERVE", f"basename not a known foundry persona: {basename!r}"
    # The recorded entry's basename must EXACTLY match the on-disk name (a case
    # variant that is not the recorded entry is unmanaged -> preserve, §E7).
    # We compare the literal recomputed leaf to what actually exists on disk.
    if not path.exists() and not path.is_symlink():
        return "PRESERVE", f"manifest entry has no file on disk: {basename!r}"

    # (3) plain regular file (no symlink / reparse).
    if not _is_plain_regular_file(path):
        return "PRESERVE", f"not a plain regular file (symlink/reparse?): {basename!r}"

    # (6 read) hash the current bytes.
    current_hash = _sha256_file(path)
    if current_hash is None:
        return "PRESERVE", f"could not hash current bytes: {basename!r}"

    # (5) sentinel marker must be present.
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return "PRESERVE", f"could not read content for sentinel check: {basename!r}"
    if FOUNDRY_SENTINEL not in text:
        return "PRESERVE", f"missing foundry sentinel (not a managed file): {basename!r}"

    # (6) the decisive ownership proof: current bytes == the bytes we last wrote.
    recorded = entry.get("sha256", "")
    if current_hash != recorded:
        return "PRESERVE", (f"hash mismatch (edited/committed/repurposed) — "
                            f"keeping {basename!r}")

    # ALL conditions hold -> DELETE, but BACK UP first (outside any managed root).
    bdir = backup_dir_for(entry.get("root_kind", ""), foundry_home,
                          workspace_path, ts)
    bpath = _backup_file(path, bdir)
    if bpath is None:
        # Could not create the backup -> do NOT delete (recoverability first).
        return "PRESERVE", f"could not create backup before delete: {basename!r}"
    try:
        path.unlink()
    except OSError as e:
        return "cleanup_failed", (f"unlink failed ({e}) — kept entry, "
                                  f"dedup incomplete")
    return "DELETE", str(bpath)


def _source_personas() -> list[Path]:
    """The current source persona set (agents/*.agent.md), sorted."""
    agents_src = SOURCE_ROOT / "agents"
    return sorted(agents_src.glob("*.agent.md"))


def _managed_roots_for_scope(scope: str, foundry_home: Path,
                             current_workspace: Path | None) -> list[tuple]:
    """Return [(root_kind, root_path, is_canonical_for_scope), ...] for `scope`.

    - global scope:    canonical = {global, bookkeeping}; workspace NOT deployed.
    - workspace scope: canonical = {workspace, bookkeeping}; global left as-is.

    The bookkeeping root (${FOUNDRY_HOME}/agents/) is ALWAYS managed (persona-zoo
    reads it). The workspace root is included only when this run targets a
    workspace.
    """
    global_root = Path.home() / ".copilot" / "agents"
    bookkeeping_root = foundry_home / "agents"
    roots: list[tuple] = []
    if scope == ROOT_KIND_WORKSPACE:
        # Canonical = workspace + bookkeeping. Global is left intact.
        roots.append((ROOT_KIND_BOOKKEEPING, bookkeeping_root, True))
        if current_workspace is not None:
            ws_root = current_workspace / ".github" / "agents"
            roots.append((ROOT_KIND_WORKSPACE, ws_root, True))
    else:
        # global scope (default). Canonical = global + bookkeeping. Workspace
        # agent files are NOT deployed (kills the duplication). If a workspace
        # is targeted we still RECONCILE its agents dir to remove prior dupes
        # (non-canonical -> everything there is obsolete for this scope).
        roots.append((ROOT_KIND_GLOBAL, global_root, True))
        roots.append((ROOT_KIND_BOOKKEEPING, bookkeeping_root, True))
        if current_workspace is not None:
            ws_root = current_workspace / ".github" / "agents"
            roots.append((ROOT_KIND_WORKSPACE, ws_root, False))
    return roots


def migrate_candidate(path: Path, persona: str, root_kind: str,
                      managed_root: Path, foundry_home: Path,
                      workspace_path: Path | None, ts: str) -> tuple[str, str]:
    """First-run (no-manifest) cleanup decision for a PRE-EXISTING file
    (design §3.C). Returns ("DELETE", backup_path) | ("PRESERVE", reason)
    | ("cleanup_failed", reason). Fail-closed.

    Unlike safe_delete_candidate, this does NOT require the sentinel or a
    manifest hash (pre-sentinel v0.3-0.5 releases had neither). Instead the
    ownership proof is: sha256(bytes) is in KNOWN_PERSONA_HASHES[persona] — i.e.
    the file is the EXACT bytes foundry shipped in SOME release, hence an
    unmodified foundry persona safe to remove. All the structural guards
    (containment, plain-regular-file, root-safety, traversal) still apply.
    """
    if not _managed_root_is_safe(managed_root):
        return "PRESERVE", f"managed root unsafe: {managed_root}"
    recomputed = managed_root / path.name
    if path != recomputed:
        path = recomputed
    if not _within_root(path, managed_root):
        return "PRESERVE", f"path escapes managed root: {path.name!r}"
    if persona_name_for_basename(path.name) is None:
        return "PRESERVE", f"basename not a known persona: {path.name!r}"
    if not _is_plain_regular_file(path):
        return "PRESERVE", f"not a plain regular file: {path.name!r}"
    current = _sha256_file(path)
    if current is None:
        return "PRESERVE", f"could not hash: {path.name!r}"
    known = KNOWN_PERSONA_HASHES.get(persona, frozenset())
    if current not in known:
        # Edited / user-authored / unknown-release bytes -> never auto-delete.
        return "PRESERVE", (f"hash not a known foundry release for {persona!r} "
                            f"(edited/user/unknown) — manual review")
    bdir = backup_dir_for(root_kind, foundry_home, workspace_path, ts)
    bpath = _backup_file(path, bdir)
    if bpath is None:
        return "PRESERVE", f"could not create backup before delete: {path.name!r}"
    try:
        path.unlink()
    except OSError as e:
        return "cleanup_failed", f"unlink failed ({e}) — dedup incomplete"
    return "DELETE", str(bpath)


def _first_run_migrate(foundry_home: Path, scope: str,
                       current_workspace: Path | None,
                       new_entries: list[dict], ts: str,
                       summary: dict) -> list[str]:
    """First-run migration (§3.C): with NO prior manifest, clean pre-sentinel
    duplicate personas from NON-canonical roots using KNOWN_PERSONA_HASHES.

    Runs only after deploy (deploy-before-delete preserved). Returns a list of
    cleanup_failed paths to carry into the re-written manifest. Canonical roots
    are NOT scanned for deletion here (we just deployed the fresh set there);
    only non-canonical roots (e.g. the workspace dir under global scope) are
    swept for hash-verified foundry dupes.
    """
    roots = _managed_roots_for_scope(scope, foundry_home, current_workspace)
    failed: list[str] = []
    for root_kind, root, is_canonical in roots:
        if is_canonical:
            continue  # canonical roots hold the freshly-deployed desired set.
        if not _managed_root_is_safe(root):
            continue
        ws_path = current_workspace if root_kind == ROOT_KIND_WORKSPACE else None
        try:
            existing = sorted(root.glob("*.agent.md"))
        except OSError:
            continue
        for path in existing:
            persona = persona_name_for_basename(path.name)
            if persona is None:
                continue
            decision, detail = migrate_candidate(
                path, persona, root_kind, root, foundry_home, ws_path, ts)
            if decision == "DELETE":
                summary["cleaned"] += 1
                if detail:
                    summary["backups"].append(detail)
                info(f"First-run migration removed pre-sentinel duplicate: "
                     f"{root_kind}/{path.name}")
            elif decision == "cleanup_failed":
                summary["cleanup_failed"].append(f"{root_kind}:{path.name}")
                failed.append(str(path))
                warn(f"Dedup incomplete for {root_kind}/{path.name}: {detail}")
            else:  # PRESERVE
                summary["preserved"] += 1
                warn(f"Preserved {root_kind}/{path.name}: {detail}")
    return failed


# ===========================================================================
# stale-workspace-cleanup — option (b): clean hash-proven, UNTRACKED foundry
# persona leftovers from the nearest repo root's .github/agents/ when a global
# install does NOT target that workspace (design 2026-06-09, §3/§7).
#
# This REVERSES the installer's "never touch an untargeted workspace" stance for
# a SINGLE bounded case, so EVERY guard below is load-bearing (triple-model
# safety review). Eligibility (ALL must hold, §3.1): known-persona basename +
# plain regular file + sha256 ∈ KNOWN_PERSONA_HASHES + NOT git-tracked. A
# git-TRACKED hash-proven file is a DELIBERATE commit (a --agent-scope workspace
# user's output) and is PRESERVED, never deleted. Non-interactive cleanup
# requires the explicit --clean-stale-workspaces flag; --yes ALONE never cleans
# (CI footgun). Bound to the NEAREST repo root only — never a multi-ancestor
# sweep (the 5-level _cwd_ancestors_with_agents stays read-only-logging). Fully
# fail-closed: any error / uncertainty / lock / mismatch → PRESERVE + warn.
# Stdlib only (R8: subprocess/hashlib/os/stat/shutil/pathlib).
# ===========================================================================

# git-tracking tri-state (§7.1). A hash-proven file is only a deletable leftover
# when it is UNTRACKED inside a repo. TRACKED ⇒ deliberate commit ⇒ preserve.
# INDETERMINATE (no git / not a repo / timeout) ⇒ eligible ONLY through the
# explicit gate (flag or interactive default-N), NEVER auto/silent.
GIT_TRACKED = "TRACKED"
GIT_UNTRACKED = "UNTRACKED"
GIT_INDETERMINATE = "INDETERMINATE"


def _git_tracking_status(repo_root: Path, file_path: Path) -> str:
    """Return GIT_TRACKED / GIT_UNTRACKED / GIT_INDETERMINATE for file_path
    relative to repo_root (design §3.1 #4 / §7.1).

    Mirrors the installer's existing probe shape (subprocess.run with
    capture_output, text, timeout=5). The decision table:
      - returncode 0   → TRACKED   (git knows this exact path).
      - returncode 1   → UNTRACKED (inside a repo, path not tracked).
      - FileNotFoundError (no git binary) → INDETERMINATE.
      - returncode 128 (not a repo / other git error) → INDETERMINATE.
      - TimeoutExpired / any other OSError → INDETERMINATE.
    Fail-closed: anything that is not a clean 0/1 maps to INDETERMINATE, which is
    eligible only through the explicit user gate — never an auto-delete.
    """
    try:
        rel = os.path.relpath(str(file_path), str(repo_root))
    except (ValueError, OSError):
        rel = file_path.name
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo_root), "ls-files", "--error-unmatch",
             "--", rel],
            capture_output=True, text=True, timeout=5)
    except FileNotFoundError:
        return GIT_INDETERMINATE  # no git on PATH
    except (subprocess.TimeoutExpired, OSError):
        return GIT_INDETERMINATE
    if proc.returncode == 0:
        return GIT_TRACKED
    if proc.returncode == 1:
        return GIT_UNTRACKED
    return GIT_INDETERMINATE  # 128 (not a repo) or any other git error


def _nearest_repo_root_agents_dir() -> Path | None:
    """Resolve the SINGLE delete target: <nearest repo root>/.github/agents/
    (design §3.2 / §7.2).

    From Path.cwd().resolve() walk UP (inclusive); the repo root is the first
    ancestor where `.git` exists as a FILE OR DIR (a file `.git` supports git
    worktrees / submodules). Target = <root>/.github/agents/. Returns None when
    there is no `.git` ancestor OR that agents dir is absent — i.e. no
    candidates. This is the ONLY delete target: never multi-ancestor (caps the
    blast radius to the current checkout).
    """
    try:
        cur = Path.cwd().resolve()
    except OSError:
        return None
    repo_root: Path | None = None
    while True:
        dot_git = cur / ".git"
        try:
            if dot_git.exists():  # file (worktree/submodule) OR dir
                repo_root = cur
                break
        except OSError:
            pass
        if cur.parent == cur:
            break
        cur = cur.parent
    if repo_root is None:
        return None
    agents = repo_root / ".github" / "agents"
    try:
        if not agents.is_dir():
            return None
    except OSError:
        return None
    return agents


def _resolve_or_none(path: Path | None) -> Path | None:
    """Best-effort realpath+normcase resolve; None on error or None input."""
    if path is None:
        return None
    try:
        return Path(os.path.normcase(str(path.resolve())))
    except OSError:
        return None


def _is_deny_guarded(target: Path, workspace: Path | None) -> str | None:
    """Return a deny reason if `target` must NEVER be cleaned, else None
    (design §3.2/§3.3 deny-guards).

    Refuses if the resolved target is under ~/.claude/ or under SOURCE_ROOT
    (the foundry checkout itself — the §2 CI footgun), or if it resolves to the
    deploy-target workspace's agents dir (never clean the deploy target).
    Resolution uses realpath + normcase so a symlinked alias cannot dodge the
    guard. Fail-closed: an unresolvable target is itself denied.
    """
    target_res = _resolve_or_none(target)
    if target_res is None:
        return "target path could not be resolved (fail-closed)"
    # Deny: under ~/.claude/ (R2 — foundry never touches Claude state).
    try:
        claude_res = _resolve_or_none(Path.home() / ".claude")
    except (OSError, RuntimeError):
        claude_res = None
    if claude_res is not None and _is_under(target_res, claude_res):
        return "resolves under ~/.claude/ (R2 deny-guard)"
    # Deny: under SOURCE_ROOT (the foundry checkout running the installer).
    source_res = _resolve_or_none(SOURCE_ROOT)
    if source_res is not None and _is_under(target_res, source_res):
        return "resolves under SOURCE_ROOT (foundry checkout — deny-guard)"
    # Deny: the deploy-target workspace's own agents dir (never double-process).
    if workspace is not None:
        ws_agents_res = _resolve_or_none(workspace / ".github" / "agents")
        if ws_agents_res is not None and target_res == ws_agents_res:
            return "is the deploy-target workspace (already reconciled)"
    return None


def _is_under(child: Path, ancestor: Path) -> bool:
    """True iff `child` == `ancestor` or is nested beneath it. Both must be
    already-resolved (realpath + normcase). Uses os.path.commonpath so a sibling
    with a shared prefix string (e.g. /a/foo vs /a/foobar) never false-matches.
    """
    try:
        return os.path.commonpath([str(child), str(ancestor)]) == str(ancestor)
    except (ValueError, OSError):
        return False  # different drives / bad input → not under (fail-closed)


def _path_chain_is_plain(repo_root: Path, agents_dir: Path) -> str | None:
    """lstat EVERY path component from repo_root through .github → agents
    (design §3.2 junction/symlink confinement, Codex). Return a skip reason if
    ANY component is a symlink / reparse point / junction, else None.

    This blocks a redirected `.github` or `agents` from steering a delete
    out of bounds. Fail-closed: an unstat-able component is treated as unsafe.
    """
    # The components we MUST verify are repo_root/.github and repo_root/.github/
    # agents. We also verify repo_root itself is not a reparse point.
    chain = [repo_root, repo_root / ".github", agents_dir]
    for comp in chain:
        try:
            if comp.is_symlink():
                return f"path component is a symlink: {comp}"
            if _has_reparse_point(comp):
                return f"path component is a reparse point/junction: {comp}"
        except OSError as e:
            return f"could not lstat path component {comp}: {e}"
    return None


def detect_stale_personas(agents_dir: Path) -> list[dict]:
    """Detect cleanable stale foundry personas in `agents_dir` (design §3.1).

    A candidate dict is returned ONLY when ALL of these hold:
      1. basename is a known persona (persona_name_for_basename).
      2. plain regular file (not symlink/reparse — OneDrive Files-On-Demand
         reparse tags FAIL this → preserved+warned, never force-deleted).
      3. sha256(current bytes) ∈ KNOWN_PERSONA_HASHES[persona].
      4. git status is UNTRACKED or INDETERMINATE (TRACKED ⇒ excluded here;
         INDETERMINATE is carried so the gate, not this fn, decides).

    Each candidate carries the DETECTED hash + git status + persona + path so
    clean_stale_personas can re-verify EXACTLY at delete time (TOCTOU). This
    function performs NO deletion and NO backup — detection only.

    Files that match basename but fail a later gate are recorded in the returned
    list ONLY when eligible; non-eligible files are surfaced via the
    `_preserve` channel the caller logs. To keep the return shape simple we
    return eligible candidates plus an explicit `preserved` companion list.
    """
    candidates: list[dict] = []
    try:
        entries = sorted(agents_dir.glob("*.agent.md"))
    except OSError:
        return candidates
    repo_root = agents_dir.parent.parent  # <root>/.github/agents → <root>
    for path in entries:
        persona = persona_name_for_basename(path.name)
        if persona is None:
            continue  # (1) not a known persona → never a candidate.
        if not _is_plain_regular_file(path):
            # (2) symlink / reparse / OneDrive Files-On-Demand → preserve+warn.
            candidates.append({
                "path": path, "persona": persona, "basename": path.name,
                "eligible": False,
                "reason": "not a plain regular file (symlink/reparse/OneDrive)",
            })
            continue
        current = _sha256_file(path)
        if current is None:
            candidates.append({
                "path": path, "persona": persona, "basename": path.name,
                "eligible": False, "reason": "could not hash current bytes",
            })
            continue
        known = KNOWN_PERSONA_HASHES.get(persona, frozenset())
        if current not in known:
            # (3) edited / user-authored / unknown release → preserve.
            candidates.append({
                "path": path, "persona": persona, "basename": path.name,
                "eligible": False,
                "reason": "hash not a known foundry release (edited/user)",
            })
            continue
        git_status = _git_tracking_status(repo_root, path)
        if git_status == GIT_TRACKED:
            # (4) deliberate commit → PRESERVE, never auto-delete.
            candidates.append({
                "path": path, "persona": persona, "basename": path.name,
                "eligible": False,
                "reason": "git-tracked (deliberate commit — preserved)",
            })
            continue
        # Eligible: untracked-or-indeterminate, hash-proven, plain file.
        candidates.append({
            "path": path, "persona": persona, "basename": path.name,
            "eligible": True, "reason": "",
            "detected_hash": current, "git_status": git_status,
            "repo_root": repo_root,
        })
    return candidates


def clean_stale_personas(approved: list[dict], foundry_home: Path,
                         ts: str, summary: dict) -> None:
    """Backup-then-delete each APPROVED stale candidate (design §3.4).

    For each candidate, RE-VERIFY at delete time (closes detect→delete TOCTOU,
    Codex #5): EXACT detected-hash equality (not just set membership), still a
    plain regular file, still UNTRACKED-or-INDETERMINATE (a file that became
    TRACKED between detect and delete → preserve), and still inside the bounded
    agents dir. Then backup to a collision-resistant
    .foundry-backup/<ts>-<counter>/ OUTSIDE the agents dir, VERIFY the backup
    bytes == the expected hash, and only then unlink. Any error / mismatch /
    lock → PRESERVE + warn (fail-closed); a lock routes to `stale_failed`.

    Writes results into `summary` keys (§7.5): stale_cleaned, stale_preserved,
    stale_backup_dir, stale_failed. Performs NO global-state mutation beyond the
    backup dir + the unlinks.
    """
    counter = 0
    for cand in approved:
        path: Path = cand["path"]
        persona: str = cand["persona"]
        basename: str = cand["basename"]
        expected: str = cand["detected_hash"]
        agents_dir: Path = path.parent
        repo_root: Path = cand["repo_root"]

        # (re-1) still a plain regular file?
        if not _is_plain_regular_file(path):
            summary["stale_preserved"].append(
                (basename, "became symlink/reparse before delete"))
            warn(f"Stale-cleanup preserved {basename}: changed to "
                 f"symlink/reparse before delete.")
            continue
        # (re-2) EXACT hash re-verify (not set membership) — TOCTOU.
        current = _sha256_file(path)
        if current is None or current != expected:
            summary["stale_preserved"].append(
                (basename, "bytes changed between detect and delete"))
            warn(f"Stale-cleanup preserved {basename}: hash changed between "
                 f"detect and delete (TOCTOU) — keeping.")
            continue
        # (re-3) still untracked/indeterminate? a git-flip to TRACKED → preserve.
        if _git_tracking_status(repo_root, path) == GIT_TRACKED:
            summary["stale_preserved"].append(
                (basename, "became git-tracked before delete"))
            warn(f"Stale-cleanup preserved {basename}: became git-tracked "
                 f"between detect and delete — keeping (deliberate commit).")
            continue
        # (re-4) containment re-check — path must still sit directly in the dir.
        if not _within_root(path, agents_dir):
            summary["stale_preserved"].append(
                (basename, "escaped the bounded agents dir before delete"))
            warn(f"Stale-cleanup preserved {basename}: containment re-check "
                 f"failed — keeping.")
            continue

        # Backup to a collision-resistant dir OUTSIDE the agents dir, under the
        # foundry home (never inside a managed/target root). lstat the backup
        # parent so we never write THROUGH a .foundry-backup symlink (§3.2).
        backup_dir = (foundry_home / ".foundry-backup" /
                      f"{ts}-stale-{counter}")
        counter += 1
        try:
            if backup_dir.exists() and (
                    backup_dir.is_symlink() or _has_reparse_point(backup_dir)):
                summary["stale_failed"].append(basename)
                warn(f"Stale-cleanup failed {basename}: backup dir is a "
                     f"symlink/reparse point — refusing (fail-closed).")
                continue
        except OSError as e:
            summary["stale_failed"].append(basename)
            warn(f"Stale-cleanup failed {basename}: backup dir lstat error "
                 f"({e}) — refusing.")
            continue
        bpath = _backup_file(path, backup_dir)
        if bpath is None:
            summary["stale_preserved"].append(
                (basename, "could not create backup before delete"))
            warn(f"Stale-cleanup preserved {basename}: backup failed — "
                 f"keeping (recoverability first).")
            continue
        # Verify the backup bytes == the expected hash BEFORE unlinking.
        backup_hash = _sha256_file(bpath)
        if backup_hash != expected:
            summary["stale_preserved"].append(
                (basename, "backup byte-verification failed"))
            warn(f"Stale-cleanup preserved {basename}: backup did not verify "
                 f"(bytes mismatch) — keeping original.")
            continue
        # All re-checks passed + verified backup → unlink.
        try:
            path.unlink()
        except OSError as e:
            summary["stale_failed"].append(basename)
            warn(f"Stale-cleanup could not remove {basename} ({e}) — likely "
                 f"locked by VS Code / OneDrive. Close it and re-run.")
            continue
        summary["stale_cleaned"].append(basename)
        summary["stale_backup_dir"] = str(backup_dir)
        info(f"Stale-cleanup removed untracked foundry leftover: {basename} "
             f"(backed up to {bpath})")


def maybe_clean_stale_workspace(foundry_home: Path, scope: str,
                                workspace: Path | None,
                                clean_flag: bool,
                                assume_yes: bool) -> dict:
    """Orchestrate the optional stale-workspace persona cleanup (design §7.3).

    Runs ONLY under global scope (hard-assert; never under --agent-scope
    workspace). Resolves the SINGLE nearest-repo-root target (§7.2), applies the
    junction/symlink + deny-guards (§3.2), detects candidates (§3.1), drives the
    flag/TTY gate (§7.4), and delegates the destructive step to
    clean_stale_personas (§3.4). Returns a summary dict with the §7.5 keys
    (always returned, even when nothing runs). This is a SEPARATE phase — it
    does NOT touch reconcile_and_deploy / install_agents signatures.
    """
    summary = {
        "stale_scanned_dir": None,
        "stale_cleaned": [],          # list[str] basenames removed
        "stale_preserved": [],        # list[(basename, reason)]
        "stale_backup_dir": None,
        "stale_failed": [],           # list[str] basenames that could not unlink
    }

    # Hard ownership boundary: NEVER under --agent-scope workspace (§3.2).
    if scope != ROOT_KIND_GLOBAL:
        return summary

    agents_dir = _nearest_repo_root_agents_dir()
    if agents_dir is None:
        return summary  # no .git ancestor / no agents dir → nothing to do.

    # Deny-guards FIRST (§3.2/§3.3): ~/.claude/, SOURCE_ROOT, deploy target.
    deny = _is_deny_guarded(agents_dir, workspace)
    if deny is not None:
        info(f"Stale-cleanup skipped {agents_dir}: {deny}.")
        return summary

    # Junction/symlink confinement (§3.2): lstat every component of the chain.
    repo_root = agents_dir.parent.parent
    unsafe = _path_chain_is_plain(repo_root, agents_dir)
    if unsafe is not None:
        warn(f"Stale-cleanup skipped {agents_dir}: {unsafe} (fail-closed).")
        return summary

    summary["stale_scanned_dir"] = str(agents_dir)
    found = detect_stale_personas(agents_dir)
    eligible = [c for c in found if c.get("eligible")]
    # Record non-eligible matches as preserved (honest reporting, §3.6).
    for c in found:
        if not c.get("eligible"):
            summary["stale_preserved"].append((c["basename"], c["reason"]))

    if not eligible:
        # §3.3 — no candidates: one info line, done.
        if found:
            info(f"Stale-cleanup: no UNTRACKED hash-proven leftovers in "
                 f"{agents_dir} (matched files preserved).")
        return summary

    names = ", ".join(c["basename"] for c in eligible)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    # §7.4 flag / TTY precedence.
    approved = False
    if clean_flag:
        # The flag IS the consent — clean WITHOUT prompting, regardless of TTY.
        approved = True
    elif (not assume_yes) and _stdin_is_interactive():
        # Interactive: aggregate prompt, default N.
        prompt = (f"Found {len(eligible)} stale foundry persona(s) in "
                  f"{agents_dir}: {names}. Unmodified old foundry copies "
                  f"(untracked; backed up before removal). Remove them?")
        approved = ask_yn(prompt, default=False)
    else:
        # Non-interactive, no flag → skip with a pointer. --yes never cleans.
        info(f"Stale-cleanup: found {len(eligible)} untracked foundry "
             f"leftover(s) in {agents_dir} ({names}). NOT removed "
             f"(non-interactive). Re-run with --clean-stale-workspaces or "
             f"remove them manually.")
        return summary

    if not approved:
        info(f"Stale-cleanup: declined — preserved {len(eligible)} "
             f"leftover(s) in {agents_dir}.")
        return summary

    clean_stale_personas(eligible, foundry_home, ts, summary)
    return summary


def _report_stale_cleanup(summary: dict) -> None:
    """Print the §7.5 stale-cleanup summary as its OWN block, with keys distinct
    from the reconcile counters (never mixed). Silent when nothing was scanned.
    """
    if summary.get("stale_scanned_dir") is None and not summary.get(
            "stale_cleaned") and not summary.get("stale_failed"):
        return
    banner("Stale-workspace cleanup")
    scanned = summary.get("stale_scanned_dir")
    if scanned:
        print(f"  Scanned dir:   {scanned}")
    cleaned = summary.get("stale_cleaned") or []
    print(f"  Cleaned:       {len(cleaned)}"
          + (f" ({', '.join(cleaned)})" if cleaned else ""))
    backup = summary.get("stale_backup_dir")
    if backup:
        print(f"  Backups under: {backup}")
    preserved = summary.get("stale_preserved") or []
    if preserved:
        print(f"  Preserved:     {len(preserved)}")
        for name, reason in preserved:
            print(f"    - {name}: {reason}")
    failed = summary.get("stale_failed") or []
    if failed:
        warn(f"  Cleanup INCOMPLETE — {len(failed)} file(s) could not be "
             f"removed (locked by VS Code / OneDrive): {', '.join(failed)}. "
             f"Close them and re-run with --clean-stale-workspaces.")


def _stdin_is_interactive() -> bool:
    """True iff stdin is a TTY (§3.3 — interactivity detection is NEW; the
    installer previously keyed only off --yes). Fail-closed to False (treat as
    non-interactive) on any error so a broken stdin never triggers a prompt.
    """
    try:
        return bool(sys.stdin) and sys.stdin.isatty()
    except (OSError, ValueError, AttributeError):
        return False


def warn_claude_collision() -> None:
    """#20 — metadata-only collision warning (design §3 step 7 / E9 / R2).

    If ~/.claude/agents/{bob,alf,pa}.md exist, print a WARNING. METADATA ONLY:
    os.path.exists() — NO content read, NO write, NO delete, NO sentinel
    injection. R2: foundry never touches ~/.claude/ content/state.
    """
    claude_agents = Path.home() / ".claude" / "agents"
    collisions = []
    for name in ("bob", "alf", "pa"):
        candidate = claude_agents / f"{name}.md"
        try:
            # METADATA ONLY. os.path.exists is a stat, never an open().
            if os.path.exists(candidate):
                collisions.append(candidate.name)
        except OSError:
            continue
    if collisions:
        warn(f"Name collision note (#20): ~/.claude/agents/ already defines "
             f"{', '.join(collisions)}. Foundry's @bob/@alf/@pa personas live in "
             f"~/.copilot/agents/ and are independent. Foundry did NOT read, "
             f"modify, or delete anything under ~/.claude/ (metadata check only).")


def reconcile_and_deploy(foundry_home: Path, scope: str,
                         current_workspace: Path | None) -> dict:
    """Reconcile foundry's persona deployments for `scope` (design §2 flow).

    Order (load-bearing): DEPLOY desired set first (safe_write), WRITE manifest,
    then DELETE obsolete/duplicate files last (safe_delete_candidate),
    RE-WRITE manifest (dropping cleaned entries, keeping any cleanup_failed).
    A crash between deploy and delete leaves DUPLICATES, never MISSING personas.

    Returns a summary dict {deployed, cleaned, preserved, cleanup_failed,
    backups, warnings} for the caller to report.
    """
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    roots = _managed_roots_for_scope(scope, foundry_home, current_workspace)
    src_personas = _source_personas()
    src_by_basename = {p.name: p for p in src_personas}

    # Tri-state (§3.5): MISSING(None) → first-run migration may run; VALID(dict)
    # → manifest-driven reconcile; INVALID(sentinel) → ZERO deletions, NO
    # first-run migration (a corrupt manifest is a safety event, not a clean
    # first install). `read_manifest` has already quarantined an INVALID file.
    prior = read_manifest(foundry_home)
    manifest_invalid = prior is MANIFEST_INVALID
    prior_dict = prior if isinstance(prior, dict) else None
    prior_entries = prior_dict.get("entries", []) if prior_dict else []

    summary = {
        "deployed": 0, "cleaned": 0, "preserved": 0,
        "cleanup_failed": [], "backups": [], "warnings": [], "scope": scope,
    }
    if manifest_invalid:
        summary["warnings"].append(
            "manifest was INVALID (corrupt/unknown-schema) — quarantined; "
            "ZERO deletions this run (no first-run migration).")

    # ---- 1+2+3: DEPLOY the desired set first into every CANONICAL root. ----
    new_entries: list[dict] = []
    for root_kind, root, is_canonical in roots:
        if not is_canonical:
            continue  # non-canonical roots receive NO deploys (only cleanup).
        root.mkdir(parents=True, exist_ok=True)
        ws_path = current_workspace if root_kind == ROOT_KIND_WORKSPACE else None
        for basename, src in src_by_basename.items():
            persona = persona_name_for_basename(basename)
            dest = root / basename
            written = safe_write(src, dest, root_kind, foundry_home, ws_path, ts)
            if written is None:
                summary["warnings"].append(f"deploy failed: {root_kind}/{basename}")
                continue
            ent = {
                "root_kind": root_kind,
                "basename": basename,
                "persona": persona,
                "sha256": written,
            }
            if root_kind == ROOT_KIND_WORKSPACE and ws_path is not None:
                ent["workspace_path"] = os.path.normcase(str(ws_path.resolve()))
            new_entries.append(ent)
            summary["deployed"] += 1

    # ---- 4: WRITE manifest from the JUST-DEPLOYED bytes (before any delete). --
    # Carry forward any prior cleanup_failed paths until proven resolved. An
    # INVALID manifest carries nothing forward (it was quarantined, not trusted).
    carry_failed = list(prior_dict.get("cleanup_failed", [])) if prior_dict else []
    write_manifest_atomic(foundry_home, scope, new_entries, carry_failed)

    # ---- 4b: FIRST-RUN MIGRATION (§3.C) — only when the manifest is MISSING. --
    # Cleans the user's CURRENT pre-sentinel dupes from non-canonical roots via
    # KNOWN_PERSONA_HASHES. With a VALID prior manifest, step 5 (hash+sentinel+
    # entry) handles cleanup instead; migration is the bootstrap for the first
    # upgrade. With an INVALID manifest we run NEITHER (§3.5 — zero deletions).
    surviving_failed: list[str] = list(carry_failed)
    if prior is None:  # MISSING only — never the INVALID sentinel.
        migrated_failed = _first_run_migrate(
            foundry_home, scope, current_workspace, new_entries, ts, summary)
        surviving_failed.extend(migrated_failed)

    # ---- 5: RECONCILE/DELETE obsolete + duplicate files LAST. ----
    # Build the set of (root_kind, normcase-basename) that SHOULD exist now.
    desired_keys = {
        (e["root_kind"], os.path.normcase(e["basename"])) for e in new_entries
    }
    # An entry is a delete candidate if it is recorded in the PRIOR manifest
    # (proof we deployed it) and is now obsolete: either its persona was removed
    # from source, OR its root is non-canonical for this scope (a duplicate of
    # the canonical location).
    canonical_root_kinds = {rk for rk, _, canon in roots if canon}
    root_by_kind = {rk: r for rk, r, _ in roots}

    for ent in prior_entries:
        rk = ent.get("root_kind")
        basename = ent.get("basename", "")
        key = (rk, os.path.normcase(basename))
        # If this (root, basename) is part of the freshly-deployed desired set,
        # it is current — not a delete candidate.
        if key in desired_keys:
            continue
        # Determine the managed root for this entry's root_kind.
        if rk == ROOT_KIND_WORKSPACE:
            ws_str = ent.get("workspace_path")
            # Only reconcile workspace entries for the CURRENT run's workspace.
            if current_workspace is None:
                continue
            cur_ws_nc = os.path.normcase(str(current_workspace.resolve()))
            if ws_str != cur_ws_nc:
                continue  # a different/past workspace — out of scope, never touch.
            managed_root = current_workspace / ".github" / "agents"
            ws_path = current_workspace
        else:
            managed_root = root_by_kind.get(rk)
            ws_path = None
            if managed_root is None:
                # Root not in this scope's managed set -> do not touch.
                continue
        # Obsolete iff: persona removed from source OR root non-canonical now.
        persona_removed = basename not in src_by_basename
        root_non_canonical = rk not in canonical_root_kinds
        if not (persona_removed or root_non_canonical):
            continue
        recomputed = managed_root / basename
        decision, detail = safe_delete_candidate(
            recomputed, ent, managed_root, foundry_home, ws_path, ts)
        if decision == "DELETE":
            summary["cleaned"] += 1
            if detail:
                summary["backups"].append(detail)
            info(f"Reconciled (removed duplicate/obsolete): {rk}/{basename}")
        elif decision == "cleanup_failed":
            summary["cleanup_failed"].append(f"{rk}:{basename}")
            surviving_failed.append(str(recomputed))
            warn(f"Dedup incomplete for {rk}/{basename}: {detail}")
        else:  # PRESERVE
            summary["preserved"] += 1
            warn(f"Preserved {rk}/{basename}: {detail}")

    # ---- 6: RE-WRITE manifest (drop cleaned; keep failed-deletion entries). --
    write_manifest_atomic(foundry_home, scope, new_entries, surviving_failed)

    # ---- 7: #20 metadata-only Claude collision warning. ----
    warn_claude_collision()

    return summary


def ask(prompt: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    answer = input(f"  ? {prompt}{suffix}: ").strip()
    return answer or default


def ask_yn(prompt: str, default: bool = True) -> bool:
    suffix = "[Y/n]" if default else "[y/N]"
    answer = input(f"  ? {prompt} {suffix}: ").strip().lower()
    if not answer:
        return default
    return answer in ("y", "yes")


def check_prerequisites(want_claude: bool) -> dict:
    """Detect installed tools."""
    info("Checking prerequisites...")
    tools = {}
    # Note: do NOT probe for "python3" — on hardened Windows machines the
    # interpreter is `python` or `py`, not `python3`. We use sys.executable
    # (the interpreter that ran this installer) everywhere — it's
    # platform-correct by definition. Just version-check below.
    for name in ["code", "copilot", "codex", "gemini"]:
        path = shutil.which(name)
        tools[name] = path
        if path:
            try:
                v = subprocess.run([name, "--version"], capture_output=True, text=True, timeout=5)
                info(f"  {name}: {path} ({v.stdout.strip().split(chr(10))[0][:60] if v.stdout else 'version unknown'})")
            except Exception:
                info(f"  {name}: {path}")
        else:
            warn(f"  {name}: not found in PATH")

    if want_claude:
        claude = shutil.which("claude")
        tools["claude"] = claude
        if claude:
            info(f"  claude: {claude}")
        else:
            err(f"  claude CLI not in PATH but --enable-claude-bridge requested")
            sys.exit(2)

    # Version-check the running interpreter (Python 3.10+ required).
    if sys.version_info < (3, 10):
        err(f"Python 3.10+ required; running under "
            f"{sys.version_info.major}.{sys.version_info.minor}")
        sys.exit(2)
    tools["python"] = sys.executable  # record what we'll actually use
    info(f"  python: {sys.executable} "
         f"({sys.version_info.major}.{sys.version_info.minor}."
         f"{sys.version_info.micro})")

    if not tools.get("code"):
        warn("VS Code (`code`) not in PATH. Install will still proceed, but you won't get the VS Code workspace install option.")

    if not tools.get("codex") and not tools.get("gemini"):
        # POSITIVE framing (design §4 banner semantics): no external AI CLI is
        # the EXPECTED locked-down-prod case, not a degraded one. The cascade
        # retains genuine multi-model challenge via native VS Code subagents
        # pinning different Copilot-catalog models (Anthropic + OpenAI + Google).
        info("No external AI CLIs (codex/gemini) detected — full cascade "
             "available via native Copilot subagents. The foundry_codex / "
             "foundry_gemini tools stay dormant until a CLI is installed; "
             "the multi-model challenge runs on the Copilot model catalog "
             "meanwhile.")

    return tools


def install_capabilities_manifest(foundry_home: Path) -> dict:
    """Build + atomically write capabilities.json at install end (design §4 C4).

    Uses the same foundry_env scanner the server uses, with source="installer".
    Returns the written manifest (with a `persisted` flag). Never raises — on an
    unwritable home the manifest degrades to in-memory (persisted: False) and the
    server's first-start scan will retry.
    """
    fe = _import_foundry_env()
    manifest = fe.scan_and_write(foundry_home, source="installer")
    target = fe.manifest_path(foundry_home)
    if manifest.get("persisted") is False:
        warn(f"Could not persist capabilities manifest to {target}; "
             f"the server will rescan on first start.")
    else:
        info(f"Capabilities manifest written: {target}")
    return manifest


def print_tier_banner(manifest: dict) -> None:
    """Print the install-end tier-verdict banner (design §4 banner semantics).

    Tier-0 wording is POSITIVE: no external AI CLI is the expected prod baseline,
    and the cascade is fully available via native Copilot subagents — never
    framed as a degraded or broken install.
    """
    tier = manifest.get("tier", 0)
    banner("Capability tier")
    if tier == 0:
        print("  Tier 0 — no external AI CLIs detected — full cascade available "
              "via native Copilot subagents.")
        print("  The forge/bob/alf challenge lanes run on the Copilot model "
              "catalog (Anthropic + OpenAI + Google).")
    elif tier == 1:
        print("  Tier 1 — Copilot CLI detected. In v0.4 the cascade runs the "
              "Tier-0 native-subagent floor (the Copilot-CLI dispatch path is "
              "deferred); the tier label is informational only.")
    else:
        print("  Tier 2 — external AI CLI(s) detected — cross-CLI challenge "
              "available (foundry_codex / foundry_gemini lanes live).")
    avail = ", ".join(
        name for name, e in (manifest.get("tools") or {}).items()
        if (e or {}).get("available")
    ) or "(none)"
    print(f"  Detected binaries: {avail}")
    print("  Manifest is a presence hint (not a reachability/auth guarantee). "
          "Refresh after the machine changes:")
    print("    python3 ~/.vs-code-foundry/server/refresh_capabilities.py")


def _detect_legacy_personal_os(home: Path, migrate_legacy: bool) -> None:
    """Detect legacy ~/.vs-code-personal-os/ and decide what to do.

    Three exit paths (design doc §5):
      - Directory absent           -> silent return; nothing to do.
      - --migrate-legacy passed    -> move dir to ${home}/.vs-code-foundry/personal-os/
                                      with timestamped backup; print summary; return.
      - PERSONAL_OS_HOME env set   -> silent return; user owns the override.
      - Otherwise (default)        -> fail fast with the 3-option guidance and exit(1).

    Called early in main() after argparse but BEFORE any filesystem mutation.
    Stdlib only (R8). No external deps.
    """
    legacy = home / ".vs-code-personal-os"
    if not legacy.exists():
        return

    if os.environ.get("PERSONAL_OS_HOME"):
        info(f"Legacy {legacy} present, but PERSONAL_OS_HOME is set "
             f"({os.environ['PERSONAL_OS_HOME']}). Honoring env override; "
             f"legacy directory left untouched.")
        return

    if migrate_legacy:
        new_root = home / ".vs-code-foundry" / "personal-os"
        # If the new path already exists, side-step it with a timestamped backup
        # so we never silently merge two state trees.
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup_root = home / ".vs-code-foundry" / f".personal-os-backup-{ts}"
        if new_root.exists():
            info(f"Existing {new_root} found; backing up to {backup_root} "
                 f"before migration.")
            new_root.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(new_root), str(backup_root))
        new_root.parent.mkdir(parents=True, exist_ok=True)
        # shutil.move keeps perms + handles cross-device renames.
        shutil.move(str(legacy), str(new_root))
        info(f"--migrate-legacy: moved {legacy} -> {new_root}")
        return

    # Fail-fast guidance (design §5, verbatim message shape).
    msg = (
        f"\nError: Legacy personal-os state detected at {legacy}/\n\n"
        f"This directory predates the 2026-05-18 merge. The new unified state "
        f"location is\n"
        f"{home}/.vs-code-foundry/personal-os/\n\n"
        f"Options:\n"
        f"  1. Preserve data:    mv ~/.vs-code-personal-os "
        f"~/.vs-code-foundry/personal-os\n"
        f"                       (then rerun this installer)\n"
        f"  2. Discard v0.1 data: rm -rf ~/.vs-code-personal-os\n"
        f"                       (then rerun this installer)\n"
        f"  3. Keep legacy path: PERSONAL_OS_HOME=~/.vs-code-personal-os "
        f"python3 install-foundry.py [...]\n"
        f"                       (the env override is honored permanently)\n\n"
        f"Or pass --migrate-legacy to this installer to perform option 1 "
        f"automatically.\n\n"
        f"Refer to INSTALL.md \"Migrating from v0.1 personal-os\" for details.\n"
    )
    # User-facing fail-fast; route through stderr like err() but with the full
    # multi-line block intact.
    print(msg, file=sys.stderr)
    sys.exit(1)


def install_server(foundry_home: Path):
    """Copy the server + its sibling modules to ~/.vs-code-foundry/server/.

    Deploys foundry_server.py PLUS its sibling modules — foundry_env.py (the
    v0.4 capability scanner the server imports), refresh_capabilities.py (the
    standalone manual-refresh affordance the server's foundry_capabilities tool
    advertises), and roster.py (the v0.5 perspective-plan resolver the server
    imports for the perspective_policy sibling key). All land beside each other
    in <home>/server/ so the imports + the refresh-command pointer resolve.
    """
    server_dest = foundry_home / "server"
    server_dest.mkdir(parents=True, exist_ok=True)
    src_dir = SOURCE_ROOT / "foundry-server"
    for fname in ("foundry_server.py", "foundry_env.py",
                  "refresh_capabilities.py", "roster.py"):
        src = src_dir / fname
        if not src.exists():
            err(f"Source not found: {src}")
            sys.exit(3)
        dst = server_dest / fname
        shutil.copy2(src, dst)
        os.chmod(dst, 0o755)
        info(f"Server file installed: {dst}")


def install_personal_os_server(foundry_home: Path) -> None:
    """Install the personal-os subsystem under ${foundry_home}/personal-os/.

    Layout produced (design §5):

        ${foundry_home}/personal-os/
        |-- server/                 (copy of personal-os/personal-os-server/)
        |   |-- personal_os_server.py
        |   |-- smoke_runner.py
        |   |-- db.py, events.py, state.py, brief.py, __init__.py
        |   `-- tools/{tasks,status,bootstrap,outbox,inbox,prefs,registry,_common,__init__}.py
        |-- state/
        |   `-- scratchpad/
        |-- outbox/
        |-- inbox/
        |-- cache/
        |-- config.json             (start-of-day defaults)
        `-- events.jsonl            (empty append-only log, mode 0644)

    Recursively copies the SOURCE-REPO personal-os-server tree (excluding the
    tests/ subdir; smoke_runner.py IS included so the installer can run a
    personal-os smoke leg post-install). Preserves mode 0755 on executable
    `.py` files (the server entrypoint + smoke runner).

    Stdlib only (R8). Idempotent: re-running on an existing install replaces
    the server/ tree but leaves state/, outbox/, inbox/, cache/ alone.
    """
    info("Installing personal-os subsystem...")
    po_root = foundry_home / "personal-os"
    po_server = po_root / "server"

    # Directory skeleton (design §5).
    for sub in ("", "server", "state", "state/scratchpad", "outbox", "inbox", "cache"):
        (po_root / sub).mkdir(parents=True, exist_ok=True)

    src = SOURCE_ROOT / "personal-os" / "personal-os-server"
    if not src.exists():
        err(f"Source not found: {src}")
        sys.exit(3)

    # Clear and recopy the server tree (so removed files in source don't
    # linger from a previous install). We DO NOT touch sibling state dirs.
    if po_server.exists():
        shutil.rmtree(po_server)
    po_server.mkdir(parents=True, exist_ok=True)

    file_count = 0
    for root, dirs, files in os.walk(src):
        # Skip the tests/ subtree — production install doesn't need tests —
        # and any __pycache__ that the source tree may carry from local runs.
        dirs[:] = [d for d in dirs if d != "tests" and d != "__pycache__"]
        rel = Path(root).relative_to(src)
        dest_dir = po_server / rel
        dest_dir.mkdir(parents=True, exist_ok=True)
        for name in files:
            if not name.endswith(".py"):
                # Defensive: source is stdlib-only Python; ignore non-.py
                # cruft (compiled .pyc files, editor swap files, etc.).
                continue
            src_f = Path(root) / name
            dst_f = dest_dir / name
            shutil.copy2(src_f, dst_f)
            # Mark .py files executable so they can be invoked directly if
            # desired; the installed mcp.json invokes them via `python -u`
            # regardless. 0755 is the same mode foundry_server.py uses.
            os.chmod(dst_f, 0o755)
            file_count += 1
    info(f"  Copied {file_count} personal-os-server .py files to {po_server}")

    # Copy personal-os/templates/ (used by kit_scaffold_project's bootstrap).
    # The bootstrap module looks up templates relative to its own location
    # at <server>/tools/bootstrap.py -> parents[2] / "templates" — so they
    # must land at ${foundry_home}/personal-os/templates/ to be discoverable
    # after install. Source location: SOURCE_ROOT/personal-os/templates/.
    templates_src = SOURCE_ROOT / "personal-os" / "templates"
    templates_dst = po_root / "templates"
    if templates_src.is_dir():
        if templates_dst.exists():
            shutil.rmtree(templates_dst)
        shutil.copytree(templates_src, templates_dst)
        info(f"  Copied personal-os templates to {templates_dst}")
    else:
        warn(f"  Personal-os templates dir not found at {templates_src}; "
             f"kit_scaffold_project will be unavailable until templates are present")

    # Start-of-day config.json. Shape per design §6.3 / §7.1; keep it
    # minimal and forward-compatible.
    cfg = {
        "version": "0.5.1",
        "personal_os_home": str(po_root),
        "foundry_home": str(foundry_home),
        "log_level": "INFO",
    }
    cfg_path = po_root / "config.json"
    cfg_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    info(f"  Personal-os config written: {cfg_path}")

    # Append-only events log placeholder.
    events_path = po_root / "events.jsonl"
    if not events_path.exists():
        events_path.touch()
    os.chmod(events_path, 0o644)
    info(f"  Touched events log: {events_path}")

    info(f"Personal-os subsystem installed at {po_root}")


def install_agents(foundry_home: Path, scope: str = ROOT_KIND_GLOBAL,
                   workspace: Path | None = None):
    """Deploy + reconcile persona files via the safe agent_reconcile engine.

    Replaces the v0.5.0 unconditional double-`shutil.copy2` (which silently
    overwrote/followed symlinks and never cleaned duplicates) with
    reconcile_and_deploy() (design §2/§3): deploy-before-delete, hash-verified
    ownership, backup-before-delete, fail-closed.

    Canonical roots per scope:
      - global (default): ~/.copilot/agents/ (MS auto-discovery) + the
        ${foundry_home}/agents/ bookkeeping root (persona-zoo reads it).
        Workspace agent files are NOT deployed (this kills the duplication that
        caused `2× bob`); a targeted workspace's agents dir is still RECONCILED
        to remove prior dupes.
      - workspace (opt-in): <ws>/.github/agents/ + bookkeeping; global is left
        intact (and a same-workspace dup is warned, never auto-deleted).

    The ~/.copilot/agents/ path is the v0.3.3 fix that surfaces personas in
    Copilot Chat for user-level-only installs.
    """
    summary = reconcile_and_deploy(foundry_home, scope, workspace)
    info(f"Agent reconcile ({summary['scope']} scope): "
         f"{summary['deployed']} deployed, {summary['cleaned']} duplicate(s) "
         f"cleaned, {summary['preserved']} preserved.")
    if summary["backups"]:
        info(f"  Backups written before {len(summary['backups'])} delete(s) "
             f"under .foundry-backup/")
    if summary["cleanup_failed"]:
        warn(f"  Dedup INCOMPLETE — {len(summary['cleanup_failed'])} file(s) "
             f"could not be removed (locked/UNC/perms): "
             f"{', '.join(summary['cleanup_failed'])}. Re-run after closing "
             f"VS Code / OneDrive sync to finish.")
    for w in summary["warnings"]:
        warn(f"  {w}")
    return summary


def install_skill_family(foundry_home: Path):
    """Copy the skill family to ~/.copilot/skills/ (Microsoft Agent Skills
    standardized global path).

    Microsoft announced 'Agent Skills in Visual Studio' on 2026-05-13 and
    standardized auto-discovery on .github/skills/, ~/.copilot/skills/,
    ~/.claude/skills/, and ~/.agents/skills/. Installing here lets VS
    Copilot and VS Code Copilot auto-discover the foundry skill family.

    Backward-compat: users upgrading from v0.1.x have content at
    ~/.vs-code-foundry/skills/vs-code-copilot-foundry/. After installing
    the new canonical location, we replace the legacy directory with a
    symlink to the new one so anyone with hand-coded absolute paths or
    custom MCP clients pointing at the old location keeps working. The
    symlink is temporary and documented as removable in v0.3.x.

    Windows note: symlink creation requires Developer Mode or admin.
    If the symlink call fails we emit a warning and continue — the new
    canonical location works regardless; the legacy symlink is convenience.
    """
    copilot_skills_dir = Path.home() / ".copilot" / "skills"
    copilot_skills_dir.mkdir(parents=True, exist_ok=True)
    new_dst = copilot_skills_dir / "vs-code-copilot-foundry"
    src = SOURCE_ROOT / "skills" / "vs-code-copilot-foundry"

    # Always install fresh content at the new canonical location.
    if new_dst.is_symlink():
        # Defensive: if someone manually pointed the canonical location at
        # something else, clear it before copytree.
        new_dst.unlink()
    elif new_dst.exists():
        shutil.rmtree(new_dst)
    shutil.copytree(src, new_dst)
    info(f"Installed skill family: {new_dst}")

    # Backward-compat symlink at the v0.1.x location. Skipped silently on
    # any OSError (Windows without Developer Mode, restrictive ACLs, etc.).
    legacy_parent = foundry_home / "skills"
    legacy = legacy_parent / "vs-code-copilot-foundry"
    try:
        legacy_parent.mkdir(parents=True, exist_ok=True)
        if legacy.is_symlink():
            # Already a symlink. If it points elsewhere, repoint to the
            # canonical location; otherwise leave alone (idempotent).
            try:
                if Path(os.readlink(legacy)).resolve() != new_dst.resolve():
                    legacy.unlink()
                    legacy.symlink_to(new_dst)
                    info(f"Updated backward-compat symlink: {legacy} -> {new_dst}")
                else:
                    info(f"Backward-compat symlink already current: {legacy}")
            except OSError as e:
                warn(f"Could not refresh backward-compat symlink {legacy}: {e}")
        elif legacy.exists():
            # Legacy directory with content -> migrate to symlink.
            info(f"Migrating v0.1.x skill location: {legacy} -> symlink")
            shutil.rmtree(legacy)
            legacy.symlink_to(new_dst)
        else:
            # Fresh install: create the symlink so anyone with hardcoded
            # paths into ~/.vs-code-foundry/skills/ keeps working.
            legacy.symlink_to(new_dst)
            info(f"Created backward-compat symlink: {legacy} -> {new_dst}")
    except OSError as e:
        # Most likely on Windows without Developer Mode + non-admin.
        # Foundry-server reads from the new canonical location, so install
        # remains functional; the legacy symlink is purely convenience.
        warn(f"Could not create backward-compat symlink at {legacy}: {e}")
        warn("  -> Foundry will work via the new ~/.copilot/skills/ path.")
        warn("  -> On Windows, enable Developer Mode to allow symlink creation.")


def install_workspace_skills_scaffold(workspace: Path):
    """Create <workspace>/.github/skills/ with a README pointing users to
    the Microsoft-standardized workspace-level skill discovery path.

    Idempotent: if README.md is already present we leave it alone.
    Mirrors install_workspace_agents() / .github/agents/ scaffold pattern.
    """
    skills_dir = workspace / ".github" / "skills"
    skills_dir.mkdir(parents=True, exist_ok=True)
    readme = skills_dir / "README.md"
    if readme.exists():
        info(f"Workspace skills scaffold already present: {skills_dir} (left alone)")
        return
    # Prefer the shipped template if present (single source of truth);
    # fall back to the embedded constant otherwise (defensive).
    template_path = SOURCE_ROOT / "templates" / ".github" / "skills" / "README.md"
    if template_path.exists():
        readme.write_text(template_path.read_text(encoding="utf-8"), encoding="utf-8")
    else:
        readme.write_text(WORKSPACE_SKILLS_README_TEMPLATE, encoding="utf-8")
    info(f"Created workspace skills scaffold: {skills_dir}")


def _deep_merge(base: dict, overlay: dict) -> dict:
    """Recursively merge ``overlay`` onto a copy of ``base`` (overlay wins).

    Nested dicts merge key-by-key; lists/scalars in the overlay replace the
    base value. Pure function — neither argument is mutated. Mirrors
    ``foundry_server.deep_merge`` so the installer and the running server agree
    on merge semantics (WP-0).
    """
    out = dict(base)
    for key, val in overlay.items():
        if key in out and isinstance(out[key], dict) and isinstance(val, dict):
            out[key] = _deep_merge(out[key], val)
        else:
            out[key] = val
    return out


def write_config(foundry_home: Path, enable_claude_bridge: bool,
                 workspace: Path = None, with_personal_os: bool = True):
    """Write ~/.vs-code-foundry/config.json, PRESERVING existing user values.

    Since v0.3.0, includes personal_os_home + personal_os_server_path keys when
    the personal-os subsystem is installed. Callers that opt OUT of personal-os
    (--no-personal-os) pass with_personal_os=False to omit those keys.

    WP-0 (v0.5) fix: a reinstall used to CLOBBER config.json unconditionally,
    erasing any hand-edited keys — most importantly the v0.5 ``model_roster``
    block, whose entire selling point is "models swap via one config edit".
    We now read the existing config (if any) and DEEP-MERGE the freshly-computed
    install defaults UNDER it, so user edits win at the leaf level while newly
    introduced keys are still filled in. ``installed_at`` is always refreshed to
    record the most recent install. Corrupt existing config -> treated as empty
    (a warning is logged) so the install still produces a valid file.
    """
    install_defaults = {
        "version": "0.5.1",
        "enable_claude_bridge": enable_claude_bridge,
        "codex_timeout_s": 600,
        "gemini_timeout_s": 600,
        "claude_timeout_s": 3600,
        "max_concurrent_jobs": 8,
        "task_db_path": str(foundry_home / "tasks.db"),
        "actions_log_path": str(foundry_home / "actions.jsonl"),
        "read_claude_skills": False,
    }
    if workspace:
        install_defaults["default_workspace"] = str(workspace)
    if with_personal_os:
        install_defaults["personal_os_home"] = str(foundry_home / "personal-os")
        install_defaults["personal_os_server_path"] = str(
            foundry_home / "personal-os" / "server" / "personal_os_server.py"
        )

    cfg_path = foundry_home / "config.json"
    existing: dict = {}
    if cfg_path.exists():
        try:
            existing = json.loads(cfg_path.read_text(encoding="utf-8"))
            if not isinstance(existing, dict):
                warn(f"Existing {cfg_path} is not a JSON object; ignoring it")
                existing = {}
        except Exception as e:
            warn(f"Could not parse existing {cfg_path} ({e}); writing fresh defaults")
            existing = {}

    # Deep-merge install defaults UNDER the existing user config: user leaf
    # values win, our defaults only fill gaps. Then stamp install metadata —
    # `version` + `installed_at` are install metadata (NOT user preferences), so
    # they are always re-stamped to reflect THIS install (an upgrade reinstall
    # over an old config must report the new version, not the user's old value).
    config = _deep_merge(install_defaults, existing)
    config["version"] = install_defaults["version"]
    config["installed_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    cfg_path.write_text(json.dumps(config, indent=2))
    if existing:
        info(f"Config preserved + merged: {cfg_path} "
             f"({len(existing)} existing key(s) retained)")
    else:
        info(f"Config written: {cfg_path}")


def _customize_mcp_template(template_path: Path, foundry_home: Path) -> dict:
    """Load the .vscode/mcp.json template and substitute platform-correct paths.

    Performs string substitution on the 6 placeholders defined in design §6.3:

        {{PYTHON_EXECUTABLE}}          -> sys.executable
        {{FOUNDRY_HOME}}               -> str(foundry_home)
        {{FOUNDRY_SERVER_PATH}}        -> foundry_home/server/foundry_server.py
        {{FOUNDRY_SERVER_WATCH_GLOB}}  -> foundry_home/server/**/*.py
        {{PERSONAL_OS_SERVER_PATH}}    -> foundry_home/personal-os/server/personal_os_server.py
        {{PERSONAL_OS_HOME}}           -> foundry_home/personal-os/

    Substitution is performed against the raw text BEFORE JSON-parsing so all
    occurrences in any field are replaced uniformly. The result is parsed into
    a dict and returned. R5: both server `command` entries become absolute
    paths to the running Python interpreter.
    """
    raw = template_path.read_text(encoding="utf-8")
    foundry_server_path = foundry_home / "server" / "foundry_server.py"
    foundry_watch = foundry_home / "server" / "**" / "*.py"
    personal_os_root = foundry_home / "personal-os"
    personal_os_server_path = personal_os_root / "server" / "personal_os_server.py"

    replacements = {
        "{{PYTHON_EXECUTABLE}}": sys.executable,
        "{{FOUNDRY_HOME}}": str(foundry_home),
        "{{FOUNDRY_SERVER_PATH}}": str(foundry_server_path),
        "{{FOUNDRY_SERVER_WATCH_GLOB}}": str(foundry_watch),
        "{{PERSONAL_OS_SERVER_PATH}}": str(personal_os_server_path),
        # PERSONAL_OS_HOME carries a trailing slash per design §6.3 so it
        # composes cleanly with downstream env-var concatenation.
        "{{PERSONAL_OS_HOME}}": str(personal_os_root) + os.sep,
    }
    # JSON-escape backslashes in path values BEFORE inserting them into the raw
    # template text — Windows paths contain backslashes, which JSON treats as
    # escape introducers. The template stores placeholders as plain JSON
    # strings, so each substituted value needs to be JSON-string-safe.
    for placeholder, value in replacements.items():
        raw = raw.replace(placeholder, value.replace("\\", "\\\\"))

    return json.loads(raw)


def _merge_mcp_into_existing(existing: dict, customized: dict) -> tuple[dict, str]:
    """Merge the customized two-server template into an existing mcp.json.

    Implements the 4-case matrix from design §6.4. Returns the merged dict and
    a short label describing the action taken (used by the caller for logging).

    Cases:
      - 'foundry-absent-personal-os-absent' -> wholesale replace with template
      - 'foundry-present-personal-os-absent' -> inject personal-os only
      - 'foundry-absent-personal-os-present' -> inject foundry only
      - 'both-present' -> no-op; caller should NOT write

    The 'both-present' case still returns the existing dict unchanged so callers
    don't crash on the assumption that something is always returned.
    """
    existing.setdefault("servers", {})
    has_foundry = "foundry" in existing["servers"]
    has_personal_os = "personal-os" in existing["servers"]

    if not has_foundry and not has_personal_os:
        # Wholesale replacement: take the entire customized template (servers,
        # inputs, $schema, comments). Preserves any UNRELATED top-level keys
        # the user may have added.
        for k, v in customized.items():
            existing[k] = v
        return existing, "neither-present"

    if has_foundry and not has_personal_os:
        existing["servers"]["personal-os"] = customized["servers"]["personal-os"]
        _merge_inputs(existing, customized)
        return existing, "foundry-present"

    if has_personal_os and not has_foundry:
        existing["servers"]["foundry"] = customized["servers"]["foundry"]
        _merge_inputs(existing, customized)
        return existing, "personal-os-present"

    # Both present: leave untouched. Caller decides whether to back up.
    return existing, "both-present"


def _merge_inputs(existing: dict, customized: dict) -> None:
    """De-duping merge of the top-level `inputs` array (by `id`)."""
    if "inputs" not in customized:
        return
    existing.setdefault("inputs", [])
    seen = {i.get("id") for i in existing["inputs"] if isinstance(i, dict)}
    for entry in customized["inputs"]:
        eid = entry.get("id") if isinstance(entry, dict) else None
        if eid is not None and eid in seen:
            continue
        existing["inputs"].append(entry)
        if eid is not None:
            seen.add(eid)


def install_workspace(workspace: Path, foundry_home: Path,
                      agent_scope: str = ROOT_KIND_GLOBAL):
    """Copy workspace templates into a project workspace.

    foundry_home is passed in so the .vscode/mcp.json template can be customized
    with the absolute path to foundry_server.py + the current Python interpreter.

    Always writes .vscode/mcp.json (both servers) + .github/copilot-instructions.md.
    Persona agent files are NOT written here (v0.5.1) — reconcile_and_deploy()
    owns them, and under the default --agent-scope global the workspace receives
    no agent files at all (the dedup fix). `agent_scope` gates only the
    .github/agents/README.md scaffold.
    """
    if not workspace.is_dir():
        err(f"Workspace path is not a directory: {workspace}")
        return False

    templates = SOURCE_ROOT / "templates"
    backup_dir = workspace / ".foundry-backup" / datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    pending_writes = []

    # AGENTS.md (don't overwrite if present — user may have project-specific content)
    if not (workspace / "AGENTS.md").exists():
        pending_writes.append(("AGENTS.md", templates / "AGENTS.md", workspace / "AGENTS.md"))
    else:
        warn(f"AGENTS.md exists in workspace — leaving untouched (foundry guidance not added)")

    # .vscode/mcp.json (merge if exists, otherwise create) — paths are customized
    # for BOTH foundry-server AND personal-os-server (design §6.4 — 4-case matrix).
    target_mcp = workspace / ".vscode" / "mcp.json"
    template_mcp_path = templates / ".vscode" / "mcp.json"
    customized_cfg = _customize_mcp_template(template_mcp_path, foundry_home)
    if target_mcp.exists():
        try:
            existing = json.loads(target_mcp.read_text())
            merged, action = _merge_mcp_into_existing(existing, customized_cfg)
            if action == "both-present":
                warn(".vscode/mcp.json: both foundry and personal-os entries "
                     "already exist — leaving untouched")
                # Belt-and-braces backup even on no-op, so a follow-up install
                # has a recovery point.
                backup_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(target_mcp, backup_dir / "mcp.json")
            else:
                # Backup before any write.
                backup_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(target_mcp, backup_dir / "mcp.json")
                target_mcp.write_text(json.dumps(merged, indent=2))
                if action == "neither-present":
                    info(f"Rewrote .vscode/mcp.json with both servers "
                         f"(backup: {backup_dir}/mcp.json)")
                elif action == "foundry-present":
                    info(f"Injected personal-os into existing .vscode/mcp.json "
                         f"(backup: {backup_dir}/mcp.json)")
                elif action == "personal-os-present":
                    info(f"Injected foundry into existing .vscode/mcp.json "
                         f"(backup: {backup_dir}/mcp.json)")
        except Exception as e:
            err(f"Failed to merge .vscode/mcp.json: {e}")
    else:
        target_mcp.parent.mkdir(parents=True, exist_ok=True)
        target_mcp.write_text(json.dumps(customized_cfg, indent=2))
        info(f"Wrote .vscode/mcp.json (customized with {sys.executable})")

    # .github/copilot-instructions.md
    target_inst = workspace / ".github" / "copilot-instructions.md"
    if target_inst.exists():
        warn(f".github/copilot-instructions.md exists — leaving untouched")
    else:
        pending_writes.append((
            ".github/copilot-instructions.md",
            templates / ".github" / "copilot-instructions.md",
            target_inst,
        ))

    # .github/agents/ — persona files are deployed by reconcile_and_deploy(),
    # NOT here (v0.5.1). Under the DEFAULT --agent-scope global the workspace
    # gets NO agent files (this is the dedup fix: global personas already
    # surface in every workspace, so a per-workspace copy was pure duplication
    # → `2× bob`). Under --agent-scope workspace, reconcile_and_deploy() writes
    # the persona set + we drop the agents README so the dir is self-describing.
    if agent_scope == ROOT_KIND_WORKSPACE:
        agents_readme = templates / ".github" / "agents" / "README.md"
        target_readme = workspace / ".github" / "agents" / "README.md"
        if agents_readme.exists() and not target_readme.exists():
            pending_writes.append((".github/agents/README.md", agents_readme, target_readme))

    # Execute pending writes
    for label, src, dst in pending_writes:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        info(f"Wrote {label}")

    return True


def smoke_test(foundry_home: Path, with_personal_os: bool = True) -> bool:
    """Run a basic initialize + tools/list + foundry_health round-trip.

    Foundry leg: 3-call JSON-RPC against foundry_server.py.
    Personal-os leg (when with_personal_os=True): invokes the installed
    smoke_runner.py against a temporary state dir to exercise all 14 KIT tools.
    Both legs must PASS for the overall smoke result to be True.
    """
    server = foundry_home / "server" / "foundry_server.py"
    if not server.exists():
        err(f"Server not installed at {server}")
        return False
    info("Running smoke test (foundry leg)...")
    requests = (
        '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25"}}\n'
        '{"jsonrpc":"2.0","id":2,"method":"tools/list"}\n'
        '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"foundry_health","arguments":{}}}\n'
    )
    try:
        result = subprocess.run(
            [sys.executable, "-u", str(server)],
            input=requests,
            capture_output=True, text=True, timeout=10,
            env={**os.environ, "FOUNDRY_HOME": str(foundry_home)},
        )
    except Exception as e:
        err(f"Smoke test exception: {e}")
        return False

    if result.returncode not in (0, -15):  # 0 or SIGTERM after stdin closed
        err(f"Smoke test exit code: {result.returncode}")
        err(f"stderr: {result.stderr[:500]}")
        return False

    lines = [l for l in result.stdout.strip().split("\n") if l.strip()]
    if len(lines) < 3:
        err(f"Smoke test: expected 3+ responses, got {len(lines)}")
        return False

    try:
        for i, line in enumerate(lines[:3]):
            obj = json.loads(line)
            if "error" in obj:
                err(f"Response {i+1} had error: {obj['error']}")
                return False
        info(f"Smoke test (foundry leg) passed: {len(lines)} responses, no errors")
    except Exception as e:
        err(f"Smoke test parsing failed: {e}")
        return False

    if not with_personal_os:
        return True

    # Personal-os leg: invoke the installed smoke_runner.
    po_server = foundry_home / "personal-os" / "server" / "personal_os_server.py"
    po_smoke = foundry_home / "personal-os" / "server" / "smoke_runner.py"
    if not po_server.exists() or not po_smoke.exists():
        err(f"Personal-os server or smoke runner missing under {foundry_home / 'personal-os'}")
        return False
    info("Running smoke test (personal-os leg)...")
    import tempfile
    # Force UTF-8 stdout/stderr in the child to avoid Windows cp1252
    # UnicodeEncodeError crashes when log lines contain em-dashes / smart
    # quotes (v0.3.2 fix). Belt-and-braces with smoke_runner.py's own
    # sys.stdout.reconfigure() call — either mechanism alone is sufficient.
    smoke_env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    with tempfile.TemporaryDirectory(prefix="foundry-po-smoke-") as smoke_state:
        try:
            po_result = subprocess.run(
                [sys.executable, "-u", str(po_smoke),
                 "--server-path", str(po_server),
                 "--state-dir", smoke_state],
                capture_output=True, text=True, timeout=90,
                env=smoke_env,
            )
        except Exception as e:
            err(f"Personal-os smoke exception: {e}")
            return False
    if po_result.returncode != 0:
        err(f"Personal-os smoke exit code: {po_result.returncode}")
        if po_result.stderr:
            err(f"stderr: {po_result.stderr[:500]}")
        if po_result.stdout:
            err(f"stdout: {po_result.stdout[:800]}")
        return False
    info("Smoke test (personal-os leg) passed")
    return True


def print_one_click_deeplink(foundry_home: Path):
    """Print the vscode:mcp/install?<json> deeplink for one-click install."""
    server = foundry_home / "server" / "foundry_server.py"
    config = {
        "name": "foundry",
        "type": "stdio",
        "command": sys.executable,
        "args": ["-u", str(server)],
    }
    from urllib.parse import quote
    encoded = quote(json.dumps(config))
    print()
    print("  ONE-CLICK INSTALL DEEPLINK (paste into VS Code's URL handler):")
    print(f"  vscode:mcp/install?{encoded}")
    print()


def main():
    # Tee console -> in-memory sink from the first line; init_install_log()
    # attaches the on-disk file once the foundry home is committed.
    _install_tees()
    parser = argparse.ArgumentParser(description="VS Code Foundry installer")
    parser.add_argument("--prefix", type=Path, default=None,
                        help="Foundry home directory (default: ~/.vs-code-foundry/)")
    parser.add_argument("--workspace", type=Path, default=None,
                        help="Workspace path for project-level install (skip to just install user-level)")
    parser.add_argument("--enable-claude-bridge", action="store_true",
                        help="Enable optional foundry_claude tool")
    parser.add_argument("--skip-smoke", action="store_true",
                        help="Don't run post-install smoke test")
    parser.add_argument("--yes", action="store_true",
                        help="Accept all defaults (non-interactive)")
    # Personal-os subsystem (v0.3.0 — design §7.1). Default ON. Use a
    # mutually-exclusive pair so callers can be explicit either way.
    po_group = parser.add_mutually_exclusive_group()
    po_group.add_argument("--with-personal-os", dest="with_personal_os",
                          action="store_true",
                          help="Install the personal-os subsystem (default ON).")
    po_group.add_argument("--no-personal-os", dest="with_personal_os",
                          action="store_false",
                          help="Opt out of the personal-os subsystem.")
    parser.set_defaults(with_personal_os=True)
    parser.add_argument("--migrate-legacy", action="store_true",
                        help="Auto-move ~/.vs-code-personal-os/ to "
                             "~/.vs-code-foundry/personal-os/ before install "
                             "(with timestamped backup if target exists).")
    # Agent deployment scope (v0.5.1 — design §0/§8). Default 'global': personas
    # land in ~/.copilot/agents/ (+ the bookkeeping root) and surface in EVERY
    # workspace, so the per-workspace .github/agents/ copy is NOT written (the
    # `2× bob` dedup fix). 'workspace' is opt-in for committed personas and
    # NEVER auto-deletes global. --no-workspace-agents is a readable alias that
    # forces 'global' (i.e. "do not put agent files in the workspace").
    scope_group = parser.add_mutually_exclusive_group()
    scope_group.add_argument("--agent-scope", dest="agent_scope",
                             choices=(ROOT_KIND_GLOBAL, ROOT_KIND_WORKSPACE),
                             default=ROOT_KIND_GLOBAL,
                             help="Where to deploy persona agent files: "
                                  "'global' (~/.copilot/agents/, default) or "
                                  "'workspace' (<ws>/.github/agents/, opt-in; "
                                  "never auto-deletes global).")
    scope_group.add_argument("--no-workspace-agents", dest="agent_scope",
                             action="store_const", const=ROOT_KIND_GLOBAL,
                             help="Alias for --agent-scope global (do not write "
                                  "agent files into the workspace).")
    parser.add_argument("--refresh-capabilities", action="store_true",
                        help="Surgical: re-scan the environment and rewrite "
                             "ONLY capabilities.json under the foundry home, "
                             "then exit. Skips all other install steps.")
    # Stale-workspace cleanup (v0.6 — design 2026-06-09). Default OFF. Under the
    # default global scope, when the install does NOT target the current repo's
    # workspace, removes hash-proven UNTRACKED foundry persona leftovers from the
    # nearest repo root's .github/agents/ (backed up first). This flag IS the
    # consent for non-interactive cleanup — --yes ALONE never cleans (CI footgun).
    parser.add_argument("--clean-stale-workspaces", dest="clean_stale_workspaces",
                        action="store_true",
                        help="Remove hash-proven UNTRACKED foundry persona "
                             "leftovers from the nearest repo root's "
                             ".github/agents/ under global scope (backed up "
                             "first; git-tracked files are always preserved). "
                             "Required for non-interactive cleanup; --yes alone "
                             "never cleans.")
    args = parser.parse_args()

    # --refresh-capabilities is a surgical no-install path: rescan + rewrite the
    # manifest ONLY, then exit. Resolves the foundry home from --prefix or the
    # default (NEVER mutates servers/agents/skills/config/workspace).
    if args.refresh_capabilities:
        home = args.prefix.resolve() if args.prefix else DEFAULT_FOUNDRY_HOME
        home.mkdir(parents=True, exist_ok=True)
        banner("Refreshing capabilities manifest")
        manifest = install_capabilities_manifest(home)
        print_tier_banner(manifest)
        sys.exit(0)

    # Legacy-state fail-fast must run BEFORE any filesystem mutation. Uses the
    # real $HOME, not args.prefix (the legacy dir lives under $HOME regardless
    # of where foundry installs).
    _detect_legacy_personal_os(Path.home(), migrate_legacy=args.migrate_legacy)

    banner("VS Code Foundry — Installer")
    print(f"  Source: {SOURCE_ROOT}")
    print(f"  Defaults: prefix={DEFAULT_FOUNDRY_HOME}, claude-bridge=off, smoke-test=on")
    print()

    # Q1: Foundry home
    if args.prefix:
        foundry_home = args.prefix.resolve()
    elif args.yes:
        foundry_home = DEFAULT_FOUNDRY_HOME
    else:
        path_str = ask("Foundry home directory", str(DEFAULT_FOUNDRY_HOME))
        foundry_home = Path(path_str).expanduser().resolve()

    # Q2: Workspace install
    if args.workspace:
        workspace = args.workspace.resolve()
    elif args.yes:
        workspace = None  # user-level only in non-interactive default
    else:
        do_ws = ask_yn("Install to current workspace?", default=True)
        if do_ws:
            ws_str = ask("Workspace path", str(Path.cwd()))
            workspace = Path(ws_str).expanduser().resolve()
        else:
            workspace = None

    # Q3: Claude bridge
    if args.enable_claude_bridge:
        enable_claude_bridge = True
    elif args.yes:
        enable_claude_bridge = False
    else:
        enable_claude_bridge = ask_yn("Enable optional Claude Code bridge (foundry_claude tool)?", default=False)

    # Q4: Run smoke test
    run_smoke = not args.skip_smoke
    if not args.yes and not args.skip_smoke:
        run_smoke = ask_yn("Run post-install smoke test?", default=True)

    # Confirm
    print()
    banner("Plan")
    print(f"  Foundry home:       {foundry_home}")
    print(f"  Workspace install:  {workspace if workspace else '(skip)'}")
    print(f"  Claude bridge:      {'enabled' if enable_claude_bridge else 'disabled (default)'}")
    print(f"  Personal-os:        {'install (default)' if args.with_personal_os else 'skip (--no-personal-os)'}")
    print(f"  Smoke test:         {'run' if run_smoke else 'skip'}")
    print()

    if not args.yes and not ask_yn("Proceed?", default=True):
        print("  Aborted.")
        sys.exit(0)

    # Open the on-disk install log now that the home + plan are committed. The
    # buffered preamble (banner, prompts, Plan) flushes into it on attach. The
    # PRE snapshot captures every agent-discovery dir BEFORE any deploy/reconcile
    # so a duplication source is diffable against the POST snapshot.
    log_path = init_install_log(foundry_home, args)
    if log_path:
        info(f"Install log: {log_path}")
    log_agent_discovery_snapshot("PRE-INSTALL (before reconcile)",
                                 foundry_home, workspace)

    # Prerequisites
    tools = check_prerequisites(want_claude=enable_claude_bridge)

    # User-level install
    banner("Installing user-level components")
    foundry_home.mkdir(parents=True, exist_ok=True)
    install_server(foundry_home)
    # Agent reconcile runs over ALL in-scope roots in one pass (global +
    # bookkeeping always; the current workspace's .github/agents/ too — deployed
    # under --agent-scope workspace, or reconciled-for-cleanup under the default
    # global scope). Passing `workspace` lets the engine remove a prior
    # per-workspace dup (the `2× bob` fix) even on a global-scope re-run.
    install_agents(foundry_home, scope=args.agent_scope, workspace=workspace)
    # Stale-workspace cleanup (v0.6, design 2026-06-09): a SEPARATE phase AFTER
    # install_agents, gated on global scope. Removes hash-proven UNTRACKED
    # foundry persona leftovers from the nearest repo root's .github/agents/
    # when this install does not target it. git-tracked files preserved; --yes
    # alone never cleans; bounded to the single nearest repo root.
    if args.agent_scope == ROOT_KIND_GLOBAL:
        stale = maybe_clean_stale_workspace(
            foundry_home, args.agent_scope, workspace,
            clean_flag=args.clean_stale_workspaces, assume_yes=args.yes)
        _report_stale_cleanup(stale)
    # POST snapshot: what each Copilot-scanned dir holds after deploy+reconcile.
    # Diff against the PRE snapshot to see exactly what changed (and what stale /
    # colliding copies survived in dirs the reconcile does not own).
    log_agent_discovery_snapshot("POST-RECONCILE (after agent deploy)",
                                 foundry_home, workspace)
    install_skill_family(foundry_home)
    if args.with_personal_os:
        install_personal_os_server(foundry_home)
    else:
        info("Personal-os subsystem skipped (--no-personal-os).")
    write_config(foundry_home, enable_claude_bridge=enable_claude_bridge,
                 workspace=workspace, with_personal_os=args.with_personal_os)

    # Capability scan + manifest write at install end (design §4 / FLOW-007).
    # The shared foundry_env scanner produces the schema-v1 manifest; the
    # server's first-start scan is the fallback if this leg ever fails to persist.
    capability_manifest = install_capabilities_manifest(foundry_home)

    # Workspace install (mcp.json + copilot-instructions; agent files already
    # handled by the reconcile pass above, gated on --agent-scope).
    if workspace:
        banner(f"Installing workspace components in {workspace}")
        install_workspace(workspace, foundry_home, agent_scope=args.agent_scope)
        install_workspace_skills_scaffold(workspace)

    # Smoke test
    if run_smoke:
        banner("Smoke test")
        if not smoke_test(foundry_home, with_personal_os=args.with_personal_os):
            err("Smoke test FAILED. Review errors above. Foundry files are installed but server may not be functional.")
            sys.exit(4)

    # Capability tier verdict banner (design §4 — Tier-0 wording is POSITIVE).
    print_tier_banner(capability_manifest)

    # Done
    banner("Install complete")
    print(f"  Installed at:       {foundry_home}")
    if workspace:
        print(f"  Workspace ready:    {workspace}")
        print()
        print("  Next steps:")
        print(f"    1. Open the workspace in VS Code: code {workspace}")
        print("    2. Start Copilot Chat (Ctrl+Alt+I / ⌃⌘I)")
        print("    3. Pick a model from the dropdown (Claude Opus 4.8 recommended)")
        print("    4. Type: @foundry health")
    else:
        print()
        print("  User-level only install. To enable a workspace, run:")
        print(f"    python3 {SCRIPT_DIR / 'install-workspace.py'} <workspace-path>")
        print("  Or re-run this installer with --workspace.")
        if args.with_personal_os:
            print()
            print("  NOTE — KIT tools require a workspace MCP registration:")
            print("    Personas (@foundry, @forge, @bob, @alf, @pa, @kit) are now")
            print("    discoverable in Copilot Chat globally, BUT the @kit tool")
            print("    surface (kit_health, kit_status, kit_task_*, kit_outbox_*,")
            print("    kit_inbox_*, etc.) needs personal-os-server registered in")
            print("    a workspace's .vscode/mcp.json. Until then, @kit will appear")
            print("    in @-autocomplete but its tools will fail with 'unknown tool'.")
            print("    Wire any workspace by re-running with --workspace <path>.")

    print_one_click_deeplink(foundry_home)

    print("  Foundry is installed. ~/.claude/ was not modified at any step.")

    if log_path:
        print()
        print(f"  Install log saved: {log_path}")
        print("  (Attach this file when reporting an install / agent-"
              "duplication issue — it records the environment, every step, and")
        print("   a before/after listing of all agent-discovery directories.)")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n  Aborted (Ctrl-C).")
        sys.exit(130)
