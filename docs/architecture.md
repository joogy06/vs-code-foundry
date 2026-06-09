# Architecture (current state — v0.1.1)

Internal architecture of vs-code-foundry. For the original decision doc, see [`design.md`](design.md). For the conventions that constrain new development, see [`conventions.md`](conventions.md). For the user-facing intro, see [`../README.md`](../README.md).

## Layered view

```
┌─ Layer 1: User-facing surface ─────────────────────────────────────┐
│                                                                    │
│  VS Code Copilot Chat (Ctrl+Alt+I)  or  Copilot CLI (copilot)      │
│  Model picker: Opus 4.7 / GPT-5.5 / Gemini 3.1 Pro / Sonnet 4.6    │
│  User types: @foundry <task>                                        │
└──────────────────┬─────────────────────────────────────────────────┘
                   │
┌─ Layer 2: Custom Copilot personas ─────────────────────────────────┐
│                                                                    │
│  .github/agents/foundry.agent.md   ← workspace-canonical           │
│  .github/agents/forge.agent.md     ← (committed via installer)     │
│  .github/agents/bob.agent.md                                       │
│  .github/agents/alf.agent.md                                       │
│  .github/agents/pa.agent.md                                        │
│                                                                    │
│  Plus optional user-level mirrors at ~/.copilot/agents/            │
│  Plus the source-of-truth copies at ~/.vs-code-foundry/agents/     │
│                                                                    │
│  Each persona declares:                                             │
│    - model: fallback chain (Opus 4.7 → GPT-5.5 → Sonnet 4.6)       │
│    - tools: built-in Copilot tools + foundry/* MCP tools           │
│    - agents: subagent allowlist (depth ≤ 5)                        │
│    - handoffs: chat buttons routing to next persona                │
│    - target: vscode | github-copilot | (omit for both)             │
└──────────────────┬─────────────────────────────────────────────────┘
                   │
                   │  Subagent dispatch via runSubagent({ model, prompt })
                   │  MCP tool dispatch via foundry/<tool_name>
                   │
┌─ Layer 3: foundry-server (MCP — Python stdlib) ────────────────────┐
│                                                                    │
│  ~/.vs-code-foundry/server/foundry_server.py                       │
│                                                                    │
│  Protocol: MCP 2025-11-25 over JSON-RPC 2.0 stdio                  │
│  Declared capabilities:                                             │
│    - tools.listChanged: true                                       │
│    - tools.tasks: true              ┐                              │
│    - tasks: {}                      ├── both shapes per M3 fix     │
│    - resources.{listChanged, ...}   │                              │
│    - sampling: {}                                                  │
│    - logging: {}                                                   │
│                                                                    │
│  Tool registry (16 schemas, 15 surfaced when claude bridge off):   │
│    READ-ONLY:    health, status, skill_list, task_list, task_get   │
│    MUTATING:     cancel, log_action, task_create, task_update      │
│    LONG-RUNNING: design, execute, review, codex, gemini, claude,   │
│                   skill_invoke                                      │
│                                                                    │
│  Internal modules:                                                  │
│    - JsonRpcServer       (MCP protocol layer; init/list/call/...)  │
│    - FoundryTools        (one method per tool)                     │
│    - JobManager          (subprocess + thread-watcher)             │
│    - SkillRegistry       (walks ~/.vs-code-foundry/skills/)        │
│                                                                    │
│  Storage:                                                           │
│    - ~/.vs-code-foundry/tasks.db        (SQLite WAL, workspace-     │
│                                          isolated)                  │
│    - ~/.vs-code-foundry/actions.jsonl   (append-only action log)   │
│    - ~/.vs-code-foundry/config.json     (runtime config)           │
└──────────────────┬─────────────────────────────────────────────────┘
                   │
                   │  Subprocess delegation (separate auth per CLI):
                   │   - codex exec --ephemeral -s read-only (read prompt via stdin)
                   │   - GOOGLE_CLOUD_PROJECT= GEMINI_API_KEY= gemini -m gemini-3.1-pro-preview -p ... --yolo
                   │   - claude -p [--agent <name>] --output-format json   (OPT-IN only)
                   │
┌─ Layer 4: External CLIs (user-installed, separately authed) ───────┐
│                                                                    │
│  codex (GPT-5.4 / 5.5)        ← challenger / research / rescue     │
│  gemini (Gemini 3.1 Pro)      ← analyst / brainstorm / 1M ctx      │
│  claude (Anthropic)            ← OPT-IN bridge only                │
└────────────────────────────────────────────────────────────────────┘
```

