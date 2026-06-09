#!/usr/bin/env python3
"""
foundry-server — MCP server for VS Code Foundry.

Implements the Model Context Protocol (2025-11-25 spec) over JSON-RPC 2.0 stdio.
Provides 15 tools (12 logical + 4 task_* CRUD) for orchestrating the foundry
forge -> bob -> alf -> pa cascade inside VS Code Copilot Chat.

Transport: raw stdio JSON-RPC 2.0 (matches pa-server pattern; no SDK dependency).
Stdlib-only — no pip install required.

Usage:
    python3 foundry_server.py                   # workspace from FOUNDRY_WORKSPACE or CWD
    FOUNDRY_WORKSPACE=/path python3 foundry_server.py
"""

import hashlib
import json
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import threading
import time
import traceback
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

# foundry_env ships beside this server file (deployed by the installer to
# <home>/server/). In the repo checkout it sits in the same directory. Import it
# directly; if the import path is unusual (e.g. invoked from elsewhere), fall
# back to inserting our own directory onto sys.path. R8: stdlib-only module.
try:
    import foundry_env
except ImportError:  # pragma: no cover - defensive path-insert fallback
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import foundry_env

# roster ships beside this server file too (deployed by the installer to
# <home>/server/). Same import discipline as foundry_env. R8: stdlib-only.
# Provides the perspective-plan resolver for the perspective_policy sibling key
# (v0.5; the frozen recommended_routing contract is untouched).
try:
    import roster
except ImportError:  # pragma: no cover - defensive path-insert fallback
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import roster

VERSION = "0.5.1"
PROTOCOL_VERSION = "2025-11-25"
FOUNDRY_HOME_DEFAULT = Path.home() / ".vs-code-foundry"

# Schema version of the foundry_capabilities tool RESPONSE shape (distinct from
# the manifest schema_version in foundry_env). Bumped on a breaking response
# shape change so personas can detect a mismatch and fall to the floor (E11).
ROUTING_SCHEMA_VERSION = 1


# ---------------------------------------------------------------------------
# Workspace + config resolution
# ---------------------------------------------------------------------------

def resolve_workspace() -> Path:
    """Resolve workspace path from $FOUNDRY_WORKSPACE or CWD."""
    if env := os.environ.get("FOUNDRY_WORKSPACE"):
        ws = Path(env).resolve()
    else:
        ws = Path.cwd().resolve()
    ws.mkdir(parents=True, exist_ok=True)
    return ws


def resolve_foundry_home() -> Path:
    """Resolve Foundry home (config + DB + agents + server install location)."""
    if env := os.environ.get("FOUNDRY_HOME"):
        home = Path(env).resolve()
    else:
        home = FOUNDRY_HOME_DEFAULT
    home.mkdir(parents=True, exist_ok=True)
    return home


def workspace_id_from_path(ws: Path) -> str:
    """Derive a stable workspace ID."""
    return hashlib.sha256(str(ws).encode()).hexdigest()[:12]


def deep_merge(base: dict, overlay: dict) -> dict:
    """Recursively merge ``overlay`` onto a copy of ``base``.

    Leaf values in ``overlay`` win; nested dicts are merged key-by-key rather
    than wholesale-replaced. This is what lets a *partial* user ``config.json``
    (e.g. one that only overrides ``model_roster.lead_default``) survive without
    erasing the rest of a nested default block — the shallow ``dict.update``
    this replaces would have dropped every sibling key under a touched nested
    dict (WP-0; the v0.5 ``model_roster`` is the motivating nested block).

    Lists and scalars are NOT deep-merged — an overlay list/scalar replaces the
    base value at that key (callers wanting list-append semantics must do so
    explicitly). Pure function: neither argument is mutated.
    """
    out = dict(base)
    for key, val in overlay.items():
        if (
            key in out
            and isinstance(out[key], dict)
            and isinstance(val, dict)
        ):
            out[key] = deep_merge(out[key], val)
        else:
            out[key] = val
    return out


def load_config(home: Path) -> dict:
    """Load ~/.vs-code-foundry/config.json deep-merged over the defaults."""
    cfg_path = home / "config.json"
    defaults = {
        "enable_claude_bridge": False,
        "codex_timeout_s": 600,
        "gemini_timeout_s": 600,
        "claude_timeout_s": 3600,
        "max_concurrent_jobs": 8,
        "task_db_path": str(home / "tasks.db"),
        "actions_log_path": str(home / "actions.jsonl"),
    }
    if cfg_path.exists():
        try:
            user_cfg = json.loads(cfg_path.read_text())
            # Deep-merge (NOT dict.update) so a nested user block such as
            # model_roster is merged key-by-key instead of erasing defaulted
            # siblings (WP-0 prereq fix).
            defaults = deep_merge(defaults, user_cfg)
        except Exception as e:
            _log(f"WARN: failed to load {cfg_path}: {e}; using defaults")
    return defaults


def _log(msg: str):
    """Log to stderr — stdout is the JSON-RPC transport."""
    sys.stderr.write(f"[foundry-server] {msg}\n")
    sys.stderr.flush()


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _check_cli(name: str, version_flag: str = "--version") -> dict:
    """Check whether a CLI binary is available + version."""
    try:
        path = shutil.which(name)
        if not path:
            return {"available": False, "path": None, "version": None}
        result = subprocess.run(
            [name, version_flag],
            capture_output=True, text=True, timeout=5,
        )
        version = (result.stdout or result.stderr).strip().split("\n")[0][:120]
        return {"available": result.returncode == 0, "path": path, "version": version}
    except Exception as e:
        return {"available": False, "path": shutil.which(name), "version": None, "error": str(e)}


# ---------------------------------------------------------------------------
# Task store (SQLite, mirrors pa-server schema subset)
# ---------------------------------------------------------------------------

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT,
    status TEXT DEFAULT 'new'
        CHECK(status IN ('new','designed','executing','blocked','done','failed','cancelled')),
    priority TEXT DEFAULT 'medium'
        CHECK(priority IN ('critical','high','medium','low')),
    assigned_agent TEXT,
    tags TEXT,
    created_at TEXT DEFAULT (datetime('now')),
    updated_at TEXT DEFAULT (datetime('now')),
    completed_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_tasks_ws_status ON tasks(workspace_id, status);
