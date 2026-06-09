# KIT — v0.1 functional spec

> **Status**: locked 2026-05-12 after cross-CLI deliberation (Claude challenger + Codex + Gemini). This is the authoritative contract for what KIT does in v0.1. The exploratory history that led here lives in [`design.md`](design.md); the verdicts that adjusted this doc live in [`kit-deliberation-2026-05-12.md`](kit-deliberation-2026-05-12.md); this doc is what Phase 1 builds from.

## Purpose

**KIT** is the master command-desk persona for vs-code-personal-os — a personal assistant operating at **universal altitude** (cross-workspace, life) above vs-code-foundry's workspace-scoped coding cascade. KIT is invoked as `@kit` inside GitHub Copilot Chat in the dedicated personal-os workspace.

In one sentence: **KIT is a forge-for-workspaces plus a cross-window orchestrator with a memory** — it scopes new projects, watches and nudges other VS Code sessions, captures your working preferences, and survives reboots.

## Altitude & scope

| | foundry's `@pa` | KIT |
|---|---|---|
| Altitude | Workspace (this repo) | Universal (across all workspaces) |
| Reads | foundry's own tasks.db (its workspace) | own tasks.db + each foundry workspace's tasks.db (read-only) + foundry status files |
| Writes | foundry's own tasks.db | own tasks.db, own event log, own scratchpad, queued outbox prompts, personalization wiki |
| Delegates to | foundry's @bob / @forge / @alf in same window | foundry agents in **other** VS Code windows via queue + reveal |
| Lifecycle | When user opens the workspace | When user logs in (Startup-folder `.lnk` opens the personal-os workspace) |

The two never overlap on writes. KIT is strictly RO on foundry's state.

## The five pillars

### Pillar A — Status surface

**What it does**: surfaces "what's on for today" across all known workspaces.

**Inputs**
- own tasks.db (KIT-owned tasks)
- each registered foundry workspace's tasks.db (RO via `sqlite3.connect('file:...?mode=ro', uri=True)`)
- each registered foundry workspace's status files (`~/.vs-code-foundry/status/<workspace-id>.json`)
- the cross-workspace inbox (`~/.vs-code-personal-os/inbox/<source-ws>/*.md`)

**Outputs**
- a refreshed `morning-brief.md` in the workspace root
- on-demand chat response when user invokes `@kit status`

**Cadence**: written at MCP server `initialize` (workspace open) and after any task-mutating tool call. Refresh-on-demand via `@kit refresh`.

### Pillar B — Project bootstrapper

**What it does**: takes a brief from the user, produces a workspace-ready handover bundle, drops it in a target dir, opens a new VS Code window on it. The new workspace's foundry then picks up from the scaffold.

**Output bundle** (the same shape as this very repo's Phase 0 output):
- `PROJECT.md` — architecture map skeleton
- `HANDOVER.md` — context entry point
- `tasks.md` — phased backlog with Phase 0 already checked
- `AGENTS.md` (+ `CLAUDE.md` symlink) — inheriting hardening rules from a template
- `README.md`, `.gitattributes`, `.gitignore`, `LICENSE`
- `.wiki/WIKI.md` starter
- `agents/` stubs

**v0.1 mechanism**: pure templating with the user's brief filled into placeholders. No forge cycle inside KIT yet (the new workspace's `@foundry` runs forge itself once opened).

**Future**: KIT can graduate to running a forge cycle internally before emitting the bundle, producing pre-decided architecture decisions. Not v0.1.

### Pillar C — Cross-window orchestrator

**What it does**: KIT writes prompt files into a per-target-workspace outbox. The mechanism is a *queue*, not a push. Honest framing: until foundry's Phase 3 backport lands, "reveal" depends on the user opening the target workspace and either KIT or a future foundry `@pa` reading the inbox.

**v0.1 mechanism: queue**

KIT writes a prompt file:

```
~/.vs-code-personal-os/outbox/<target-workspace-id>/<ISO-timestamp>-<seq>.json
```

JSON envelope (NOT YAML+markdown — stdlib has no YAML parser, and Pillar C resolution needs typed access to metadata):

```json
{
  "version": 1,
  "from_workspace": "vs-code-personal-os",
  "from_persona": "kit",
  "to_workspace": "auth-refactor",
  "to_persona": "bob",
  "priority": "high",
  "expires_after_h": 24,
  "created_at": "2026-05-12T14:32:17Z",
  "subject": "Pick up the auth refactor",
  "body_md": "# bob — auth refactor\n\nDeprecate the old session-token storage..."
}
```

The `body_md` field carries the human-rendered prompt as a markdown string; when a target workspace's @pa renders it, it renders the markdown directly. No frontmatter parsing needed — just `json.loads`.

**v0.1 reveal options** (in order of preference KIT will try):