## Persona orchestration (the 5 personas)

| Persona | Trigger | Routes to | Reads | Writes |
|---|---|---|---|---|
| `@foundry` | User: `@foundry <task>` | classifies TRIVIAL/SIMPLE/MEDIUM/COMPLEX; direct or `runSubagent('forge')` | workspace `AGENTS.md`, `.github/copilot-instructions.md` | nothing directly (tools do) |
| `@forge` | User or `runSubagent` from `@foundry` | `foundry_codex` + `foundry_gemini` in parallel; synthesize; offer `@bob` handoff | task context, existing `docs/plans/` | `docs/plans/<date>-<topic>-design.md` |
| `@bob` | User or handoff button from `@forge` | reads design doc; edits files; runs tests | design doc, existing code | source files, test files; per-WP commits |
| `@alf` | User: `@alf review <target>` | gathers evidence; produces report; offers bob handoff for approved fixes | target files; external research via `foundry_gemini` | review report inline in chat |
| `@pa` | User: `@pa <task action>` | local task CRUD via `foundry_task_*`; routing recommendations | `~/.vs-code-foundry/tasks.db` | tasks.db, actions.jsonl |

## foundry-server internals

### Tool schemas

The full `TOOL_SCHEMAS` dict is in `foundry-server/foundry_server.py`. Each entry:

```python
"<name>": {
    "name": "<name>",
    "description": "...",
    "annotations": {"readOnlyHint": <bool>, "idempotentHint": <bool>, "destructiveHint": <bool>},
    "inputSchema": {"type": "object", "properties": {...}, "required": [...]}
}
```

`tools/list` filters out `foundry_claude` when `enable_claude_bridge: false` in config — the tool simply doesn't exist as far as the client knows.

### Tasks primitive

Long-running tools return:

```json
{
    "content": [{"type": "text", "text": "Started ... (job_id=task-abc)..."}],
    "tasks": [{
        "taskId": "task-abc",
        "status": "running",
        "title": "...",
        "created": <unix-time>
    }],
    "_meta": {"job_id": "task-abc"}
}
```

The MCP 2025-11-25 spec for Tasks is research-grade — the capability shape (`tools.tasks: true` vs top-level `tasks: {}`) is ambiguous in the docs we fetched (research brief 03). foundry-server declares BOTH (per spec-review M3 fix) and lets the client accept whichever shape it parses. VS Code 1.107+ recognizes `tasks` in the response and shows inline progress UI.

### Job manager

`JobManager` tracks subprocess jobs in memory (no persistence — jobs die with the server). Each `Job`:

- Unique ID: `task-<12-hex-chars>`
- Spawned via `subprocess.Popen` (text mode, stdout/stderr captured to pipes)
- Watched by a background thread that calls `communicate(timeout=N)` and writes back to `Job.exit_code` / `Job.status` / `Job.output_lines`
- Cancel: SIGTERM, wait 500ms, SIGKILL if still alive
- Concurrency cap: configurable (default 8). Above cap, `JobManager.spawn` raises `RuntimeError`.

### Skill registry

`SkillRegistry` enumerates `~/.vs-code-foundry/skills/<dir>/SKILL.md`. Parses frontmatter via regex (no YAML library — stdlib only). Returns `{name, description, path, source}`.

Opt-in `~/.claude/skills/` reading requires BOTH `read_claude_skills: true` in config AND `include_claude: true` per-call. Defense in depth — defense against accidental coupling.

### Resources

Three URI families:

- `foundry://config` — current `~/.vs-code-foundry/config.json` (read-only via MCP)
- `foundry://agents/<name>` — read a persona file at `~/.vs-code-foundry/agents/<name>.agent.md`
- `foundry://design/<filename>` — read a design doc at `<workspace>/docs/plans/<filename>` (limited to recent 20 in `resources/list`)

Resources are surfaced to chat via "Add Context → MCP Resources" or `#foundry://...` inline references.

### Sampling capability

Declared in `initialize`, but not currently used by any built-in tool. Future: a persona may want to summarize a long subprocess output using the user's currently-selected Copilot model. Sampling lets foundry-server request that completion through the chat host, sharing the user's auth/billing.

## Installer architecture

```
User: install-foundry.cmd                    or          install-foundry.sh
        │                                                 │
        │ (Windows enterprise-hardened wrapper)            │ (POSIX wrapper)
        │                                                 │
        ▼                                                 ▼
        pwsh.exe -NoProfile -NonInteractive -File    bash install-foundry.sh
                install-foundry.ps1                  (which exec's python3)
        │                                                 │
        │ (PowerShell wrapper: CmdletBinding,              │
        │  named params, no dot-source, &)                 │
        │                                                 │
        └────────────────────┬────────────────────────────┘
                             │
                             ▼
                  python3 install-foundry.py <args>
                             │
                             │  install-foundry.py:
                             │   1. ask 4 questions (or accept --yes defaults)
                             │   2. check prerequisites (python, code, copilot,
                             │      codex, gemini, [claude if --enable-claude-bridge])
                             │   3. copy server.py → ~/.vs-code-foundry/server/
                             │   4. copy 5 personas → ~/.vs-code-foundry/agents/
                             │   5. copy skill family → ~/.vs-code-foundry/skills/
                             │   6. write config.json (version, claude bridge state, timeouts)
                             │   7. IF --workspace: deploy templates to workspace
                             │      INCLUDING customizing .vscode/mcp.json with sys.executable
                             │   8. smoke test (initialize + tools/list + foundry_health)
                             │   9. print one-click vscode:mcp/install?<json> deeplink
                             ▼
                  Result: ~/.vs-code-foundry/ populated; optional workspace files in place
```

The `_customize_mcp_template()` function in `install-foundry.py` is the cross-platform Python-path fix:

```python
def _customize_mcp_template(template_path: Path, foundry_home: Path) -> dict:
    cfg = json.loads(template_path.read_text(encoding="utf-8"))
    server_path = foundry_home / "server" / "foundry_server.py"
    cfg["servers"]["foundry"]["command"] = sys.executable  # NOT "python3"
    cfg["servers"]["foundry"]["args"] = ["-u", str(server_path)]
    ...
    return cfg
```

On Windows, `sys.executable` is `C:\Python310\python.exe` (or wherever Python is installed). On Linux/macOS, `/usr/bin/python3` or `/usr/local/bin/python3`. VS Code launches the MCP server using this absolute path, so the `python3`-not-in-PATH-on-Windows trap is avoided entirely.

## Workspace integration

Once installed, the user's workspace has:

```
<workspace>/
├── AGENTS.md                        ← project conventions (cross-tool: Copilot + Codex + Gemini all read)
├── .vscode/mcp.json                 ← wires foundry-server (uses 'servers' key, NOT 'mcpServers')
├── .github/
│   ├── copilot-instructions.md      ← workspace-specific Copilot guidance
│   └── agents/
│       ├── foundry.agent.md         ← workspace copy (canonical for that workspace)
│       ├── forge.agent.md
│       ├── bob.agent.md
│       ├── alf.agent.md
│       └── pa.agent.md
└── .foundry-backup/<timestamp>/     ← any files that were overwritten get backed up here
```

VS Code Copilot Chat reads `.github/agents/*.agent.md` natively. The user types `@foundry` and Copilot loads `foundry.agent.md` as the persona for that chat turn.

## Multi-model orchestration

Three concurrent layers (see [`../skills/vs-code-copilot-foundry/references/multi-model.md`](../skills/vs-code-copilot-foundry/references/multi-model.md) for the full reference):

