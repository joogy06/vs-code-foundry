# Design: vs-code-personal-os

> **Superseded as decision record on 2026-05-12.** This file is the **founding-discussion history**: how the project was scoped, what alternatives were considered, what was rejected and why. The authoritative v0.1 contract — including the locked tool list, file formats, protocols, and the locked-decision recap — lives in [`kit-functional-spec.md`](kit-functional-spec.md). The cross-CLI deliberation that adjusted that spec on 2026-05-12 lives in [`kit-deliberation-2026-05-12.md`](kit-deliberation-2026-05-12.md). Read those if you want current decisions; read this if you want rationale.

Founding design doc. Captures the 2026-05-11 conversation that scoped this project.

## Origin

The user, an IT developer/manager on Windows 11 Pro Enterprise Hardened, was using `vs-code-foundry` (sibling project) for coding work. Foundry's `@foundry → @forge → @bob → @alf → @pa` cascade handles coding within a single workspace beautifully, but the user wanted a **universal layer above** — something aware of *all* projects/workspaces/tasks, supporting day-planning, scheduling, and IT-developer/manager workflows.

## Problem statement

The user needs an agent that:

1. **Tracks tasks across all workspaces** (not just the currently-open one)
2. **Surfaces "needs user input" alerts** from any workspace's coding sessions
3. **Schedules** time-based tasks ("remind me at 9am to review PR #123")
4. **Plans the day** — what's overdue, what's blocked, what's the focus?
5. **Coaches** — acts as a personal coach for an IT manager: career, time management, reflection
6. **Bridges to enterprise tools** — Confluence pages as context, Jira issues as tasks
7. **Works on hardened Windows** — no admin, no Task Scheduler, no policy bypass
8. **Does not over-engineer** — no background services, no daemons, no complex sync logic

## Where it fits (altitude separation)

```
ALTITUDE           │ Project               │ Agent personas
───────────────────┼───────────────────────┼─────────────────────────────────
universal          │ vs-code-personal-os   │ @desk (master)
                   │                       │ (+ maybe @coach, @scheduler
                   │                       │   later if scope warrants)
───────────────────┼───────────────────────┼─────────────────────────────────
workspace coding   │ vs-code-foundry       │ @foundry, @forge, @bob, @alf,
                   │                       │ @pa (workspace-scoped tasks)
───────────────────┼───────────────────────┼─────────────────────────────────
shared infra       │  Each project owns its state; can read each other's
                   │  files when both installed. No required dependency.
```

## Why a separate project, not a foundry feature

Three reasons we landed on **sibling, not absorption**:

1. **Different altitude**. Foundry is for *coding* in *a workspace*. Personal-os is for *life* across *all workspaces*. Mixing them muddles foundry's clear purpose.
2. **Different optionality**. A user might want foundry without personal-os, or personal-os without foundry. Sibling design lets either be installed independently.
3. **Tool budget**. VS Code Copilot caps tools per chat request at **128** (R4). Foundry uses ~16. If personal-os adds 10-15 more, and they're both bundled, we burn through ~30 tools just on these two — fine, but no headroom. Sibling design lets users selectively enable.

The overlap with foundry's `@pa` is **real but bounded**:
- `@pa` is workspace-scoped (tasks for THIS workspace only). It logs to foundry's `tasks.db` under `workspace_id`.
- `@desk` is cross-workspace (tasks across ALL workspaces, plus non-coding life tasks). It logs to personal-os's own `tasks.db`.
- Resolution: harden `@pa`'s scope-rule in `pa.agent.md` ("never query other workspaces"); `@desk` operates at universal altitude only.

## Architecture decisions

### A. Runtime model — NO daemon, NO Task Scheduler

The temptation was to build a background scheduler (daemon, schtasks, cron) for "wake me up at 9am" reliability. **Rejected** for three reasons:

1. **Enterprise lockdown.** User's target machine has Task Scheduler restricted by GPO. Daemons typically need elevation or AppLocker exceptions.
2. **User pushback.** User explicitly said: *"we don't want to use windows scheduler due to enterprise setup where most things is locked down --- we can include a link in start menu/startup"*.
3. **Over-engineering.** A daemon-based scheduler adds: process lifecycle, supervisor logic, sleep/wake handling, catch-up logic, observability, restart on crash. All for "fire something at 9am" — which can be handled by simpler means.

**The simple version**:

```
User logs in
  → Startup-folder shortcut launches VS Code
  → VS Code opens personal-os workspace
  → personal-os-server (MCP) spawned by VS Code via stdio
  → @desk persona available in Copilot Chat
  → @desk reads tasks.db / schedule.db, surfaces what's due
  → if VS Code is closed, nothing fires — user reopens, @desk catches up
```

This is **good enough** for the user's workflow because VS Code is open during work hours anyway. The Startup-folder shortcut ensures it auto-opens at login.

### B. State location

Decision: **`~/.vs-code-personal-os/`** (Unix-style, matches foundry).