1. **Self-surface via `kit_outbox_show`** (always available, no foundry dependency). The morning brief always includes a "Pending out" section listing all queued prompts across all target workspaces with summary + age. The user can ask `@kit outbox <workspace>` to see full bodies and `@kit outbox cancel <id>` to retract a queued prompt.
2. **Foundry-side @pa reveal** (Phase 3 R12 backport). When foundry's `@pa` is updated to read `~/.vs-code-personal-os/outbox/<this-workspace>/*.json`, queued prompts surface in the target workspace's chat on next open.
3. **Manual** — user opens the JSON file under `outbox/<ws>/` from VS Code's file explorer.

**Auto-injection** into Copilot Chat (the "magic" version) requires a VSIX. Deferred to Phase 5.

**Foundry-side dependency**: tracked in [tasks.md](../tasks.md) Phase 3 as the cross-repo R12 backport. KIT v0.1 ships *without* this — the self-surface path makes the feature complete on day one.

### Pillar D — Personalization (explicit-only in v0.1)

**What it does (v0.1)**: KIT captures preferences only when the user *explicitly* asks. No silent inference, no automatic pattern detection. Capture is via the `kit_note_preference` tool ("remember I prefer X") and a `@kit remember <text>` slash form.

**Why explicit-only for v0.1** (cross-CLI deliberation 2026-05-12, 3-of-3): the MCP server cannot observe the user's chat content — only the tool calls KIT receives. Pattern detection over tool-arg histograms is feasible but under-specified for v0.1 and would generate noise that destroys trust in the "KIT noticed" channel. Defer pattern detection to Phase 1.5 where the observation source (events.jsonl tool-arg histograms) is properly designed.

**Storage**: a user-level **shared wiki** at `~/wiki-local/personal/`, registered in `~/.wiki-registry.yaml` with `role: shared`. KIT writes; Claude Code / Codex / Obsidian / any other tool reads. Preferences travel with you, not locked to KIT. The wiki may not exist on first run — `kit_note_preference` creates it on demand.

**Page layout** (markdown — wiki skill compatible)
- `WIKI.md` — wiki index (auto-created on first preference)
- `kit-profile.md` — current confirmed preferences (one section per category: output-style, task-defaults, delegation-routing, ...)
- `kit-changelog.md` — append-only log of preference changes (when, what, why-string from user)

**Phase 1.5 expansion (NOT in v0.1)**: passive observation over `events.jsonl` (tool-arg histograms only, NOT chat content). Threshold ≥ 3 observations across ≥ 2 sessions. Surfaced as "KIT noticed" in morning brief with confirm-before-save flow.

### Pillar E — Resilience / continuity

**What it does**: ensures KIT remembers where you were after a crash, reboot, network blip, or VS Code restart.

**What survives by default**
- `tasks.db` — opened with `PRAGMA journal_mode=WAL`. SQLite stdlib handles durability.
- `events.jsonl` — append-only event log. Every KIT action gets one line. JSONL is friendly to grep / replay / human inspection.
- The wiki for personalization, the outbox, the inbox — all plain files.

**The three resilience primitives**

1. **Append-only event log** (`~/.vs-code-personal-os/events.jsonl`)

   Every meaningful KIT action writes one JSON object on its own line:

   ```json
   {"ts":"2026-05-12T14:32:17.413Z","session_id":"sess-2026-05-12-1320","actor":"kit","action":"queue_prompt","args":{"target_workspace":"trading-bot","persona":"bob","prompt_path":".../outbox/trading-bot/2026-05-12T143215-001.md"},"result":"queued"}
   ```

   Replayable by reading top-to-bottom. Truncated only via explicit rotation (e.g., weekly archive into `events.YYYY-WW.jsonl.gz`).

2. **Last-session checkpoint** (`~/.vs-code-personal-os/state/last-session.json`)

   Atomically rewritten (write to temp file + `os.rename`) after every KIT tool call. Holds:

   ```json
   {
     "session_id": "sess-2026-05-12-1320",
     "started_at": "2026-05-12T13:20:00Z",
     "last_action_at": "2026-05-12T14:32:17Z",
     "last_action": "queue_prompt",
     "current_focus_task_id": 42,
     "current_focus_workspace": "vs-code-personal-os",
     "recent_events": ["..."],
     "scratchpad_path": "state/scratchpad/sess-2026-05-12-1320.md"
   }
   ```

   On next session start, the morning-brief reads it and renders a "Resuming from" section if `last_action_at` is recent.

3. **Per-session scratchpad** (`~/.vs-code-personal-os/state/scratchpad/<session-id>.md`)

   When you and KIT accumulate intermediate notes during a long conversation (decisions made, options considered, half-formed thoughts), KIT writes them here as it goes. Not relying on Copilot Chat's volatile context. Pinned in the morning-brief's "Resuming from" link.

**Honest boundary**: KIT cannot persist GitHub Copilot Chat's conversation thread itself — that's owned by VS Code/Copilot. After a crash, the chat window may or may not still hold dialogue. What KIT can do is reconstruct *its own* actions and notes; combined with the morning brief, that's usually enough to pick up.