1. **Narrator** — User picks Copilot model in the chat dropdown. That model is the "voice" of every persona for the duration of the chat turn.
2. **Persona fallback chain** — Each `*.agent.md` declares a `model:` array. Copilot tries top-to-bottom.
3. **Sub-task delegation** —
   - Native: `runSubagent('foundry-critic', {model: 'GPT-5.5', prompt: '...'})` — depth ≤ 5, sub-model ≤ parent cost-tier
   - Deep cross-CLI: `foundry_codex` / `foundry_gemini` MCP tools spawn the actual CLI subprocess (full Codex / Gemini agent loop with its own auth + tools)
   - OPT-IN deep Claude: `foundry_claude` (off by default; opt in via `~/.vs-code-foundry/config.json`)

## Security model

| Concern | Mitigation |
|---|---|
| Prompt injection from web content | Built-in Copilot has 2-step web-fetch confirmation; foundry-server inherits |
| Subprocess command injection | All subprocess calls pass `cmd` as a list (no shell=True), not a single string |
| Reading sensitive files via `foundry://design/*` resource | Resource handler limits to `<workspace>/docs/plans/*.md`; doesn't traverse parents |
| Accidental ~/.claude/ reads | Defense in depth: `read_claude_skills: true` config flag AND `include_claude: true` param |
| Persistent secrets in mcp.json | `${input:...}` MCP secret prompts for any sensitive values; stored in VS Code secret storage |
| Zone Identifier blocking on Windows | Cmd wrapper detects and prints remediation; no scripts are signed in v0.1.x |

## Personal-os subsystem

In v0.3.0 the former `vs-code-personal-os` repo was subtree-merged under [`personal-os/`](../personal-os/) and now ships as a co-resident subsystem on the same MCP transport. The deep dive — pillars, runtime model, state schema, coordination protocols — lives at [`../personal-os/docs/kit-functional-spec.md`](../personal-os/docs/kit-functional-spec.md). This section is the foundry-side overview.

### What it adds

