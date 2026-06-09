# MCP tools spec (foundry-server)

Reference for the 15 MCP tools exposed by `foundry-server` (16 in source, with `foundry_claude` hidden when the opt-in bridge is disabled).

> Source of truth: `~/.vs-code-foundry/server/foundry_server.py` — the `TOOL_SCHEMAS` dict. If anything here disagrees with the dict, the dict wins.

## Tool inventory

### Read-only / fast

| Tool | Schema (required → optional) |
|---|---|
| `foundry_health` | `{}` |
| `foundry_status` | `{job_id}` |
| `foundry_skill_list` | `{} → {family, include_claude}` |
| `foundry_task_list` | `{} → {status, priority, limit}` |
| `foundry_task_get` | `{id}` |

### Mutating / fast

| Tool | Schema |
|---|---|
| `foundry_cancel` | `{job_id}` |
| `foundry_log_action` | `{action} → {agent, task_id, skill, result, artifacts}` |
| `foundry_task_create` | `{title} → {description, priority, tags}` |
| `foundry_task_update` | `{id} → {status, priority, description, assigned_agent}` |

### Long-running (Tasks primitive — returns job handle)

| Tool | Default timeout | Spawns | Schema |
|---|---|---|---|
| `foundry_codex` | 600s | `codex exec --ephemeral -s read-only` | `{prompt} → {kind, project_root}` |
| `foundry_gemini` | 600s | `gemini -m gemini-3.1-pro-preview -p ... --yolo` | `{prompt} → {kind, project_root}` |
| `foundry_claude` | 3600s | `claude -p [--agent <name>]` | `{prompt} → {agent, project_root}` |
| `foundry_design` | 1800s | coordinator (planned v1.1); v1 returns hint to caller | `{task} → {complexity, project_root}` |
| `foundry_execute` | 3600s | `claude --agent bob` (if bridge) OR returns hint | `{design_path} → {project_root}` |
| `foundry_review` | 600s | returns hint to caller | `{target_type, target_path} → {focus}` |
| `foundry_skill_invoke` | varies | routes to codex/gemini/claude per `engine` | `{skill_name} → {args, engine}` |

## `foundry_health` returns

```json
{
  "ok": true,
  "version": "0.1.0",
  "protocol": "2025-11-25",
  "workspace": "/path/to/workspace",
  "workspace_id": "abc123def456",
  "foundry_home": "/home/user/.vs-code-foundry",
  "backends": {
    "codex": { "available": true, "path": "...", "version": "..." },
    "gemini": { "available": true, "path": "...", "version": "..." },
    "claude": { "available": false, "disabled": true, "reason": "..." }
  },
  "active_jobs": 0,
  "skill_count": 1,
  "config": { "enable_claude_bridge": false, "max_concurrent_jobs": 8 },
  "timestamp": "..."
}
```

## `foundry_codex(prompt, kind, project_root)`

Spawns `codex exec --ephemeral -s read-only -` with prompt via stdin.

- `kind` values: `adversarial-review` / `review` / `research` / `rescue` (default `rescue`)
- `project_root`: cwd for the subprocess (default: workspace)
- Returns Task handle. Poll `foundry_status(job_id)` for completion.
- Read-only sandbox: codex can read files but not write. Use `foundry_claude` if you need write access via Claude's bob.

## `foundry_gemini(prompt, kind, project_root)`

Spawns `GOOGLE_CLOUD_PROJECT= GEMINI_API_KEY= gemini -m gemini-3.1-pro-preview -p <prompt> --yolo`. Empty env vars force the OAuth subscription path.

- `kind`: `analyst` / `research` / `brainstorm` / `review`
- Returns Task handle.
- `--yolo` is required for non-interactive Gemini mode; only used for grounded research/analysis, never writes.

## `foundry_claude(prompt, agent, project_root)` — OPT-IN

Hidden from `tools/list` when `enable_claude_bridge: false`. To enable: edit `~/.vs-code-foundry/config.json` to set `"enable_claude_bridge": true`, then restart the MCP server.