**Wifi loss**: KIT keeps working — all state is local. What breaks is Copilot Chat (needs network for the LLM) and any Confluence/Jira sync (Phase 4). When wifi returns, KIT picks up untouched.

## Non-goals (what KIT is NOT)

Defense against scope creep. KIT will refuse / route these elsewhere:

| Not KIT's job | Why | Where it lives |
|---|---|---|
| Background daemon / service | R11 (AGENTS.md): hardened Windows policy + over-engineering | Doesn't exist |
| Windows Task Scheduler / cron / launchd | R11 + enterprise GPO | Doesn't exist |
| File watchers (inotify, watchdog) | R11 + no pip deps | Polling on user interaction is the cadence |
| Real-time push between VS Code windows | Requires VSIX + IPC | Phase 5 (deferred) |
| Coding (refactors, implementations, design of code) | foundry's altitude | Delegate to `@bob` / `@forge` in the target workspace |
| Workspace-scoped task tracking | foundry's `@pa` | `@pa` keeps its scope per CLAUDE.md inheritance |
| Auto-running things you didn't ask for | Trust + control | Confirm-before-save is the rule (Pillar D) |
| Cross-CLI meta-router (Claude/Codex/Gemini/Copilot capability registry) | Future expansion only | Phase 4+, not v0.1 |
| Email triage, calendar sync, Pomodoro tracking | Out of v0.1 scope (R11) | Phase 6+ if ever |

## Runtime model

```
Windows login
  │
  ▼
%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\personal-os.lnk
  │  target: code.exe %USERPROFILE%\personal-os-workspace\
  ▼
VS Code opens the personal-os workspace
  │  .vscode/mcp.json registers:
  │    - personal-os-server  (THIS project's stdio Python MCP server)
  │    - foundry-server      (sibling; optional but co-registered by default
  │                            so @kit can delegate via foundry/* tools)
  ▼
personal-os-server is spawned by VS Code (stdio)
  │  on `initialize`:
  │    1. open ~/.vs-code-personal-os/kit.db (WAL mode)
  │    2. open events.jsonl for append
  │    3. read state/last-session.json
  │    4. enumerate ~/.vs-code-personal-os/agents/ + ~/.vs-code-foundry/agents/
  │       into personas-registry.json — VALIDATED (see Persona enumeration
  │       safety below) with a 200ms hard time-cap; missing dirs are silently
  │       skipped (foundry not installed = standalone mode)
  │    5. poll foundry status files + inbox
  │    6. compose & write workspace_root/morning-brief.md
  │    7. start a new session: write fresh last-session.json
  │
  ▼
.vscode/tasks.json runOn:folderOpen task auto-opens morning-brief.md
  (BEST-EFFORT POLISH — cross-CLI 2026-05-12 flagged this as unreliable
   on hardened Win 11 due to Workspace Trust gating, AppLocker, and
   Restricted Mode silently dropping folderOpen tasks. The PRIMARY
   proactive surface is the persona body rule below.)
  │
  ▼
User opens Copilot Chat → @kit <anything>
  │
  │  KIT's persona body (PRIMARY PROACTIVE SURFACE — does not depend on
  │  workspace trust, AppLocker, or folderOpen reliability):
  │    - on first chat invocation of session, ALWAYS emit morning brief
  │      inline before answering the user's actual prompt
  │    - route delegations via foundry/* MCP tools (in-window) or
  │      personal-os/kit_queue_prompt (cross-window outbox)
  │    - personalization in v0.1 is explicit-only via kit_note_preference;
  │      NO passive observation in v0.1 (deferred to Phase 1.5)
  │
  ▼
Every KIT action:
  - append event to events.jsonl
  - atomically rewrite state/last-session.json
  - if scratchpad-worthy, append to state/scratchpad/<sid>.md
```

## State & persistence

### File layout

```
~/.vs-code-personal-os/              ← KIT owns; foundry never writes here
├── config.json                       runtime config (workspace registry, defaults)
├── kit.db                            SQLite WAL — tasks, sessions, delegations, preferences-cache
├── events.jsonl                      append-only event log
├── state/
│   ├── last-session.json             heartbeat checkpoint (atomically rewritten)
│   ├── scratchpad/<sid>.md           per-session work notes
│   └── session-history.jsonl         one-line summary per closed session
├── outbox/<target-ws>/               queued prompts KIT → workspace (JSON envelopes)
│   ├── <ISO-timestamp>-<seq>.json
│   └── consumed/                     prompts the target workspace acknowledged
├── inbox/<source-ws>/                escalations workspace → KIT (JSON envelopes)
│   ├── <ISO-timestamp>-<seq>.json
│   └── resolved/                     resolved escalations (with resolution note)
├── personas-registry.json            cached enum of known personas across workspaces
├── workspaces.json                   user-registered workspaces (id → path + metadata)
└── cache/                            Phase 4: confluence/jira local caches

~/wiki-local/personal/                KIT's personalization wiki (NOT under personal-os/)
├── WIKI.md                            wiki index
├── kit-profile.md                    confirmed preferences
├── kit-observations.md               pending pattern observations
└── kit-changelog.md                  append-only preference history

~/.vs-code-foundry/                   foundry-owned; KIT reads RO only
├── tasks.db                          foundry's per-workspace tasks (RO read by KIT)
└── status/<workspace-id>.json        foundry-emitted status files (RO read by KIT)
```