CREATE INDEX IF NOT EXISTS idx_tasks_priority ON tasks(workspace_id, priority);
"""


def init_db(db_path: Path) -> sqlite3.Connection:
    """Create/open SQLite DB with schema."""
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript(SCHEMA_SQL)
    conn.commit()
    return conn


# ---------------------------------------------------------------------------
# Job manager (subprocess + thread watcher)
# ---------------------------------------------------------------------------

@dataclass
class Job:
    id: str
    kind: str
    cmd: list
    cwd: str
    status: str = "pending"  # pending / running / succeeded / failed / cancelled
    started_at: float = 0.0
    ended_at: float = 0.0
    output_lines: list = field(default_factory=list)
    error_lines: list = field(default_factory=list)
    exit_code: Optional[int] = None
    process: Optional[subprocess.Popen] = None
    timeout_s: int = 600
    title: str = ""
    stdin_data: Optional[str] = None  # passed to communicate(input=...) by _watch

    def to_dict(self) -> dict:
        return {
            "job_id": self.id,
            "kind": self.kind,
            "title": self.title,
            "status": self.status,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "duration_s": (self.ended_at or time.time()) - self.started_at if self.started_at else 0,
            "exit_code": self.exit_code,
            "stdout_tail": "\n".join(self.output_lines[-100:]),
            "stderr_tail": "\n".join(self.error_lines[-100:]),
        }


class JobManager:
    """Tracks subprocess jobs. Thread-safe."""

    def __init__(self, max_concurrent: int = 8):
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        self.max_concurrent = max_concurrent

    def _active_count(self) -> int:
        with self._lock:
            return sum(1 for j in self._jobs.values() if j.status == "running")

    def spawn(self, kind: str, cmd: list, cwd: str,
              stdin: Optional[str] = None,
              env: Optional[dict] = None,
              timeout_s: int = 600,
              title: str = "") -> Job:
        if self._active_count() >= self.max_concurrent:
            raise RuntimeError(
                f"Job concurrency limit reached ({self.max_concurrent}); "
                f"cancel a running job or wait")
        job_id = f"task-{uuid.uuid4().hex[:12]}"
        job = Job(id=job_id, kind=kind, cmd=cmd, cwd=cwd,
                  timeout_s=timeout_s, title=title or kind)
        try:
            proc = subprocess.Popen(
                cmd, cwd=cwd,
                stdin=subprocess.PIPE if stdin else subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, env=env,
            )
        except FileNotFoundError as e:
            job.status = "failed"
            job.error_lines.append(f"Command not found: {cmd[0]} ({e})")
            job.started_at = time.time()
            job.ended_at = time.time()
            job.exit_code = 127
            with self._lock:
                self._jobs[job_id] = job
            return job

        job.process = proc
        job.status = "running"
        job.started_at = time.time()
        # Defer the stdin write to _watch via communicate(input=...). Writing
        # then closing stdin here races with the watcher's communicate() call,
        # which raises ValueError: I/O operation on closed file. communicate()
        # writes input atomically and is the stdlib-blessed pattern.
        job.stdin_data = stdin  # may be None — communicate() handles None correctly

        threading.Thread(target=self._watch, args=(job,), daemon=True).start()
        with self._lock:
            self._jobs[job_id] = job
        return job

    def _watch(self, job: Job):
        try:
            stdout, stderr = job.process.communicate(input=job.stdin_data, timeout=job.timeout_s)
            job.output_lines = stdout.splitlines() if stdout else []
            job.error_lines = stderr.splitlines() if stderr else []
            job.exit_code = job.process.returncode
            job.status = "succeeded" if job.exit_code == 0 else "failed"
        except subprocess.TimeoutExpired:
            try:
                job.process.kill()
                job.process.communicate(timeout=5)
            except Exception:
                pass
            job.status = "failed"
            job.error_lines.append(f"Timeout after {job.timeout_s}s")
        except Exception as e:
            job.status = "failed"
            job.error_lines.append(f"Watcher error: {e}")
        finally:
            job.ended_at = time.time()

    def status(self, job_id: str) -> dict:
        with self._lock:
            job = self._jobs.get(job_id)
        if not job:
            return {"error": f"Unknown job: {job_id}"}
        return job.to_dict()

    def list_active(self) -> list:
        with self._lock:
            return [j.to_dict() for j in self._jobs.values() if j.status == "running"]

    def cancel(self, job_id: str) -> dict:
        with self._lock:
            job = self._jobs.get(job_id)
        if not job:
            return {"error": f"Unknown job: {job_id}"}
        if job.status != "running":
            return {"error": f"Job not running (status={job.status})"}
        try:
            job.process.send_signal(signal.SIGTERM)
            time.sleep(0.5)
            if job.process.poll() is None:
                job.process.kill()
        except Exception as e:
            job.error_lines.append(f"Cancel error: {e}")
        job.status = "cancelled"
        return job.to_dict()


# ---------------------------------------------------------------------------
# Skill registry (reads ~/.copilot/skills/ optionally ~/.claude/skills/)
# ---------------------------------------------------------------------------

class SkillRegistry:
    """Enumerates skills in the Microsoft Agent Skills standardized global
    path (`~/.copilot/skills/`) and (opt-in) `~/.claude/skills/`.

    Path standardization in v0.2.0 — Microsoft announced "Agent Skills in
    Visual Studio" on 2026-05-13 and standardized auto-discovery on
    `.github/skills/`, `~/.copilot/skills/`, `~/.claude/skills/`, and
    `~/.agents/skills/`. Foundry's skill family relocated from the previous
    `~/.vs-code-foundry/skills/` to `~/.copilot/skills/` so VS Copilot, VS
    Code Copilot, and any agentskills.io-conformant client can auto-discover
    it natively. The `foundry_home` arg is no longer used for skill
    enumeration — only state files (tasks.db, actions.jsonl, config.json)
    live under `~/.vs-code-foundry/`.

    The Claude-skills opt-in is per-call (`include_claude=True` on `list()`),
    NOT a constructor flag — per AGENTS.md R2, reading ~/.claude/skills/
    requires BOTH a config flag AND an explicit caller request. The config-flag
    side of that dual-opt-in is enforced by the tool layer (see
    `FoundryTools.foundry_skill_list`), not here.
    """

    def __init__(self, foundry_home: Path):
        # The foundry-installed family lives in the MS-standardized global path,
        # alongside any other Copilot skills the user may have. `foundry_home`
        # is kept on the signature for compatibility with v0.1.x callers but is
        # no longer consulted for skill enumeration.
        self.copilot_skills_root = Path.home() / ".copilot" / "skills"
        self.claude_skills_root = Path.home() / ".claude" / "skills"

    def list(self, family_filter: Optional[str] = None,
             include_claude: bool = False) -> list:
        skills = []
        for root in self._roots(include_claude):
            if not root.exists():
                continue
            for skill_dir in sorted(root.iterdir()):
                if not skill_dir.is_dir():
                    continue
                skill_md = skill_dir / "SKILL.md"
                if not skill_md.exists():
                    continue
                name, desc = self._parse_frontmatter(skill_md)
                if family_filter and not name.startswith(family_filter):
                    continue
                skills.append({
                    "name": name,
                    "description": desc,
                    "path": str(skill_md),
                    "source": "copilot" if root == self.copilot_skills_root else "claude",
                })
        return skills

    def _roots(self, include_claude: bool = False) -> list:
        roots = [self.copilot_skills_root]
        if include_claude:
            roots.append(self.claude_skills_root)
        return roots

    @staticmethod
    def _parse_frontmatter(path: Path) -> tuple[str, str]:
        import re
        txt = path.read_text(encoding="utf-8", errors="replace")[:4096]
        name_m = re.search(r"^name:\s*(.+)$", txt, re.MULTILINE)
        desc_m = re.search(r"^description:\s*(.+)$", txt, re.MULTILINE)
        return (
            name_m.group(1).strip() if name_m else path.parent.name,
            desc_m.group(1).strip() if desc_m else "",
        )


# ---------------------------------------------------------------------------
# Tool schemas (16 visible — 17 incl. the opt-in foundry_claude bridge; R4 cap 25).
# foundry_claude is hidden from tools/list unless enable_claude_bridge=true.
# ---------------------------------------------------------------------------

TOOL_SCHEMAS = {
    "foundry_health": {
        "name": "foundry_health",
        "description": "Health check. Returns version + backends (codex/gemini/claude availability) + active job count + skill count. Always probes LIVE (never cached) — subprocess auth/network state changes across sessions.",
        "annotations": {"readOnlyHint": True, "idempotentHint": True},
        "inputSchema": {"type": "object", "properties": {}},
    },
    "foundry_capabilities": {
        "name": "foundry_capabilities",
        "description": (
            "Environment-adaptive routing hint for the cascade. Returns the "
            "first-run capabilities manifest hint, per-process LIVE probes, "
            "live-recomputed recommended routing (codex/gemini lanes when "
            "available, else native subagent floor), the manual refresh "
            "command, and (v0.5) a perspective_policy sibling: a "
            "(stance, model, angle) fan-out plan sized by the optional "
            "`complexity` arg (trivial/simple/medium/complex). The frozen "
            "recommended_routing contract is unchanged. The manifest is a "
            "presence hint, NOT a routing authority, and NEVER contains "
            "secrets/auth state (R14)."
        ),
        "annotations": {"readOnlyHint": True, "idempotentHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {
                "complexity": {
                    "type": "string",
                    "enum": ["trivial", "simple", "medium", "complex"],
                    "description": (
                        "Caller-self-classified task complexity that sizes the "
                        "perspective_policy fan-out. Optional; defaults to "
                        "'medium' when omitted. Does not affect recommended_routing."
                    ),
                }
            },
        },
    },
    "foundry_design": {
        "name": "foundry_design",
        "description": "Run a design exploration. Spawns codex (challenger) + gemini (analyst) in parallel and aggregates. Returns a Task handle (long-running). Use foundry_status to poll.",
        "annotations": {"readOnlyHint": False, "destructiveHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "task": {"type": "string", "description": "What needs designing"},
                "complexity": {"type": "string", "enum": ["simple", "medium", "complex", "auto"]},
                "project_root": {"type": "string", "description": "Absolute path to project root"},
            },
            "required": ["task"],
        },
    },
    "foundry_execute": {
        "name": "foundry_execute",
        "description": "Execute an approved design. Either delegates to the optional Claude bridge (if enabled) or returns a structured WP-list for the calling agent to execute via VS Code tools. Returns a Task handle.",
        "annotations": {"readOnlyHint": False, "destructiveHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {
                "design_path": {"type": "string", "description": "Path to approved design doc"},
                "project_root": {"type": "string"},
            },
            "required": ["design_path"],
        },
    },
    "foundry_review": {
        "name": "foundry_review",
        "description": "Run an alf-style review. Target can be a file/directory path, a URL, or a skill name. Returns a Task handle.",
        "annotations": {"readOnlyHint": False, "destructiveHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "target_type": {"type": "string", "enum": ["skill", "code", "url", "dependency"]},
                "target_path": {"type": "string"},
                "focus": {"type": "string", "description": "Optional review focus (security, performance, staleness, etc.)"},
            },
            "required": ["target_type", "target_path"],
        },
    },
    "foundry_codex": {
        "name": "foundry_codex",
        "description": "Delegate to Codex CLI (GPT-5.4). One-shot subprocess. Use kind=adversarial-review for challenger, kind=research for grounded research, kind=rescue for stuck-state escalation.",
        "annotations": {"readOnlyHint": False, "destructiveHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
                "kind": {"type": "string", "enum": ["adversarial-review", "review", "research", "rescue"]},
                "project_root": {"type": "string"},
            },
            "required": ["prompt"],
        },
    },
    "foundry_gemini": {
        "name": "foundry_gemini",
        "description": "Delegate to Gemini CLI (Gemini 3.1 Pro). One-shot subprocess with the canonical OAuth host directive. Use for 1M-context codebase review, Google-Search-grounded research, multi-methodology brainstorming.",
        "annotations": {"readOnlyHint": False, "destructiveHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
                "kind": {"type": "string", "enum": ["analyst", "research", "brainstorm", "review"]},
                "project_root": {"type": "string"},
            },
            "required": ["prompt"],
        },
    },
    "foundry_claude": {
        "name": "foundry_claude",
        "description": "OPT-IN: Delegate to Claude CLI. Disabled by default. Enable via ~/.vs-code-foundry/config.json. Spawns 'claude -p --output-format json' subprocess. Use for the user's existing Claude-side workflow (contract-driven gates, etc.).",
        "annotations": {"readOnlyHint": False, "destructiveHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
                "agent": {"type": "string", "description": "Optional --agent name (e.g., 'bob', 'forge')"},
                "project_root": {"type": "string"},
            },
            "required": ["prompt"],
        },
    },
    "foundry_status": {
        "name": "foundry_status",
        "description": "Get status of a job by handle. Returns stdout/stderr tails, exit code, duration.",
        "annotations": {"readOnlyHint": True, "idempotentHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {"job_id": {"type": "string"}},
            "required": ["job_id"],
        },
    },
    "foundry_cancel": {
        "name": "foundry_cancel",
        "description": "Cancel a running job. Sends SIGTERM, then SIGKILL after 500ms if still alive.",
        "annotations": {"readOnlyHint": False, "destructiveHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {"job_id": {"type": "string"}},
            "required": ["job_id"],
        },
    },
    "foundry_skill_list": {
        "name": "foundry_skill_list",
        "description": "Enumerate available skills in ~/.copilot/skills/ (Microsoft Agent Skills standardized global path). If 'include_claude' is true (and user has opted in via config), also reads ~/.claude/skills/ (read-only).",
        "annotations": {"readOnlyHint": True, "idempotentHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {
                "family": {"type": "string", "description": "Optional name-prefix filter"},
                "include_claude": {"type": "boolean", "description": "Also list ~/.claude/skills/ (opt-in)"},
            },
        },
    },
    "foundry_skill_invoke": {
        "name": "foundry_skill_invoke",
        "description": "Invoke a skill via a delegated CLI session. Routes to codex/gemini/claude depending on skill family + config. Returns a Task handle.",
        "annotations": {"readOnlyHint": False, "destructiveHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "skill_name": {"type": "string"},
                "args": {"type": "string", "description": "Free-form arguments to pass"},
                "engine": {"type": "string", "enum": ["codex", "gemini", "claude"], "description": "Which CLI to drive (default: codex)"},
            },
            "required": ["skill_name"],
        },
    },
    "foundry_log_action": {
        "name": "foundry_log_action",
        "description": "Append an action entry to ~/.vs-code-foundry/actions.jsonl. Use for state transitions, decisions, external-system links.",
        "annotations": {"readOnlyHint": False, "destructiveHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string"},
                "agent": {"type": "string"},
                "task_id": {"type": "integer"},
                "skill": {"type": "string"},
                "result": {"type": "string"},
                "artifacts": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["action"],
        },
    },
    "foundry_task_create": {
        "name": "foundry_task_create",
        "description": "Create a new task in the local SQLite store.",
        "annotations": {"readOnlyHint": False, "destructiveHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "description": {"type": "string"},
                "priority": {"type": "string", "enum": ["critical", "high", "medium", "low"]},
                "tags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["title"],
        },
    },
    "foundry_task_list": {
        "name": "foundry_task_list",
        "description": "List tasks. Filter by status, priority, or workspace.",
        "annotations": {"readOnlyHint": True, "idempotentHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {
                "status": {"type": "string"},
                "priority": {"type": "string"},
                "limit": {"type": "integer"},
            },
        },
    },
    "foundry_task_get": {
        "name": "foundry_task_get",
        "description": "Get full task details by id.",
        "annotations": {"readOnlyHint": True, "idempotentHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {"id": {"type": "integer"}},
            "required": ["id"],
        },
    },
    "foundry_task_update": {
        "name": "foundry_task_update",
        "description": "Update fields on an existing task. Only provided fields change.",
        "annotations": {"readOnlyHint": False, "destructiveHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {"type": "integer"},
                "status": {"type": "string", "enum": ["new", "designed", "executing", "blocked", "done", "failed", "cancelled"]},
                "priority": {"type": "string"},
                "description": {"type": "string"},
                "assigned_agent": {"type": "string"},
            },
            "required": ["id"],
        },
    },
}


# ---------------------------------------------------------------------------
# FoundryTools — one method per tool
# ---------------------------------------------------------------------------

class FoundryTools:
    def __init__(self, workspace: Path, foundry_home: Path, config: dict,
                 jobs: JobManager, skills: SkillRegistry,
                 conn: sqlite3.Connection):
        self.workspace = workspace
        self.workspace_id = workspace_id_from_path(workspace)
        self.foundry_home = foundry_home
        self.config = config
        self.jobs = jobs
        self.skills = skills
        self.conn = conn
        # Per-process live-probe cache for foundry_capabilities. We probe ONCE
        # per server process (the first capability call pays one live round,
        # ≈ today's foundry_health), then reuse the result — the cascade only
        # consults this once per session at fan-out moments (design §7). This is
        # distinct from foundry_health, which intentionally probes LIVE every
        # call (pa rule: subprocess auth/network state changes across sessions).
        self._live_probe_cache: Optional[dict[str, dict[str, Any]]] = None
        self._live_probe_lock = threading.Lock()

    # ---------- Read-only / fast ----------

    def foundry_health(self, params: dict) -> dict:
        backends = {
            "codex": _check_cli("codex"),
            "gemini": _check_cli("gemini"),
            "claude": _check_cli("claude") if self.config.get("enable_claude_bridge") else {
                "available": False,
                "disabled": True,
                "reason": "claude bridge not enabled in config.json (set enable_claude_bridge=true)",
            },
        }
        return {
            "ok": True,
            "version": VERSION,
            "protocol": PROTOCOL_VERSION,
            "workspace": str(self.workspace),
            "workspace_id": self.workspace_id,
            "foundry_home": str(self.foundry_home),
            "backends": backends,
            "active_jobs": len(self.jobs.list_active()),
            "skill_count": len(self.skills.list()),
            "config": {
                "enable_claude_bridge": self.config.get("enable_claude_bridge", False),
                "max_concurrent_jobs": self.config.get("max_concurrent_jobs", 8),
            },
            "timestamp": _now_iso(),
        }

    def _live_probes(self) -> dict[str, dict[str, Any]]:
        """Probe the binaries LIVE, cached once per server process.

        The first capability call pays one bounded probe round (foundry_env's
        2s/binary); subsequent calls reuse the cache. Thread-safe (the daemon
        first-start scan and a tool call may race). NEVER raises — foundry_env's
        probes degrade to available:False on any error.
        """
        with self._live_probe_lock:
            if self._live_probe_cache is None:
                self._live_probe_cache = foundry_env.probe_all()
            return self._live_probe_cache

    def _recommended_routing(self, tools: dict[str, dict[str, Any]]) -> dict:
        """Recompute routing from LIVE probes (handles installed-but-logged-out).

        Each lane resolves to the external CLI tool when live-available, else to
        the native subagent floor worker. design §4: routing follows live probes,
        not the cached manifest, so a stale manifest never mis-routes.
        """
        def avail(name: str) -> bool:
            return bool((tools.get(name) or {}).get("available"))

        codex_live = avail("codex")
        # gemini retires 2026-06-18; agy is its successor — either satisfies the
        # analyst lane's external-CLI path.
        gemini_live = avail("gemini") or avail("agy")
        return {
            "design_challenge": (
                "foundry_codex" if codex_live else "native_subagent:challenger"
            ),
            "analyst": (
                "foundry_gemini" if gemini_live else "native_subagent:analyst"
            ),
        }

    def _perspective_policy(self, live_probes: dict[str, dict[str, Any]],
                            params: dict) -> dict:
        """Project a perspective plan from the roster + live probes (v0.5, §4).

        A SIBLING of recommended_routing — strictly additive; the frozen 2-key
        recommended_routing contract is never touched. Pure projection from
        (static roster file + live probes + a caller-supplied complexity), so
        readOnlyHint/idempotency stay honest: the same inputs always yield the
        same plan. The complexity is taken from params (the coordinator
        self-classifies and passes it, mirroring §2/§4); absent/invalid ->
        roster.resolve_perspectives normalizes it to "medium".
        """
        complexity = params.get("complexity", "medium")
        if not isinstance(complexity, str):
            complexity = "medium"
        model_roster = roster.read_roster(self.foundry_home)
        return roster.resolve_perspectives(complexity, model_roster, live_probes)

    def foundry_capabilities(self, params: dict) -> dict:
        """Read-only environment-adaptive routing hint (design §3 C2 / §4).

        Returns the manifest hint (read via foundry_env.read_manifest — a safe
        default while the first-start scan is in flight), per-process LIVE
        probes, routing recomputed from those live probes, the manual refresh
        command, the routing-schema version, and (v0.5) the perspective_policy
        sibling — a (stance, model, angle) fan-out plan sized by the caller's
        complexity. Pure read — no side effects. recommended_routing is FROZEN.
        """
        manifest_hint = foundry_env.read_manifest(self.foundry_home)
        live_probes = self._live_probes()
        refresh_command = (
            f"{sys.executable} "
            f"{self.foundry_home / 'server' / 'refresh_capabilities.py'}"
        )
        return {
            "manifest_hint": manifest_hint,
            "live_probes": live_probes,
            "recommended_routing": self._recommended_routing(live_probes),
            "refresh_command": refresh_command,
            "routing_schema": ROUTING_SCHEMA_VERSION,
            # v0.5 SIBLING — additive only. Personas read this to size + dispatch
            # the (stance, model, angle) fan-out; recommended_routing above is
            # byte-identical to its frozen v0.4 form (Codex C1 regression guard).
            "perspective_policy": self._perspective_policy(live_probes, params),
        }

    def foundry_status(self, params: dict) -> dict:
        return self.jobs.status(params["job_id"])

    def foundry_cancel(self, params: dict) -> dict:
        return self.jobs.cancel(params["job_id"])

    def foundry_skill_list(self, params: dict) -> dict:
        family = params.get("family")
        # Dual-opt-in per AGENTS.md R2: caller asks AND config permits.
        # Both must be true to read ~/.claude/skills/.
        include_claude = (
            bool(params.get("include_claude", False))
            and bool(self.config.get("read_claude_skills", False))
        )
        skills = self.skills.list(family_filter=family, include_claude=include_claude)
        return {"skills": skills, "count": len(skills)}

    def foundry_log_action(self, params: dict) -> dict:
        log_path = Path(self.config["actions_log_path"])
        entry = {
            "timestamp": _now_iso(),
            "workspace_id": self.workspace_id,
            "workspace": str(self.workspace),
            "action": params["action"],
            "agent": params.get("agent"),
            "task_id": params.get("task_id"),
            "skill": params.get("skill"),
            "result": params.get("result"),
            "artifacts": params.get("artifacts", []),
        }
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a") as f:
            f.write(json.dumps(entry) + "\n")
        return {"logged": True, "path": str(log_path)}

    # ---------- Task CRUD ----------

    def foundry_task_create(self, params: dict) -> dict:
        cur = self.conn.execute(
            """INSERT INTO tasks (workspace_id, title, description, priority, tags)
               VALUES (?, ?, ?, ?, ?)""",
            (self.workspace_id, params["title"], params.get("description"),
             params.get("priority", "medium"),
             json.dumps(params.get("tags", []))),
        )
        self.conn.commit()
        return {"id": cur.lastrowid, "created": True}

    def foundry_task_list(self, params: dict) -> dict:
        sql = "SELECT * FROM tasks WHERE workspace_id = ?"
        args = [self.workspace_id]
        if status := params.get("status"):
            sql += " AND status = ?"
            args.append(status)
        if priority := params.get("priority"):
            sql += " AND priority = ?"
            args.append(priority)
        sql += " ORDER BY priority='critical' DESC, priority='high' DESC, updated_at DESC LIMIT ?"
        args.append(params.get("limit", 50))
        rows = self.conn.execute(sql, args).fetchall()
        return {"tasks": [dict(r) for r in rows], "count": len(rows)}

    def foundry_task_get(self, params: dict) -> dict:
        row = self.conn.execute(
            "SELECT * FROM tasks WHERE id = ? AND workspace_id = ?",
            (params["id"], self.workspace_id),
        ).fetchone()
        if not row:
            return {"error": f"Task {params['id']} not found"}
        return dict(row)

    def foundry_task_update(self, params: dict) -> dict:
        updates = {k: v for k, v in params.items()
                   if k in ("status", "priority", "description", "assigned_agent") and v is not None}
        if not updates:
            return {"error": "No fields to update"}
        sql = "UPDATE tasks SET " + ", ".join(f"{k} = ?" for k in updates)
        sql += ", updated_at = datetime('now')"
        if updates.get("status") == "done":
            sql += ", completed_at = datetime('now')"
        sql += " WHERE id = ? AND workspace_id = ?"
        args = list(updates.values()) + [params["id"], self.workspace_id]
        cur = self.conn.execute(sql, args)
        self.conn.commit()
        return {"id": params["id"], "updated": cur.rowcount > 0, "fields": list(updates.keys())}

    # ---------- Long-running (Tasks primitive) ----------

    def foundry_codex(self, params: dict) -> dict:
        if not _check_cli("codex")["available"]:
            return {"error": "codex CLI not available in PATH"}
        prompt = params["prompt"]
        kind = params.get("kind", "rescue")
        cwd = params.get("project_root", str(self.workspace))
        cmd = ["codex", "exec", "--ephemeral", "-s", "read-only", "-"]
        job = self.jobs.spawn(
            kind=f"codex_{kind}",
            cmd=cmd, cwd=cwd, stdin=prompt,
            timeout_s=self.config.get("codex_timeout_s", 600),
            title=f"Codex {kind}: {prompt[:60]}",
        )
        return _task_handle(job)

    def foundry_gemini(self, params: dict) -> dict:
        if not _check_cli("gemini")["available"]:
            return {"error": "gemini CLI not available in PATH"}
        prompt = params["prompt"]
        kind = params.get("kind", "analyst")
        cwd = params.get("project_root", str(self.workspace))
        # Canonical OAuth host directive per host config
        env = {**os.environ, "GOOGLE_CLOUD_PROJECT": "", "GEMINI_API_KEY": ""}
        cmd = ["gemini", "-m", "gemini-3.1-pro-preview", "-p", prompt, "--yolo"]
        job = self.jobs.spawn(
            kind=f"gemini_{kind}",
            cmd=cmd, cwd=cwd, env=env,
            timeout_s=self.config.get("gemini_timeout_s", 600),
            title=f"Gemini {kind}: {prompt[:60]}",
        )
        return _task_handle(job)

    def foundry_claude(self, params: dict) -> dict:
        if not self.config.get("enable_claude_bridge", False):
            return {
                "error": "Claude bridge is disabled. Enable in ~/.vs-code-foundry/config.json (enable_claude_bridge=true)",
                "config_path": str(self.foundry_home / "config.json"),
            }
        if not _check_cli("claude")["available"]:
            return {"error": "claude CLI not available in PATH"}
        prompt = params["prompt"]
        cwd = params.get("project_root", str(self.workspace))
        cmd = ["claude", "-p", prompt, "--output-format", "json"]
        if agent := params.get("agent"):
            cmd.extend(["--agent", agent])
        job = self.jobs.spawn(
            kind=f"claude_{params.get('agent', 'default')}",
            cmd=cmd, cwd=cwd,
            timeout_s=self.config.get("claude_timeout_s", 3600),
            title=f"Claude: {prompt[:60]}",
        )
        return _task_handle(job)

    def foundry_design(self, params: dict) -> dict:
        task_desc = params["task"]
        complexity = params.get("complexity", "auto")
        cwd = params.get("project_root", str(self.workspace))
        # For v1, foundry_design returns a synthesis task that runs codex+gemini in
        # parallel via subprocess. The caller (forge.agent.md) is expected to
        # consume the parallel results and synthesize the actual design doc.
        # This is a coordinator job that wraps the two delegations.
        coordinator = self.foundry_home / "server" / "coordinator_design.py"
        if coordinator.exists():
            # Use sys.executable, not the string "python3" (same fix as F1 in
            # the installer). Currently a dead code path in v0.1.x because the
            # coordinator script doesn't ship — fixed proactively so this bug
            # doesn't resurface when the script lands (tracked in tasks.md #7).
            cmd = [sys.executable, "-u", str(coordinator),
                   "--task", task_desc,
                   "--complexity", complexity,
                   "--workspace", cwd]
            job = self.jobs.spawn(
                kind="design_coordinator", cmd=cmd, cwd=cwd,
                timeout_s=1800, title=f"Design: {task_desc[:60]}",
            )
            return _task_handle(job)
        # Fallback: degrade to a single Codex call returning hint to caller
        return {
            "ok": False,
            "fallback": "coordinator script not installed; caller should call foundry_codex + foundry_gemini in parallel manually",
            "task": task_desc,
            "complexity": complexity,
            "suggestion": "Use runSubagent in the caller agent to invoke @forge directly — that's the canonical design path.",
        }

    def foundry_execute(self, params: dict) -> dict:
        design_path = params["design_path"]
        cwd = params.get("project_root", str(self.workspace))
        # If Claude bridge enabled, delegate to claude --agent bob
        if self.config.get("enable_claude_bridge", False) and _check_cli("claude")["available"]:
            prompt = (f"Execute the approved design at {design_path}. "
                      f"Decompose into work packages and run sequentially. "
                      f"Report COMPLETE/PARTIAL/FAILED status with structured output.")
            cmd = ["claude", "-p", prompt, "--agent", "bob", "--output-format", "json"]
            job = self.jobs.spawn(
                kind="bob_execute_claude", cmd=cmd, cwd=cwd,
                timeout_s=self.config.get("claude_timeout_s", 3600),
                title=f"Bob execute (via Claude bridge): {Path(design_path).name}",
            )
            return _task_handle(job)
        # Native path: return the design path back to the caller (the @bob
        # Copilot agent) and let it execute via VS Code's native tools.
        # This is the recommended path for v1.
        return {
            "ok": True,
            "design_path": design_path,
            "recommendation": "Use the @bob Copilot agent (via runSubagent) to execute. Pass design_path as the prompt argument.",
            "claude_bridge_enabled": self.config.get("enable_claude_bridge", False),
        }

    def foundry_review(self, params: dict) -> dict:
        target_type = params["target_type"]
        target_path = params["target_path"]
        focus = params.get("focus", "general")
        # Review is best done by the @alf Copilot agent (native Copilot reasoning).
        # foundry-server's role here is to surface the target context.
        return {
            "ok": True,
            "target_type": target_type,
            "target_path": target_path,
            "focus": focus,
            "recommendation": "Use the @alf Copilot agent (via runSubagent) to perform the review. Pass target details as the prompt.",
            "supporting_tools": ["foundry_codex (for grounded research)", "foundry_gemini (for 1M-context analyst pass)"],
        }

    def foundry_skill_invoke(self, params: dict) -> dict:
        skill_name = params["skill_name"]
        args = params.get("args", "")
        engine = params.get("engine", "codex")
        if engine == "codex":
            prompt = f"Invoke skill '{skill_name}' with args: {args}"
            return self.foundry_codex({"prompt": prompt, "kind": "rescue", "project_root": str(self.workspace)})
        elif engine == "gemini":
            prompt = f"Invoke skill '{skill_name}' with args: {args}"
            return self.foundry_gemini({"prompt": prompt, "kind": "research", "project_root": str(self.workspace)})
        elif engine == "claude":
            return self.foundry_claude({
                "prompt": f"Invoke skill '{skill_name}' with args: {args}",
                "project_root": str(self.workspace),
            })
        else:
            return {"error": f"Unknown engine: {engine}"}


def _task_handle(job: Job) -> dict:
    """Wrap a Job in the MCP Tasks-primitive response shape."""
    return {
        "content": [{
            "type": "text",
            "text": f"Started {job.kind} (job_id={job.id}). Track via foundry_status(job_id='{job.id}').",
        }],
        "tasks": [{
            "taskId": job.id,
            "status": "running",
            "title": job.title,
            "created": job.started_at,
        }],
        "_meta": {"job_id": job.id},
    }


# ---------------------------------------------------------------------------
# JSON-RPC 2.0 server (MCP transport)
# ---------------------------------------------------------------------------

def _safe_resolve_under(base: Path, untrusted_name: str) -> Optional[Path]:
    """Resolve `base / untrusted_name` and confirm the result is contained under `base`.

    Returns the resolved path if safe, None if it escapes the base directory or
    if untrusted_name contains path separators (we only accept basenames).

    Used by resources/read handlers to prevent path traversal attacks via
    foundry://agents/<name> and foundry://design/<file> URIs.
    """
    # Reject obvious escape vectors up-front
    if "/" in untrusted_name or "\\" in untrusted_name or untrusted_name in ("", ".", ".."):
        return None
    candidate = (base / untrusted_name).resolve()
    base_resolved = base.resolve()
    try:
        candidate.relative_to(base_resolved)
    except ValueError:
        return None
    return candidate


class JsonRpcServer:
    """MCP-compatible JSON-RPC 2.0 server over stdio."""

    def __init__(self, tools: FoundryTools):
        self.tools = tools
        self._method_map = {
            "initialize": self._handle_initialize,
            "initialized": self._handle_initialized,
            "notifications/initialized": self._handle_initialized,
            "shutdown": self._handle_shutdown,
            "ping": self._handle_ping,
            "tools/list": self._handle_tools_list,
            "tools/call": self._handle_tools_call,
            "resources/list": self._handle_resources_list,
            "resources/read": self._handle_resources_read,
        }

    def run(self):
        _log(f"foundry-server v{VERSION} listening on stdio")
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError as e:
                _write_error(None, -32700, f"Parse error: {e}")
                continue

            msg_id = msg.get("id")
            method = msg.get("method", "")

            # Notifications (no id)
            if msg_id is None:
                continue

            handler = self._method_map.get(method)
            if handler:
                try:
                    result = handler(msg.get("params", {}))
                    _write_result(msg_id, result)
                except Exception as e:
                    _log(f"Error in {method}: {e}\n{traceback.format_exc()}")
                    _write_error(msg_id, -32603, str(e))
            else:
                _write_error(msg_id, -32601, f"Method not found: {method}")

    # MCP lifecycle handlers

    def _handle_initialize(self, params: dict) -> dict:
        # Declare both `tools.tasks` and top-level `tasks` per spec-review M3
        # (capability shape is research-grade; let the client pick whichever it parses).
        return {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {
                "tools": {"listChanged": True, "tasks": True},
                "tasks": {},  # also at top level for forward-compat
                "resources": {"listChanged": True, "subscribe": False},
                "prompts": {"listChanged": False},
                "sampling": {},
                "logging": {},
            },
            "serverInfo": {
                "name": "foundry-server",
                "version": VERSION,
                "instructions": (
                    "Foundry MCP server. 16 tools for design/execute/review/codex/gemini/claude "
                    "delegation + capability routing + task store. See foundry_health (live) "
                    "or foundry_capabilities (manifest hint + live routing) first if anything seems off."
                ),
            },
        }

    def _handle_initialized(self, params: dict) -> dict:
        return {}

    def _handle_shutdown(self, params: dict) -> dict:
        return {}

    def _handle_ping(self, params: dict) -> dict:
        return {}

    # Tool handlers

    def _handle_tools_list(self, params: dict) -> dict:
        tools = list(TOOL_SCHEMAS.values())
        # Hide foundry_claude if bridge is disabled
        if not self.tools.config.get("enable_claude_bridge", False):
            tools = [t for t in tools if t["name"] != "foundry_claude"]
        return {"tools": tools}

    def _handle_tools_call(self, params: dict) -> dict:
        name = params.get("name", "")
        arguments = params.get("arguments", {})
        tool_fn = getattr(self.tools, name, None)
        if not tool_fn:
            return {
                "content": [{"type": "text", "text": json.dumps({"error": f"Unknown tool: {name}"})}],
                "isError": True,
            }
        try:
            result = tool_fn(arguments)
            # If result already follows the Tasks-primitive shape (has 'tasks' key), pass through
            if isinstance(result, dict) and "tasks" in result:
                return result
            return {
                "content": [{"type": "text", "text": json.dumps(result, default=str)}],
                "isError": result.get("error") is not None if isinstance(result, dict) else False,
            }
        except Exception as e:
            _log(f"Tool error in {name}: {e}\n{traceback.format_exc()}")
            return {
                "content": [{"type": "text", "text": json.dumps({"error": str(e)})}],
                "isError": True,
            }

    # Resource handlers

    def _handle_resources_list(self, params: dict) -> dict:
        resources = []
        # foundry://config
        resources.append({
            "uri": "foundry://config",
            "name": "Foundry config",
            "description": "Current foundry-server configuration",
            "mimeType": "application/json",
        })
        # foundry://agents/<name>
        agents_dir = self.tools.foundry_home / "agents"
        if agents_dir.exists():
            for agent_file in sorted(agents_dir.glob("*.agent.md")):
                name = agent_file.stem.replace(".agent", "")
                resources.append({
                    "uri": f"foundry://agents/{name}",
                    "name": f"Foundry agent: {name}",
                    "description": f"Persona file for @{name}",
                    "mimeType": "text/markdown",
                })
        # foundry://design/<file>
        plans_dir = self.tools.workspace / "docs" / "plans"
        if plans_dir.exists():
            for plan in sorted(plans_dir.glob("*.md"))[-20:]:  # recent 20
                resources.append({
                    "uri": f"foundry://design/{plan.name}",
                    "name": f"Design: {plan.stem}",
                    "description": "Design doc in workspace docs/plans/",
                    "mimeType": "text/markdown",
                })
        return {"resources": resources}

    def _handle_resources_read(self, params: dict) -> dict:
        uri = params.get("uri", "")
        if uri == "foundry://config":
            return {"contents": [{
                "uri": uri,
                "mimeType": "application/json",
                "text": json.dumps(self.tools.config, indent=2),
            }]}
        if uri.startswith("foundry://agents/"):
            name = uri[len("foundry://agents/"):]
            base = self.tools.foundry_home / "agents"
            safe = _safe_resolve_under(base, f"{name}.agent.md")
            if safe is None or not safe.exists():
                return {"error": f"Agent not found: {name}"}
            return {"contents": [{
                "uri": uri,
                "mimeType": "text/markdown",
                "text": safe.read_text(encoding="utf-8"),
            }]}
        if uri.startswith("foundry://design/"):
            name = uri[len("foundry://design/"):]
            base = self.tools.workspace / "docs" / "plans"
            safe = _safe_resolve_under(base, name)
            if safe is None or not safe.exists():
                return {"error": f"Design not found: {name}"}
            return {"contents": [{
                "uri": uri,
                "mimeType": "text/markdown",
                "text": safe.read_text(encoding="utf-8"),
            }]}
        return {"error": f"Unknown resource URI: {uri}"}


def _write_result(msg_id, result):
    response = {"jsonrpc": "2.0", "id": msg_id, "result": result}
    sys.stdout.write(json.dumps(response) + "\n")
    sys.stdout.flush()


def _write_error(msg_id, code, message):
    response = {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}
    sys.stdout.write(json.dumps(response) + "\n")
    sys.stdout.flush()


# ---------------------------------------------------------------------------
# First-run capability scan
# ---------------------------------------------------------------------------

def _maybe_start_first_run_scan(foundry_home: Path) -> Optional[threading.Thread]:
    """If capabilities.json is missing, scan + write it in a daemon thread.

    Returns the started Thread (for tests) or None if no scan was needed. The
    scan body is fully try/except-wrapped: a crash logs to stderr and leaves the
    safe default in place (design §5 E12). NEVER blocks the caller — the MCP
    initialize handshake never waits on this (design §7).
    """
    if foundry_env.manifest_path(foundry_home).is_file():
        return None

    def _scan():
        try:
            foundry_env.scan_and_write(foundry_home, source="server-first-start")
            _log("first-start capability scan complete")
        except Exception as exc:  # never propagate — safe default persists
            _log(f"first-start capability scan failed: {exc}")

    thread = threading.Thread(target=_scan, name="foundry-first-run-scan", daemon=True)
    thread.start()
    return thread


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    workspace = resolve_workspace()
    foundry_home = resolve_foundry_home()
    config = load_config(foundry_home)
    db_path = Path(config["task_db_path"])
    db_path.parent.mkdir(parents=True, exist_ok=True)

    _log(f"Workspace: {workspace}")
    _log(f"Foundry home: {foundry_home}")
    _log(f"Task DB: {db_path}")
    _log(f"Claude bridge: {'enabled' if config.get('enable_claude_bridge') else 'disabled'}")

    conn = init_db(db_path)
    jobs = JobManager(max_concurrent=config.get("max_concurrent_jobs", 8))
    skills = SkillRegistry(foundry_home)  # Claude-skills opt-in is per-call (R2 dual-opt-in)
    tools = FoundryTools(workspace, foundry_home, config, jobs, skills, conn)
    server = JsonRpcServer(tools)

    # First-start capability scan (design §4 / E1 / E12). If the manifest is
    # missing, write it in a BACKGROUND daemon thread so the MCP initialize
    # handshake is completely unaffected (zero added latency on the handshake
    # path, design §7). Until the scan lands, foundry_capabilities returns the
    # tier-0 "scanning" safe default. The whole thread body is try/except-wrapped
    # so a scan crash never takes down the server; the safe default persists.
    _maybe_start_first_run_scan(foundry_home)

    try:
        server.run()
    except KeyboardInterrupt:
        pass
    finally:
        conn.close()
        _log("foundry-server stopped")


if __name__ == "__main__":
    main()