Alternative considered: `%LOCALAPPDATA%\vs-code-personal-os\` (Windows-idiomatic). Defer to Phase 1; both work on Win 11.

State contents:
- `config.json` — runtime config
- `tasks.db` — SQLite, life tasks
- `schedule.db` — SQLite, scheduled items (read on `@desk` invocation, not by daemon)
- `actions.jsonl` — append-only log
- `inbox/<workspace_id>/*.json` — cross-workspace messages from foundry workspaces
- `outbox/<workspace_id>/*.json` — messages TO foundry workspaces (for `@desk` to dispatch)
- `secrets.json` (chmod 600) — API tokens for Confluence/Jira

### C. Server topology — independent MCP, shared filesystem state

Three options considered:
- **A. Sidecar** — personal-os-server as a separate stdio MCP alongside foundry-server. Two processes per VS Code window.
- **B. Extend** — personal-os adds `desk_*` tools to foundry-server. One process. Risks bloating foundry past R4's tool budget.
- **C. Independent + shared state files** — personal-os-server independent. Reads foundry's state files when needed. ← **chosen**.

Rationale for C: foundry stays small, personal-os evolves at its own pace, neither is locked in by the other. Filesystem state (SQLite + JSONL) is the integration surface.

### D. Master persona naming

Candidates considered: `@desk`, `@hub`, `@day`, `@brief`, `@coach`, `@osa` ("OS agent").

**Chosen (provisional): `@desk`** — calm, conceptually distinct from `@pa`, reads naturally (*"@desk, what's on for today?"*).

Not locked. Can change in Phase 1 if a better name emerges from working with the persona.

### E. Cross-workspace dispatch protocol

Filesystem-based inbox/outbox, **polled on `@desk` invocation** (not by a watcher daemon):

```
~/.vs-code-personal-os/
├── inbox/                       ← @desk reads
│   ├── <workspace_id_A>/
│   │   ├── <task_id>.json       ← message from workspace A to @desk
│   │   └── ...
│   └── <workspace_id_B>/
└── outbox/                      ← @desk writes; workspace agents read
    ├── <workspace_id_A>/
    │   └── <task_id>.json       ← dispatch from @desk to workspace A
    └── <workspace_id_B>/
```

Workspace agents (foundry's `@pa`, etc.) read their bucket when invoked. No real-time push. Polling on user interaction is the cadence.

### F. Scheduling without a daemon

Schedule entries live in `schedule.db`. When the user invokes `@desk`, `@desk` runs a "tick" — SELECT scheduled items where `fire_at <= now() AND fired = false`, dispatches them (writes to outbox or surfaces in chat), marks fired. If user doesn't open VS Code, nothing fires; on next open, all overdue items fire at once (with lateness annotation).

**Lateness tolerance**: each scheduled item can declare a `stale_after_s` field — if the item is overdue by more than that, `@desk` skips it (e.g., "ping me at 9am to start standup" is useless at 11am).

### G. Confluence + Jira bridges

Port the shape from Claude's `pa-server` (which already has `pa_sync_confluence` / `pa_sync_jira`). The pattern:
- REST client via stdlib `urllib` + `json`
- API tokens from `secrets.json` (chmod 600)
- Polled on `@desk` invocation, NOT background
- Cached locally (Confluence pages → markdown in `~/.vs-code-personal-os/cache/confluence/`)
- Conflict resolution: prefer remote, log to `actions.jsonl`

### H. VSIX plugin — DEFERRED

A VSIX could add:
- Status bar item with task count
- Notifications for "needs you" inbox items
- Command palette entries (focus to workspace, open personal-os workspace, etc.)
- Settings UI for credentials

**Deferred to Phase 5.** Only build if Phases 1-4 prove the value. Chat-only UX may be sufficient.

## Alternatives considered (and rejected)

| Alternative | Why rejected |
|---|---|
| Background daemon for scheduling | Over-engineered; needs elevation/AppLocker exceptions; user explicit pushback |
| Windows Task Scheduler integration | Locked down in user's enterprise environment |
| Absorb into foundry as a `@foundry-pa` super-persona | Muddles altitude separation; foundry's purpose is *coding* |
| WebSocket / SSE for real-time cross-workspace updates | Over-engineered; polling on user interaction is enough |
| One MCP server for both projects | Tool budget pressure; coupling; harder to evolve independently |
| Stop at `@pa` enhancement in foundry | Doesn't solve cross-workspace / universal-altitude needs |

## Constraints (HARD)

1. Windows 11 Pro Enterprise Hardened (primary)
2. No admin / no GPO modifications
3. No Task Scheduler / no daemons / no background services
4. No PowerShell ExecutionPolicy bypass; no dot-source; no `-Command`
5. Python stdlib only
6. No `Co-Authored-By: Claude` in commits
7. Everything in `%USERPROFILE%`
8. VS Code 1.107+ + GitHub Copilot Chat front-end
9. Inherit foundry R1 hardening verbatim

## Open questions (deferred to Phase 1)

1. **State directory final location**: `~/.vs-code-personal-os/` vs `%LOCALAPPDATA%\vs-code-personal-os\`?
2. **Master persona final name**: `@desk` or alternative?
3. **MCP server name** in `.vscode/mcp.json`: `personal-os` or `desk`?
4. **Workspace location convention**: `%USERPROFILE%\personal-os-workspace\` fixed, or user-configurable?

Answers feed into Phase 1's installer + persona body.

## See also

- [HANDOVER.md](../HANDOVER.md) — context entry point for new sessions
- [PROJECT.md](../PROJECT.md) — architecture map
- [AGENTS.md](../AGENTS.md) — full dev rules
- [tasks.md](../tasks.md) — phased backlog
- [docs/conventions.md](conventions.md) — coding conventions
- Sibling: `/path/to/vs-code-foundry/`