### `kit.db` schema (v0.1)

Connection PRAGMAs set on every open (writer and reader):

```sql
PRAGMA journal_mode=WAL;
PRAGMA busy_timeout=5000;          -- 5s wait on locks before failing
PRAGMA user_version=1;             -- v0.1 schema; bump on migrations
PRAGMA foreign_keys=ON;
```

Plus a process-wide `threading.Lock` in the Python server wraps every `BEGIN IMMEDIATE` transaction, so even if MCP becomes async in v0.2 the single-writer invariant holds.

Schema:

CREATE TABLE tasks (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  workspace_id  TEXT,                    -- nullable: life tasks have no workspace
  title         TEXT NOT NULL,
  status        TEXT NOT NULL CHECK(status IN ('pending','in_progress','blocked','done','cancelled')),
  priority      INTEGER DEFAULT 0,
  due_at        TEXT,                    -- ISO 8601
  source        TEXT,                    -- 'user'|'foundry'|'jira'|'confluence'
  source_ref    TEXT,                    -- e.g. 'JIRA-123', foundry task id, etc.
  notes         TEXT,
  created_at    TEXT NOT NULL,
  updated_at    TEXT NOT NULL
);
CREATE INDEX idx_tasks_status ON tasks(status);
CREATE INDEX idx_tasks_workspace ON tasks(workspace_id);
CREATE INDEX idx_tasks_due ON tasks(due_at);

CREATE TABLE sessions (
  id             TEXT PRIMARY KEY,        -- 'sess-YYYY-MM-DD-HHMM'
  started_at     TEXT NOT NULL,
  ended_at       TEXT,
  brief_path     TEXT,
  scratchpad_path TEXT,
  ended_reason   TEXT                     -- 'clean'|'crash'|'unknown'
);

CREATE TABLE delegations (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id      TEXT,
  target_workspace TEXT NOT NULL,
  target_persona  TEXT,                   -- '@bob', '@forge', etc.
  prompt_path     TEXT NOT NULL,          -- relative path under outbox/
  queued_at       TEXT NOT NULL,
  consumed_at     TEXT,
  resolution      TEXT                    -- 'acknowledged'|'dismissed'|'expired'
);

