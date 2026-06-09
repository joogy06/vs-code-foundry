# foundry-server architecture sketch

**Status:** working sketch (will become implementation reference for bob)
**Source pattern:** `~/.claude/pa-server/pa_server.py` (1300 LOC, stdlib JSON-RPC 2.0 over stdio)
**Updates:** MCP protocol version 2025-11-25 (vs pa-server's 2024-11-05); Tasks primitive support; sampling support; resources surfacing.

---

## File layout

```
~/.claude/foundry-server/
  foundry_server.py          # entry point — JsonRpcServer + main()
  foundry_tools.py           # FoundryTools class with one method per tool
  foundry_jobs.py            # background job manager (subprocesses + tasks)
  foundry_skills.py          # discovery + invocation of ~/.claude/skills/*
  foundry_resources.py       # resource enumeration + serving
  foundry_sampling.py        # MCP sampling client (request LLM via host)
  schemas.py                 # TOOL_SCHEMAS dict (mirrors pa-server's TOOL_SCHEMAS)
  __init__.py
  tests/
    test_jsonrpc_protocol.py
    test_tool_schemas.py
    test_jobs_lifecycle.py
    test_subprocess_delegation.py
    fixtures/
      sample_design.md
      sample_contract_map.yaml
```

---

## MCP protocol layer (delta from pa-server)

```python
class JsonRpcServer:
    def _handle_initialize(self, params: dict) -> dict:
        return {
            "protocolVersion": "2025-11-25",
            "capabilities": {
                "tools": {"listChanged": True, "tasks": True},
                "resources": {"listChanged": True, "subscribe": True},
                "prompts": {"listChanged": False},
                "sampling": {},  # declare server can request sampling from host
                "logging": {},
            },
            "serverInfo": {
                "name": "foundry-server",
                "version": "1.0.0",
                "instructions": "Foundry orchestration server. Use foundry_design + foundry_execute for full forge -> bob cycle. See foundry_health for backend availability."
            },
        }

    # New handlers vs pa-server:
    def _handle_resources_list(self, params): ...
    def _handle_resources_read(self, params): ...
    def _handle_resources_subscribe(self, params): ...
    def _handle_tasks_list(self, params): ...
    def _handle_tasks_get(self, params): ...
    def _handle_tasks_cancel(self, params): ...
    def _handle_sampling_create_message_response(self, params): ...
    def _handle_logging_setLevel(self, params): ...
```

## Tool implementations (foundry_tools.py)

```python
class FoundryTools:
    def __init__(self, workspace: Path, jobs: JobManager, skills: SkillRegistry):
        self.workspace = workspace
        self.jobs = jobs
        self.skills = skills

    # ----- Read-only / fast (no Tasks) -----

    def foundry_health(self, params: dict) -> dict:
        """Liveness + connected backends + tool counts."""
        return {
            "ok": True,
            "version": "1.0.0",
            "protocol_version": "2025-11-25",
            "backends": {
                "claude_cli": _check_cli("claude"),
                "codex_cli": _check_cli("codex"),
                "gemini_cli": _check_cli("gemini"),
                "copilot_cli": _check_cli("copilot"),
                "pa_server": _check_pa_server(),
            },
            "skill_count": len(self.skills.list()),
            "active_jobs": len(self.jobs.active()),
        }

    def foundry_skill_list(self, params: dict) -> dict:
        """Enumerate skills, optionally filtered by family."""
        return {"skills": self.skills.list(family=params.get("family_filter"))}

    def foundry_status(self, params: dict) -> dict:
        """Status of an in-flight job by handle."""
        job_id = params["job_id"]
        return self.jobs.status(job_id)

    def foundry_log_action(self, params: dict) -> dict:
        """Log to pa-server (if available) or local JSONL fallback."""
        return _delegate_pa_or_local(self.workspace, "pa_log_action", params)

    # ----- Long-running / Tasks primitive -----

    def foundry_design(self, params: dict) -> dict:
        """Spawn `claude --agent forge` (or invoke forge skill via claude headless).
        Returns Task handle immediately."""
        task_description = params["task"]
        complexity = params.get("complexity", "auto")
        job = self.jobs.spawn(
            kind="forge_design",
            cmd=["claude", "-p",
                 f"Use the forge skill to design: {task_description}. Complexity: {complexity}.",
                 "--output-format", "json"],
            cwd=str(self.workspace),
            timeout_s=3600,  # 1 hour for full COMPLEX cycle
        )
        return {
            "content": [{"type": "text", "text": f"Design cycle started. Track via foundry_status(job_id='{job.id}')."}],
            "tasks": [{"taskId": job.id, "status": "running", "title": f"Forge design: {task_description[:60]}"}],
        }

    def foundry_execute(self, params: dict) -> dict:
        """Spawn `claude --agent bob` with the approved design."""
        design_path = params["design_path"]
        project_root = params.get("project_root", str(self.workspace))
        contract_map = params.get("contract_map_path", "progress/contract-map.yaml")
        job = self.jobs.spawn(
            kind="bob_execute",
            cmd=["claude", "-p",
                 f"Execute design at {design_path}. Project root: {project_root}. Contract map: {contract_map}.",
                 "--agent", "bob",
                 "--output-format", "json"],
            cwd=project_root,
            timeout_s=14400,  # 4 hours for complex bob runs
        )
        return _task_handle(job, f"Bob execute: {design_path}")

    def foundry_review(self, params: dict) -> dict:
        """Spawn `claude --agent alf`."""
        target_type = params["target_type"]
        target_path = params["target_path"]
        cmd = ["claude", "-p",
               f"Review {target_type}: {target_path}. {('Sweep mode.' if params.get('sweep') else '')}",
               "--agent", "alf",
               "--output-format", "json"]
        job = self.jobs.spawn(kind="alf_review", cmd=cmd, cwd=str(self.workspace), timeout_s=3600)
        return _task_handle(job, f"Alf review: {target_path}")

    def foundry_codex(self, params: dict) -> dict:
        """Delegate to Codex CLI (GPT-5.4) — challenger / research / rescue."""
        prompt = params["prompt"]
        kind = params.get("kind", "rescue")  # review / adversarial-review / rescue
        cmd = ["codex", "exec", "--ephemeral", "-s", "read-only", "-"]
        # Pass prompt via stdin, capture output via -o
        job = self.jobs.spawn(kind=f"codex_{kind}", cmd=cmd, stdin=prompt,
                              cwd=str(self.workspace), timeout_s=600)
        return _task_handle(job, f"Codex {kind}: {prompt[:60]}")

    def foundry_gemini(self, params: dict) -> dict:
        """Delegate to Gemini CLI (Gemini 3) — analyst / research / brainstorm."""
        prompt = params["prompt"]
        # Per host directive in CLAUDE.md
        env = {**os.environ, "GOOGLE_CLOUD_PROJECT": "", "GEMINI_API_KEY": ""}
        cmd = ["gemini", "-m", "gemini-3.1-pro-preview", "-p", prompt, "--yolo"]
        job = self.jobs.spawn(kind="gemini", cmd=cmd, env=env,
                              cwd=str(self.workspace), timeout_s=600)
        return _task_handle(job, f"Gemini analyst: {prompt[:60]}")

    # ----- Cancellation -----

    def foundry_cancel(self, params: dict) -> dict:
        return self.jobs.cancel(params["job_id"])

    # ----- pa-server proxies -----

    def foundry_task_create(self, params: dict) -> dict:
        return _delegate_pa_or_local(self.workspace, "pa_create_task", params)

    def foundry_task_list(self, params: dict) -> dict:
        return _delegate_pa_or_local(self.workspace, "pa_query_tasks", params)

    def foundry_task_get(self, params: dict) -> dict:
        return _delegate_pa_or_local(self.workspace, "pa_get_task", params)

    def foundry_task_update(self, params: dict) -> dict:
        return _delegate_pa_or_local(self.workspace, "pa_update_task", params)

    # ----- Skill direct invocation -----

    def foundry_skill_invoke(self, params: dict) -> dict:
        """Run a skill via claude --skill <name> headless."""
        skill_name = params["skill_name"]
        args = params.get("args", "")
        cmd = ["claude", "-p", f"Invoke skill {skill_name} with args: {args}",
               "--output-format", "json"]
        job = self.jobs.spawn(kind=f"skill_{skill_name}", cmd=cmd,
                              cwd=str(self.workspace), timeout_s=1800)
        return _task_handle(job, f"Skill {skill_name}")
```

## Job manager (foundry_jobs.py)

```python
import subprocess, threading, queue, uuid, time, json, signal
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

@dataclass
class Job:
    id: str
    kind: str
    cmd: list
    cwd: str
    status: str = "pending"   # pending / running / succeeded / failed / cancelled
    started_at: float = 0
    ended_at: float = 0
    output_lines: list = field(default_factory=list)
    error_lines: list = field(default_factory=list)
    exit_code: Optional[int] = None
    process: Optional[subprocess.Popen] = None
    timeout_s: int = 600

class JobManager:
    def __init__(self):
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    def spawn(self, kind: str, cmd: list, cwd: str,
              stdin: Optional[str] = None, env: Optional[dict] = None,
              timeout_s: int = 600) -> Job:
        job_id = f"task-{uuid.uuid4().hex[:12]}"
        job = Job(id=job_id, kind=kind, cmd=cmd, cwd=cwd, timeout_s=timeout_s)
        proc = subprocess.Popen(
            cmd, cwd=cwd,
            stdin=subprocess.PIPE if stdin else None,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, env=env,
        )
        job.process = proc
        job.status = "running"
        job.started_at = time.time()

        if stdin:
            proc.stdin.write(stdin)
            proc.stdin.close()

        # Watcher thread for stdout/stderr + completion
        threading.Thread(target=self._watch, args=(job,), daemon=True).start()

        with self._lock:
            self._jobs[job_id] = job
        return job

    def _watch(self, job: Job):
        try:
            stdout, stderr = job.process.communicate(timeout=job.timeout_s)
            job.output_lines = stdout.splitlines() if stdout else []
            job.error_lines = stderr.splitlines() if stderr else []
            job.exit_code = job.process.returncode
            job.status = "succeeded" if job.exit_code == 0 else "failed"
        except subprocess.TimeoutExpired:
            job.process.kill()
            job.status = "failed"
            job.error_lines.append(f"Timeout after {job.timeout_s}s")
        finally:
            job.ended_at = time.time()

    def status(self, job_id: str) -> dict:
        with self._lock:
            job = self._jobs.get(job_id)
        if not job:
            return {"error": f"Unknown job: {job_id}"}
        return {
            "job_id": job.id,
            "kind": job.kind,
            "status": job.status,
            "started_at": job.started_at,
            "ended_at": job.ended_at,
            "duration_s": (job.ended_at or time.time()) - job.started_at,
            "exit_code": job.exit_code,
            "stdout": "\n".join(job.output_lines[-100:]),  # tail
            "stderr": "\n".join(job.error_lines[-100:]),
        }

    def active(self) -> list:
        with self._lock:
            return [j.id for j in self._jobs.values() if j.status == "running"]

    def cancel(self, job_id: str) -> dict:
        with self._lock:
            job = self._jobs.get(job_id)
        if not job:
            return {"error": f"Unknown job: {job_id}"}
        if job.status != "running":
            return {"error": f"Job not running: {job.status}"}
        job.process.send_signal(signal.SIGTERM)
        time.sleep(0.5)
        if job.process.poll() is None:
            job.process.kill()
        job.status = "cancelled"
        return {"job_id": job.id, "status": "cancelled"}
```

## Skill registry (foundry_skills.py)

```python
from pathlib import Path
import re

class SkillRegistry:
    def __init__(self, root: Path = Path.home() / ".claude" / "skills"):
        self.root = root

    def list(self, family: Optional[str] = None) -> list:
        skills = []
        for skill_dir in sorted(self.root.iterdir()):
            if not skill_dir.is_dir():
                continue
            skill_md = skill_dir / "SKILL.md"
            if not skill_md.exists():
                continue
            name, desc = _parse_frontmatter(skill_md)
            if family and not name.startswith(family):
                continue
            skills.append({"name": name, "description": desc, "path": str(skill_md)})
        return skills

def _parse_frontmatter(path: Path) -> tuple[str, str]:
    txt = path.read_text(encoding="utf-8", errors="replace")
    name_m = re.search(r"^name:\s*(.+)$", txt, re.MULTILINE)
    desc_m = re.search(r"^description:\s*(.+)$", txt, re.MULTILINE)
    return (name_m.group(1).strip() if name_m else path.parent.name,
            desc_m.group(1).strip() if desc_m else "")
```

## Tool schemas (excerpt — full file mirrors pa-server's TOOL_SCHEMAS dict)

```python
TOOL_SCHEMAS = {
    "foundry_health": {
        "name": "foundry_health",
        "description": "Health check — connected backends, tool counts, active jobs.",
        "annotations": {"readOnlyHint": True, "idempotentHint": True},
        "inputSchema": {"type": "object", "properties": {}},
    },
    "foundry_design": {
        "name": "foundry_design",
        "description": "Run a forge design cycle for a task. Returns a Task handle (long-running). Use foundry_status(job_id) to poll.",
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "task": {"type": "string", "description": "Description of what to design"},
                "complexity": {"type": "string", "enum": ["auto", "trivial", "simple", "medium", "complex"]},
                "project_root": {"type": "string", "description": "Project root absolute path"},
            },
            "required": ["task"],
        },
    },
    "foundry_execute": {
        "name": "foundry_execute",
        "description": "Spawn bob to execute an approved design. Returns a Task handle (long-running, can be 30+ min).",
        "annotations": {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "design_path": {"type": "string", "description": "Path to approved design doc"},
                "project_root": {"type": "string", "description": "Project root absolute path"},
                "contract_map_path": {"type": "string"},
            },
            "required": ["design_path"],
        },
    },
    # ... 10 more tools
}
```

---

## Smoke test — first end-to-end

```bash
# 1. Start foundry-server standalone (will hang waiting on stdin)
python3 ~/.claude/foundry-server/foundry_server.py &
SERVER_PID=$!

# 2. Send initialize request
echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{}}}' | \
  python3 ~/.claude/foundry-server/foundry_server.py | head -1

# 3. Send tools/list
echo '{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}' | \
  python3 ~/.claude/foundry-server/foundry_server.py | head -1

# Expect: 12 tools listed
```

End-to-end via VS Code:
1. Install `.vscode/mcp.json` with foundry-server entry
2. Open VS Code, switch to agent mode
3. Type: "What's the current state of foundry-server?" → model should call `foundry_health`
4. Type: "Design a small CLI tool that prints HELLO" → model should call `foundry_design` with task="..."
5. Wait for the task notification → call `foundry_status` to get the design doc path