- `agent`: optional `--agent <name>` flag (e.g., `bob`, `forge`, `alf`)
- Long-running (default 3600s).
- This is the ONLY mechanism that touches `~/.claude/` — and only via subprocess. foundry-server never reads or writes `~/.claude/` directly.

## `foundry_status(job_id)` returns

```json
{
  "job_id": "task-abc123",
  "kind": "codex_research",
  "title": "Codex research: ...",
  "status": "running",
  "started_at": 1731234567.89,
  "ended_at": 0,
  "duration_s": 12.3,
  "exit_code": null,
  "stdout_tail": "<last 100 stdout lines>",
  "stderr_tail": "<last 100 stderr lines>"
}
```

Completed jobs have `status` in `{"succeeded", "failed", "cancelled"}` and `exit_code` populated.

## `foundry_cancel(job_id)`

SIGTERM, wait 500ms, SIGKILL if still alive. Returns the job's status after cancellation.

## `foundry_skill_list(family, include_claude)`

Enumerate `~/.vs-code-foundry/skills/<dir>/SKILL.md` files.

- `family`: optional name-prefix filter (e.g., `vs-code-`)
- `include_claude`: opt-in via config first (`read_claude_skills: true`), then this param can read `~/.claude/skills/`. Defense in depth — even if a caller asks, the config gate must be open.

Returns `{skills: [{name, description, path, source}], count}`.

## `foundry_skill_invoke(skill_name, args, engine)`

- `engine`: `codex` / `gemini` / `claude` (default `codex`)
- Returns Task handle.

## `foundry_log_action(action, ...)`

Appends to `~/.vs-code-foundry/actions.jsonl`. Auto-injects `timestamp` and `workspace_id`.

Returns `{logged: true, path: "..."}`.

## Task CRUD

`foundry_task_create / _list / _get / _update` — SQLite-backed local task store. Workspace-isolated.

- Status enum: `new` / `designed` / `executing` / `blocked` / `done` / `failed` / `cancelled`
- Priority enum: `critical` / `high` / `medium` / `low`

## Tasks primitive (MCP 2025-11-25) response shape

Long-running tools return:

```json
{
  "content": [{"type": "text", "text": "Started codex_research..."}],
  "tasks": [{
    "taskId": "task-abc123",
    "status": "running",
    "title": "Codex research: ...",
    "created": 1731234567.89
  }],
  "_meta": {"job_id": "task-abc123"}
}
```

VS Code Copilot Chat 1.107+ recognizes `tasks` and displays inline progress UI. Poll `foundry_status` for completion.

## Capability declaration

Per spec-review M3, foundry-server declares BOTH possible Tasks-capability shapes in the `initialize` response (lets client accept whichever it parses):

```json
{
  "capabilities": {
    "tools": { "listChanged": true, "tasks": true },
    "tasks": {},
    "resources": { "listChanged": true, "subscribe": false },
    "prompts": { "listChanged": false },
    "sampling": {},
    "logging": {}
  }
}
```

## Resources

| URI | What | MIME |
|---|---|---|
| `foundry://config` | Current foundry config | `application/json` |
| `foundry://agents/<name>` | Persona markdown body | `text/markdown` |
| `foundry://design/<file>` | Workspace `docs/plans/*.md` | `text/markdown` |

Use chat's "Add Context → MCP Resources" or `#foundry://agents/foundry` inline.

## Anti-patterns

| Don't | Why |
|---|---|
| Block on long-running tool calls | Use the Task handle. Poll `foundry_status`. |
| Pass secrets in `prompt` arguments | Logs may be retained by the underlying CLI. Use env vars + `${input:...}` MCP inputs. |
| Use `include_claude: true` without setting `read_claude_skills: true` in config | Defense-in-depth — config gates the param. |
| Call `foundry_claude` without `foundry_health` confirming bridge enabled | Returns clear error, but pre-flight is cheaper. |

## See also

- [`architecture.md`](architecture.md) — internal foundry-server structure
- [`multi-model.md`](multi-model.md) — when to use which delegation tool
- [`troubleshooting.md`](troubleshooting.md) — diagnosing tool failures