CREATE TABLE personas (
  workspace_id    TEXT NOT NULL,
  persona_name    TEXT NOT NULL,          -- 'bob', 'forge', 'pa', 'kit', etc.
  agent_file_path TEXT NOT NULL,
  last_seen       TEXT NOT NULL,
  PRIMARY KEY (workspace_id, persona_name)
);
```

Preferences live in the wiki (markdown, human-readable, cross-tool). `kit.db` caches the parsed view if needed for fast lookup, but the wiki is the source of truth.

### `events.jsonl` action vocabulary

Bounded closed set so the log stays parseable. v0.1:

`session_start`, `session_end`, `task_create`, `task_update`, `task_delete`, `scaffold_project`, `queue_prompt`, `consume_prompt`, `inbox_resolve`, `note_preference`, `confirm_preference`, `decline_preference`, `delegate_foundry_tool`, `register_workspace`, `enumerate_personas`, `refresh_brief`, `resume_session`.

Each line:

```json
{
  "ts": "ISO 8601 UTC",
  "session_id": "sess-...",
  "actor": "kit" | "user-confirmation",
  "action": "<one of the above>",
  "args": { ... action-specific ... },
  "result": "<short outcome string>"
}
```

### `last-session.json` shape

```json
{
  "session_id": "sess-2026-05-12-1320",
  "started_at": "2026-05-12T13:20:00Z",
  "last_action_at": "2026-05-12T14:32:17Z",
  "last_action": "queue_prompt",
  "current_focus": {
    "task_id": 42,
    "workspace": "vs-code-personal-os",
    "summary": "Drafting kit_scaffold_project schema"
  },
  "recent_events": [
    {"ts":"...","action":"task_update","summary":"..."},
    ... (last 5)
  ],
  "scratchpad_path": "state/scratchpad/sess-2026-05-12-1320.md"
}
```

Atomic write: `tempfile.NamedTemporaryFile(delete=False, dir=state_dir)` + `os.replace(tmp, target)`.

## Coordination protocols

KIT speaks three protocols with foundry workspaces (locked from the conversation: 1 + 2 + 3 layered).

### Protocol 1 — RO tasks.db read

Source: each registered foundry workspace's `~/.vs-code-foundry/tasks.db`. KIT opens read-only:

```python
sqlite3.connect(f"file:{path}?mode=ro&immutable=0", uri=True)
```

Derives passive status from task states (`status`, `updated_at`). Detects "stuck" tasks (`in_progress` with no update in N hours).

### Protocol 2 — Foundry status files (RO read)

Source: `~/.vs-code-foundry/status/<workspace-id>.json`, written by each foundry workspace on agent transitions.

```json
{
  "workspace_id": "auth-refactor",
  "workspace_path": "/home/user/work/auth-refactor",
  "updated_at": "2026-05-12T14:30:00Z",
  "agent_in_progress": "bob",
  "current_step": "implementing migration WP-3 of 7",
  "needs_user_input": false,
  "last_user_interaction": "2026-05-12T13:45:00Z"
}
```

Foundry-side change needed (Phase 3, R12 cross-repo backport): emit this file on every agent transition. Minimal — ~50 LOC in foundry-server.

### Protocol 3 — Escalation inbox (`needs_user_input`)

Source: `~/.vs-code-personal-os/inbox/<source-workspace-id>/<ISO-timestamp>-<seq>.json`, written by foundry workspaces when an agent explicitly blocks on the user.

JSON envelope (matches outbox shape — see Pillar C — for parser reuse):

```json
{
  "version": 1,
  "from_workspace": "auth-refactor",
  "from_persona": "bob",
  "created_at": "2026-05-12T14:32:17Z",
  "priority": "high",
  "expires_after_h": 24,
  "context_link": "/home/user/work/auth-refactor/docs/plans/auth-design.md#WP-3",
  "subject": "bob is blocked on a design decision",
  "body_md": "Should we deprecate the old session-token storage, or keep both during migration?\n\nSee: `/home/user/work/auth-refactor/docs/plans/auth-design.md#WP-3`"
}
```

KIT renders these in the morning brief's "Needs you" section. User resolves via `@kit inbox resolve <id> <yes|no|note>` → KIT writes the resolution into `outbox/<source-workspace>/` so the workspace's `@pa` picks it up when reopened.

This is the cross-repo R12 backport that makes Pillar C+E really sing: foundry workspaces can interrupt the user without polling, just by dropping a file.

### Persona enumeration safety

Surfaced as a blocker by Claude challenger on 2026-05-12. KIT enumerates `.agent.md` files across two trust boundaries (own dir + foundry dir). Without validation, hostile or malformed frontmatter could land in `personas-registry.json` and then in delegation prompts (a prompt-injection-via-agent-file vector).

Enumeration discipline (Phase 1 bob must implement):

1. **Time cap**: enumeration is wall-clock-bounded at 200ms total. If exceeded, stop and emit a "persona enumeration timed out at N agents" warning in `events.jsonl`.
2. **Allowlist filenames**: only `[a-z][a-z0-9_-]{0,30}\.agent\.md`. Anything else is skipped with a logged warning.
3. **Frontmatter schema**: parse YAML frontmatter as plain text (no eval), require fields `name` (matches filename), `description` (string, ≤ 500 chars), `target` (string, ≤ 30 chars). Reject and skip any agent missing these or with extra control characters in any string field.
4. **Name normalization**: allowed character set in `name` is `[a-z0-9_-]{1,30}`. Names with anything else are rejected with a logged warning. This means even if `kit_queue_prompt`'s `target_persona` later interpolates the name into a prompt body, no shell-special characters can reach a downstream shell.
5. **`last_seen` update batched**: don't write per-agent on every startup; batch into a single transaction at the end of enumeration.
6. **No execution**: nothing in the agent file is ever executed. We only read frontmatter and the persona body becomes a quoted string in delegation prompts (never interpolated as code).

### Workspace-id convention

Short user-chosen names (`foundry`, `auth-refactor`, `trading-bot`, `pc-store`), registered via:

```
@kit register workspace <path> <id>
```

Stored in `~/.vs-code-personal-os/workspaces.json`:

```json
{
  "version": 1,
  "workspaces": {
    "auth-refactor": {
      "path": "/home/user/work/auth-refactor",
      "foundry_tasks_db": "~/.vs-code-foundry/tasks.db",
      "registered_at": "2026-05-12T13:20:00Z",
      "tags": ["work", "active"]
    }
  }
}
```

## MCP tool surface (v0.1)

Target ≤ 15 tools per AGENTS.md R4. v0.1 ships these 14:

| Tool | Purpose | Read/write |
|---|---|---|
| `kit_health` | pre-flight check (paths, db, foundry detected?, wiki bound?) | R |
| `kit_status` | render current dashboard as markdown (used by chat + morning-brief writer) | R |
| `kit_refresh` | recompute brief, rewrite `morning-brief.md`, return change summary | W |
| `kit_task_create` | add a task | W |
| `kit_task_update` | change status / details / due date | W |
| `kit_task_list` | filtered query (by status / workspace / due) | R |
| `kit_scaffold_project` | generate PROJECT/HANDOVER/tasks .md bundle, write to target dir, open VS Code there | W |
| `kit_queue_prompt` | write a JSON prompt envelope to `outbox/<target-ws>/`; record delegation | W |
| `kit_outbox_show` | enumerate pending outbox prompts across all target workspaces; show full body of one | R |
| `kit_inbox_list` | enumerate pending escalations (across all source workspaces) | R |
| `kit_inbox_resolve` | mark an escalation resolved; write resolution into target workspace's outbox | W |
| `kit_note_preference` | explicit preference capture → wiki write | W |
| `kit_resume` | emit "where you left off" summary from checkpoint + event tail | R |
| `kit_register_workspace` | add a foundry workspace to the registry | W |

That's **14 tools**, one under the R4 cap of 15. `kit_outbox_show` was added during cross-CLI deliberation to make Pillar C self-sufficient without depending on foundry's Phase 3 backport.

Tools available *via foundry-server* (when co-registered):

- `foundry/foundry_codex`, `foundry/foundry_gemini`, `foundry/foundry_claude` — cross-CLI consultancy
- `foundry/foundry_task_*` — RO views of foundry's own task surface
- `foundry/foundry_bob`, `foundry/foundry_forge` — direct invocation of in-window foundry personas (KIT delegates within the personal-os workspace, e.g., "have foundry review this scaffold before I drop it")

That gives ~15-16 foundry tools + 14 KIT tools = ~29-30 total. Under the 128 Copilot cap with comfortable headroom.

## Persona body intent (`agents/kit.agent.md`)

Phase 1 writes the full body. The contract for the body:

- **Frontmatter**
  - `name: kit`
  - `description: ...` (universal-altitude personal command-desk)
  - `model:` — display-name strings per R9 (Opus 4.6 lead; Sonnet/GPT-5 fallbacks)
  - `tools:` — `personal-os/*`, `foundry/*` (when co-registered), file/search/edit base tools
  - `agents:` — `bob`, `forge`, `alf`, `pa` for delegation
  - `handoffs:` — clickable buttons for common cross-window actions
  - `argument-hint: '<query, task, or "today">'`
  - `target: vscode`
  - `user-invocable: true`

- **Body behaviors**
  - On first invocation of a session, emit the morning brief as the opening response (Pillar A + E).
  - When detecting a personalization pattern, surface as "KIT noticed" in the next brief; never silently save (Pillar D).
  - When user says "delegate X to workspace Y": route via `kit_queue_prompt` (Pillar C).
  - When user says "new project for X": route via `kit_scaffold_project` (Pillar B).
  - Stay narrative-light. Brief updates, not commentary.
  - Hard rules (mirror AGENTS.md): never write to foundry state files; never schedule via Task Scheduler; never spawn a background process; never add `Co-Authored-By: Claude` to commits.

- **When to bail to user**
  - Conflicting instructions
  - Stale scheduled item (would have fired hours ago)
  - Cross-workspace dispatch that would interrupt an in-progress foundry agent
  - Personalization observation with confidence below threshold

## Interaction surfaces

KIT has two surfaces by design:

### Surface 1 — `morning-brief.md` (file)

Lives at the personal-os workspace root. Always present (written at MCP `initialize`, refreshed on every KIT tool call). Auto-opens on workspace load via `.vscode/tasks.json` `runOn: folderOpen` task. Fallback: user pins the tab.

Section order:

```markdown
# KIT — morning brief — Mon 2026-05-12 09:14

## Resuming from 2026-05-12 14:32 (12 min ago)     ← only if last_action_at < N hours
You were: <current_focus.summary>
Last action: <last_action> on <target>
Scratchpad: <N> notes — open?  [link to state/scratchpad/<sid>.md]

## Focus today (from your pinned priorities)
- ...

## Today's tasks
- [ ] (workspace) <title>     due <when>
- ...

## Overdue
- [ ] (workspace) <title>     due <when>

## Workspaces in flight
- <id>     last touch <ago>     <agent_in_progress or 'idle'>
- ...

## Needs you (N)
- <source-ws>: <persona> blocked on <summary> (queued <ago>) → focus

## KIT noticed
- <pattern observation>; want me to remember? [y/n]
```

### Surface 2 — `@kit` in Copilot Chat

Inline chat invocation. The persona body's first-response-of-session = morning brief. Subsequent invocations are conversational. Slash-style sub-commands recognized in the persona body:

- `@kit status` — re-emit brief inline
- `@kit refresh` — rewrite brief file, return change summary
- `@kit add task <text>` — `kit_task_create`
- `@kit delegate <workspace> <prompt>` — `kit_queue_prompt`
- `@kit inbox` — `kit_inbox_list`
- `@kit resolve <id> <yes|no|note>` — `kit_inbox_resolve`
- `@kit new project <brief>` — `kit_scaffold_project`
- `@kit remember <preference>` — `kit_note_preference`
- `@kit resume` — `kit_resume`

These are conveniences, not a hard grammar. The persona body interprets natural language as well.

## Failure modes & recovery

| Failure | Effect | Recovery |
|---|---|---|
| Laptop hard crash mid-session | `last-session.json` holds last action; events.jsonl has all writes-through; chat history may be gone | Next workspace open: morning-brief shows "Resuming from" with scratchpad link |
| VS Code closes uncleanly | Same as above | Same as above |
| Wifi drops | Copilot Chat unusable (needs LLM); KIT itself fine | Wait for wifi; KIT state intact |
| `kit.db` corruption (extremely rare in WAL mode) | KIT tools fail | Restore from auto-backup (`kit.db.bak-YYYY-MM-DD`, written on `kit_health`); replay events.jsonl tail |
| `events.jsonl` partial write at crash | Last line may be truncated JSON | Parser tolerates trailing junk; line skipped |
| Outbox prompt written but target workspace never reopened | Prompt sits indefinitely | `expires_after_h` field on the prompt; KIT garbage-collects expired prompts in `kit_refresh` |
| Foundry-side `@pa` not yet updated to read inbox | Prompts in outbox aren't surfaced automatically | User opens the file manually, or KIT (if installed in target workspace) reveals on `@kit show pending` |
| Personalization wiki path missing | Pattern observations log to `kit-observations.md`-temp; first `kit_health` fixes path | Self-healing on next `kit_health` |
| Foundry not installed | KIT shows status of own tasks only; cross-workspace surfaces empty | Standalone mode — declared in `kit_health` output |

## v0.1 scope vs deferred

### Ships in v0.1 (Phase 1)

- All 5 pillars (A, B, C-queue v0.1 + self-surface via `kit_outbox_show`, D-explicit-only, E-resilience)
- 14 MCP tools (the v0.1 contract)
- `morning-brief.md` rendering — file always present + persona-body inline emit on first @kit invocation
- Workspace registry + persona-zoo enumeration (validated + 200ms-capped)
- Personalization wiki integration (write side, explicit-only)
- Foundry-server co-registration when available; standalone mode when not

### Phase 2 — Installer

Hardened cross-platform installer (per AGENTS.md R1 inherited from foundry), Startup-folder shortcut on Windows.

### Phase 3 — Foundry-side R12 backport

Foundry workspaces gain:
- `status/<workspace-id>.json` writes on agent transitions
- `@pa` reads `~/.vs-code-personal-os/outbox/<this-workspace>/` and surfaces queued prompts
- `@pa` writes escalations to `~/.vs-code-personal-os/inbox/<this-workspace>/` when blocked

Tracked under foundry's repo as a cross-repo R12 coordination task.

### Phase 4 — Confluence / Jira sync

External-system task ingestion. Same pattern as foundry's `pa-server` MCP — port the shape.

### Phase 5 — Optional VSIX (auto-inject + status bar + notifications)

The "magic" version of Pillar C: real auto-injection into Copilot Chat via a small extension. Only built if Phases 1-3 prove the value.

### Out of scope forever (or until R11 reconsidered)

- Background daemons / file watchers / task scheduler / cron
- Real-time IPC outside the file-drop protocol
- Cross-CLI meta-router (Claude/Codex/Gemini/Copilot capability registry beyond local persona zoo)
- Email, calendar, Pomodoro, etc.

## Open questions (small, non-blocking for Phase 1)

1. **Workspace location default**: `%USERPROFILE%\personal-os-workspace\` fixed, or user-configurable at install time? — leans configurable; installer should ask.
2. **State dir on Windows**: `~/.vs-code-personal-os/` (matches foundry, cross-platform consistent) vs `%LOCALAPPDATA%\vs-code-personal-os\` (Windows-idiomatic). — defaulting to `~/.vs-code-personal-os/` (which on Windows expands to `%USERPROFILE%\.vs-code-personal-os\`); `PERSONAL_OS_HOME` env var overrides.
3. **Personalization pattern detection threshold**: how many observations before KIT surfaces a suggestion? — Phase 1 hardcodes (3 observations across ≥ 2 sessions); make configurable in Phase 1.5 if it turns out wrong.
4. **Scratchpad lifecycle**: auto-delete after N days, keep forever, or archive to wiki? — Phase 1: keep forever (cheap); add `kit_archive_scratchpad` in Phase 1.5 if it gets noisy.
5. **Event log rotation**: weekly archive into `events.YYYY-WW.jsonl.gz`? — yes, Phase 1.5. v0.1 writes one growing file (acceptable for ≪ 1MB/month).
6. **Foundry-side R12 backport timing**: when do we PR the status-file / inbox-reading changes into foundry? — when Phase 1 is stable and we've used KIT enough to validate the protocol shapes.

None of these block Phase 1.

## Locked decisions (recap)

| # | Decision |
|---|---|
| 1 | Name: **KIT** (replaces `@desk` — not provisional anymore) |
| 2 | Altitude: universal, cross-workspace |
| 3 | Pillar A — Status surface |
| 4 | Pillar B — Project bootstrapper |
| 5 | Pillar C — Cross-window orchestrator: outbox queue (JSON envelopes); self-surface via `kit_outbox_show` + morning brief; foundry-side reveal lands Phase 3; auto-inject = VSIX Phase 5 |
| 6 | Pillar D — Personalization: **explicit-only in v0.1** (`kit_note_preference`); shared user wiki `~/wiki-local/personal/`; pattern detection deferred to Phase 1.5 |
| 7 | Pillar E — Resilience: events.jsonl + last-session.json checkpoint + scratchpad |
| 8 | Interaction trigger: PRIMARY = persona body emits morning brief on first `@kit` of session inline; BEST-EFFORT POLISH = `.vscode/tasks.json` runOn:folderOpen auto-opens `morning-brief.md` (unreliable on hardened Win — don't depend on it) |
| 9 | Coordination protocol: layered 1 + 2 + 3 — tasks.db RO + foundry status files + needs-intervention inbox (JSON envelopes) |
| 10 | Skill/agent awareness: local persona zoo with validation + 200ms time cap (Persona enumeration safety §) |
| 11 | Delegation: foundry-server co-registered; KIT calls foundry tools in-window for own personal-os workspace; uses `kit_queue_prompt` for other workspaces |
| 12 | MCP server name in `.vscode/mcp.json`: `personal-os` |
| 13 | Outbox/inbox file format: **JSON envelope with `body_md` string field** (NOT YAML+markdown — stdlib has no YAML parser, R8) |
| 14 | Single `kit.db` (WAL + busy_timeout=5000 + PRAGMA user_version + threading.Lock around writes) |
| 15 | Tool count: **14** (was 13; `kit_outbox_show` added to make Pillar C self-sufficient) |

## Component contract map

Auto-rendered from `progress/contract-map.yaml` (revision 1, schema 1.0.0, G2-validated, HMAC-signed). Full I/O schemas, success criteria, and test scenarios are in the YAML; this table is the human-readable index.

| Component | Purpose | Owner WP | Flow role |
|---|---|---|---|
| `personal-os-server` | JSON-RPC dispatch + initialize + lifecycle | WP-01 | entry |
| `kit-db` | SQLite WAL store + write-lock | WP-02 | terminal |
| `events-log` | events.jsonl appender | WP-03 | terminal |
| `session-state` | last-session.json atomic write + scratchpad | WP-03 | — |
| `morning-brief` | brief.md renderer (pure) | WP-04 | terminal |
| `tool-tasks` | kit_task_create / _update / _list | WP-05 | — |
| `tool-status` | kit_status / _refresh / _health | WP-06 | — |
| `tool-bootstrap` | kit_scaffold_project | WP-07 | — |
| `tool-outbox` | kit_queue_prompt / _outbox_show | WP-08 | — |
| `tool-inbox` | kit_inbox_list / _resolve | WP-08 | — |
| `tool-prefs` | kit_note_preference (explicit-only) | WP-09 | — |
| `tool-registry` | kit_register_workspace / _resume + persona enum guard | WP-10 | — |
| `workspace-templates` | mcp.json / tasks.json / settings / persona / bundle templates | WP-11 | terminal |
| `installer` | install + verify scripts | WP-12 | entry |
| `smoke-runner` | end-to-end MCP smoke test | WP-13 | entry |

**Declared flows**: FLOW-01 session_start (critical), FLOW-02 task_lifecycle (critical), FLOW-03 delegation_outbox (critical), FLOW-04 escalation_inbox (critical), FLOW-05 scaffold_project (standard), FLOW-06 preference_capture (standard), FLOW-07 crash_recovery (critical).

**New semantic types declared for this project**: none. Most KIT inputs use `kind: opaque` (free-form domain data — markdown bodies, task titles, JSON envelopes, file paths) since the v1 18-type registry is PII/financial/web-focused. Domain timestamps use `iso_8601_datetime`; technical fields (event_id, version) use `semantic_type: technical` with closed-list values.

## Cross-references

- [README.md](../README.md) — user-facing intro
- [HANDOVER.md](../HANDOVER.md) — context entry point for new sessions
- [PROJECT.md](../PROJECT.md) — architecture map (updated alongside this spec)
- [AGENTS.md](../AGENTS.md) — cross-tool dev guidance (R1-R12)
- [tasks.md](../tasks.md) — phased backlog (Phase 1 lines up with this spec)
- [docs/design.md](design.md) — founding discussion + rationale (historical; superseded by this spec for current decisions)
- [docs/conventions.md](conventions.md) — coding conventions deep-dive
- Sibling repo: `/path/to/vs-code-foundry/` (local), `joogy06/vs-code-foundry` (private GitHub)