- **`@kit` persona** — sixth Foundry custom Copilot agent. Operates at **universal altitude** (across all your workspaces, life-level), in contrast to `@pa`'s workspace altitude. Invoked in Copilot Chat in the dedicated personal-os workspace; deployed by the same installer as the other 5 personas.
- **`personal-os-server`** — second MCP server (`~/.vs-code-foundry/personal-os/server/personal_os_server.py`), co-registered alongside `foundry-server` in the workspace `.vscode/mcp.json`. Same Python stdlib stdio transport, MCP spec 2025-11-25, BOTH-shape Tasks capability declaration (foundry's M3 fix).
- **14 MCP tools** — under R4's per-server budget. Tool namespace prefixed `personal-os.*` by VS Code's server-key convention; no name collision with foundry's `foundry.*` tools.

### The 14 `kit_*` MCP tools

| Tool | Purpose | R/W |
|---|---|---|
| `kit_health` | pre-flight check (paths, db, foundry detected?, wiki bound?) | R |
| `kit_status` | render current cross-workspace dashboard as markdown | R |
| `kit_refresh` | recompute brief, rewrite `morning-brief.md`, return change summary | W |
| `kit_task_create` | add a task (workspace-scoped or life-scoped) | W |
| `kit_task_update` | change status / details / due date | W |
| `kit_task_list` | filtered query (by status / workspace / due) | R |
| `kit_scaffold_project` | generate PROJECT/HANDOVER/tasks bundle, write to target dir, open VS Code | W |
| `kit_queue_prompt` | write a JSON prompt envelope to `outbox/<target-ws>/`; record delegation | W |
| `kit_outbox_show` | enumerate pending outbox prompts across all target workspaces | R |
| `kit_inbox_list` | enumerate pending escalations (across all source workspaces) | R |
| `kit_inbox_resolve` | mark an escalation resolved; write resolution into target workspace's outbox | W |
| `kit_note_preference` | explicit preference capture → personalization wiki write | W |
| `kit_resume` | emit "where you left off" summary from checkpoint + event tail | R |
| `kit_register_workspace` | add a foundry workspace to KIT's registry | W |

### Persistent state — `~/.vs-code-foundry/personal-os/`

Single state root under foundry's unified `~/.vs-code-foundry/` (per R2). The personal-os subdirectory is owned by `personal-os-server`; foundry-server never writes there.

```
~/.vs-code-foundry/personal-os/
├── kit.db                       ← SQLite WAL: tasks, sessions, delegations, personas-cache
├── events.jsonl                 ← append-only action log
├── personas-registry.json       ← cached, validated persona inventory
├── workspaces.json              ← registered foundry workspaces (id → path + metadata)
├── config.json                  ← personal-os runtime config
├── server/personal_os_server.py ← personal-os-server install copy
├── state/
│   ├── last-session.json        ← atomic checkpoint (heartbeat)
│   ├── scratchpad/<sid>.md      ← per-session work notes
│   └── session-history.jsonl    ← one-line summary per closed session
├── outbox/<target-ws>/<iso>.json  ← KIT → workspace queued prompts (JSON envelopes)
├── inbox/<src-ws>/<iso>.json      ← workspace → KIT escalations
└── cache/                        ← Phase 4: Confluence/Jira local caches
```

`PERSONAL_OS_HOME` env var still respected — defaults to `${FOUNDRY_HOME:-~/.vs-code-foundry}/personal-os/`. Legacy `~/.vs-code-personal-os/` (pre-merge v0.1 layout) triggers an installer fail-fast with three migration options (preserve via `mv`, discard, or keep legacy via env override). The `--migrate-legacy` flag performs the `mv` with a timestamp backup.

### Cross-workspace coordination

- **KIT → foundry workspace**: `kit_queue_prompt` writes a JSON envelope to `outbox/<target-workspace-id>/<iso>-<seq>.json`. Reveal is queue-based (not push) — the user opens the target workspace and either `@kit outbox` self-surfaces it or foundry's `@pa` reads from its sibling inbox path (Phase 3 R12 backport).
- **foundry workspace → KIT**: workspace-side `@pa` writes a `needs_user_input` escalation to KIT's `inbox/<source-workspace-id>/`. KIT surfaces in the morning brief; `kit_inbox_resolve` writes the resolution back into the source workspace's outbox.
- **KIT reads foundry state RO**: `kit_status` opens `~/.vs-code-foundry/tasks.db` via `sqlite3.connect('file:...?mode=ro', uri=True)` and reads `~/.vs-code-foundry/status/<workspace-id>.json`. Defense in depth — sqlite URI mode prevents accidental writes even if logic errs.

### Why two servers, not one merged server

Tool-count budget (R4 — 128 per chat). Foundry surfaces ~15-16 tools; KIT surfaces 14. Two co-registered servers stay well clear of the cap while keeping namespaces, mutexes, and migration paths cleanly separated. VS Code's server-key prefixing means the user-visible call shape is just `foundry.foundry_codex(...)` vs `personal-os.kit_status(...)` — no aliasing, no namespace collisions. See [`../personal-os/docs/kit-functional-spec.md`](../personal-os/docs/kit-functional-spec.md) §"Runtime model" for the full rationale.

## See also

- [design.md](design.md) — original 2026-05-11 fork-architecture decision doc
- [spec-review.md](spec-review.md) — subagent review of the design
- [plans/2026-05-18-personal-os-merge-design.md](plans/2026-05-18-personal-os-merge-design.md) — v0.3.0 merge architecture
- [conventions.md](conventions.md) — coding conventions + Windows hardening rules
- [CONTRIBUTING.md](CONTRIBUTING.md) — dev loop
- [../PROJECT.md](../PROJECT.md) — component overview
- [../personal-os/docs/kit-functional-spec.md](../personal-os/docs/kit-functional-spec.md) — KIT v0.1 functional spec (deep dive)
- [../skills/vs-code-copilot-foundry/SKILL.md](../skills/vs-code-copilot-foundry/SKILL.md) — skill family
- [../skills/vs-code-copilot-foundry/references/architecture.md](../skills/vs-code-copilot-foundry/references/architecture.md) — currently a 4-line stub; see tasks.md #2 for v1.2 work
