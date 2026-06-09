> **HISTORICAL** — superseded by root [/PROJECT.md](../PROJECT.md) after the 2026-05-18 merge into vs-code-foundry. This file is the v0.1 personal-os architecture record.

# vs-code-personal-os

A personal command-desk agent layer for **VS Code + GitHub Copilot**, sibling to [vs-code-foundry](https://github.com/joogy06/vs-code-foundry). Universal-altitude task tracking, scheduling, day management, coaching for an IT developer/manager workflow.

> **v0.1 — KIT shipped 2026-05-12.** Python stdlib MCP server (14 tools), persona body, templates, cross-platform installer, end-to-end smoke runner. See [docs/kit-functional-spec.md](docs/kit-functional-spec.md) for the locked v0.1 contract and [docs/kit-deliberation-2026-05-12.md](docs/kit-deliberation-2026-05-12.md) for the cross-CLI ratification record.

## Tech Stack

| Layer | Technology |
|---|---|
| Front-end | GitHub Copilot Chat (VS Code 1.107+) |
| Custom agents | `*.agent.md` files at `.github/agents/` (workspace) and `~/.copilot/agents/` (user) |
| MCP server | Python 3.12 stdlib (NO pip deps), JSON-RPC 2.0 over stdio, MCP spec 2025-11-25 |
| Persistent state | SQLite WAL (`~/.vs-code-personal-os/kit.db`) + append-only `events.jsonl` + atomic `state/last-session.json` + per-session scratchpad |
| Cross-window protocol | JSON-envelope outbox/inbox (`~/.vs-code-personal-os/outbox/<ws>/*.json`, `~/.vs-code-personal-os/inbox/<ws>/*.json`) |
| Personalization | User-level shared wiki at `~/wiki-local/personal/`, registered in `~/.wiki-registry.yaml` (explicit-only in v0.1) |
| Optional bridges | Confluence REST API, Jira REST API (Phase 4) |
| Installer | Python 3.10+ cross-platform (`install-personal-os.py`); hardened Windows `.cmd`/`.ps1` deferred to Phase 2 |
| Auto-launch | Startup-folder `.lnk` shortcut (Phase 2 — Windows-only) |
| Tests | Python stdlib `unittest` — 42 tests passing |
| Documentation | Markdown at repo root + `docs/` |

## Components

| Component | Purpose | Status |
|---|---|---|
| `personal-os-server/` | Python MCP server (15 components per the contract map) | ✅ Phase 1 (v0.1) |
| `personal-os-server/personal_os_server.py` | JSON-RPC dispatch core, MCP `initialize`, lifecycle | ✅ v0.1 |
| `personal-os-server/db.py` | `kit.db` schema + PRAGMAs + threading.Lock | ✅ v0.1 |
| `personal-os-server/events.py` | `events.jsonl` append-only writer (closed-set action enum) | ✅ v0.1 |
| `personal-os-server/state.py` | `last-session.json` atomic write + scratchpad | ✅ v0.1 |
| `personal-os-server/brief.py` | Morning-brief renderer (pure) | ✅ v0.1 |
| `personal-os-server/tools/` | 14 MCP tool implementations (tasks / status / bootstrap / outbox / inbox / prefs / registry) | ✅ v0.1 |
| `personal-os-server/smoke_runner.py` | End-to-end smoke runner (spawns server, exercises every tool) | ✅ v0.1 |
| `personal-os-server/tests/` | stdlib `unittest` suite, 42 tests | ✅ v0.1 |
| `agents/kit.agent.md` | `@kit` master persona body | ✅ v0.1 |
| `installer/install-personal-os.py` | Cross-platform Python installer (idempotent) | ✅ v0.1 |
| `installer/verify-personal-os-setup.py` | Post-install verifier (R5 absolute-path check, schema check, persona presence) | ✅ v0.1 |
| `templates/` | Workspace assets (`.vscode/mcp.json`, `.vscode/tasks.json`, `.vscode/settings.json`, `.github/copilot-instructions.md`, `.github/agents/kit.agent.md`, project-bundle templates) | ✅ v0.1 |
| `installer/install-personal-os.{cmd,ps1}` | Hardened Windows wrappers | ⏳ Phase 2 |
| `Startup-folder shortcut creator` | Windows `.lnk` at login | ⏳ Phase 2 |
| `bridges/confluence/` | Confluence REST sync | ⏳ Phase 4 |
| `bridges/jira/` | Jira REST sync | ⏳ Phase 4 |
| `plugin/` | Optional VSIX (auto-inject + status bar + notifications) | ⏳ Phase 5 (optional) |
| `docs/` | Spec, deliberation record, conventions, design history, contributing | ✅ v0.1 |

## Integration Map (v0.1)

```
User logs in to Windows (Phase 2)
  │
  ▼
Startup-folder shortcut launches VS Code → personal-os workspace
  │  .vscode/mcp.json registers:
  │    - personal-os-server  (stdio, Python; sys.executable absolute path)
  │    - foundry-server      (stdio, Python — optional)
  ▼
personal-os-server `initialize`:
  - open kit.db (WAL, busy_timeout, user_version)
  - open events.jsonl for append
  - read state/last-session.json (Resuming-from logic)
  - persona-zoo enum: ~/.vs-code-personal-os/agents/ + ~/.vs-code-foundry/agents/
    (200ms cap, filename allowlist, frontmatter validation)
  - poll foundry status files + inbox
  - render & write workspace_root/morning-brief.md
  - start new session (fresh last-session.json)
  ▼
User invokes @kit in Copilot Chat (or opens morning-brief.md from explorer)
  │
  ├─▶ kit_health        → pre-flight (foundry present? wiki bound? db ok?)
  ├─▶ kit_status        → render dashboard markdown
  ├─▶ kit_refresh       → rewrite morning-brief.md
  ├─▶ kit_task_{create,update,list} → local task CRUD
  ├─▶ kit_scaffold_project → drop a new project bundle + launch VS Code
  ├─▶ kit_queue_prompt  → write JSON envelope to outbox/<target-ws>/
  ├─▶ kit_outbox_show   → list pending queued prompts (self-surface)
  ├─▶ kit_inbox_{list,resolve} → read escalations, write replies
  ├─▶ kit_note_preference → wiki write (explicit-only)
  ├─▶ kit_resume        → "where you left off" summary
  ├─▶ kit_register_workspace → add a foundry workspace to the registry
  ├─▶ foundry/foundry_codex/... → (delegate coding work to foundry's in-window cascade)
  │
  ▼
Every action: append events.jsonl + atomically rewrite state/last-session.json
              (+ when scratchpad-worthy, append state/scratchpad/<sid>.md)
```

## External Dependencies

| Service | Purpose | Failure Impact |
|---|---|---|
| GitHub Copilot subscription | Front-end LLM for `@kit` | Cannot use personal-os — `@kit` won't load |
| Anthropic API via Copilot or BYOK | Claude model access (Opus 4.x / Sonnet 4.6) | Falls back through persona `model:` chain |
| Python 3.10+ runtime | personal-os-server | Server cannot start; installer refuses |
| (Optional) vs-code-foundry installed | Coding consultancy delegation; cross-workspace task surfacing | Without it, KIT can't hand off to `@bob` and cross-workspace surfaces empty; standalone mode is fully functional |
| (Optional) Confluence Cloud / DC | Wiki sync (Phase 4) | Without it, only local markdown wiki works |
| (Optional) Jira Cloud / DC | Issue sync (Phase 4) | Without it, manual task entry only |

## Entry Points

| Entry Point | What Happens |
|---|---|
| `python3 installer/install-personal-os.py [--prefix ...] [--workspace-dir ...] [--yes]` | Idempotent cross-platform installer |
| `python3 installer/verify-personal-os-setup.py [--prefix ...] [--workspace-dir ...]` | Post-install verifier (R5 + schema + persona) |
| `python3 personal-os-server/smoke_runner.py` | End-to-end MCP smoke test (< 60s, exercises all 14 tools) |
| `python3 -m unittest -v` (in `personal-os-server/`) | Run the stdlib unittest suite |
| `@kit <task or query>` in Copilot Chat | Primary user entry point |
| `installer/install-personal-os.cmd` (Windows) | Phase 2 — hardened cmd → ps1 → py wrapper |
| Startup-folder shortcut | Phase 2 — auto-launches VS Code with personal-os workspace at login |

## Configuration

| File / Variable | Purpose | Required |
|---|---|---|
| `~/.vs-code-personal-os/config.json` | Runtime config (bridge toggles, paths, defaults) | Auto-created |
| `~/.vs-code-personal-os/kit.db` | SQLite WAL store (tasks, sessions, delegations, personas) | Auto-created |
| `~/.vs-code-personal-os/events.jsonl` | Append-only action log | Auto-created |
| `~/.vs-code-personal-os/state/last-session.json` | Atomic checkpoint | Auto-created |
| `~/.vs-code-personal-os/state/scratchpad/<sid>.md` | Per-session work notes | Auto-created on demand |
| `~/.vs-code-personal-os/outbox/<target-ws>/*.json` | Queued cross-workspace prompts (JSON envelopes) | Auto-created |
| `~/.vs-code-personal-os/inbox/<source-ws>/*.json` | Escalations from foundry workspaces (JSON envelopes) | Auto-created |
| `~/.vs-code-personal-os/personas-registry.json` | Cached, validated persona inventory | Auto-created on `initialize` |
| `~/.vs-code-personal-os/workspaces.json` | User-registered foundry workspaces | Auto-created |
| `~/.vs-code-personal-os/secrets.json` (chmod 600) | API tokens for Confluence/Jira (Phase 4) | Auto-created on Phase 4 install |
| `~/wiki-local/personal/` | Personalization wiki (explicit-only in v0.1) | Created on first `kit_note_preference` |
| `~/.wiki-registry.yaml` | Wiki registry (KIT registers `personal` with `role: shared`) | Auto-updated on first preference |
| `~/personal-os-workspace/.vscode/mcp.json` | Wires `personal-os-server` (absolute Python path per R5) | Created by installer |
| `~/personal-os-workspace/.github/agents/kit.agent.md` | The `@kit` persona | Created by installer |
| `~/personal-os-workspace/morning-brief.md` | Always-fresh daily brief | Written by server `initialize` + every tool call |
| `PERSONAL_OS_HOME` env var | Override default `~/.vs-code-personal-os/` | Optional |
| `PERSONAL_OS_WORKSPACE_ROOT` env var | Set by installer; tells server where to write morning-brief.md | Set by installer |

## Relationship to vs-code-foundry

| Concern | Foundry | Personal-os (KIT) |
|---|---|---|
| Altitude | Workspace (coding) | Universal (cross-workspace) |
| Owns | `~/.vs-code-foundry/` | `~/.vs-code-personal-os/` |
| Reads sibling's state? | No | Yes (read-only, `mode=ro` URI for `tasks.db`; `status/<id>.json` files) |
| Writes to sibling's state? | No | No (never) |
| Can call sibling's tools? | No | Yes (via MCP — `foundry/foundry_codex` etc.) when foundry-server is co-registered |
| Required dependency? | No | No — KIT runs standalone in foundry's absence |

Cross-repo coordination (R12) tracked in [tasks.md](tasks.md) Phase 3 — foundry-side `@pa` gains inbox-reading + status-file emission. Until that lands, KIT self-surfaces queued prompts via `kit_outbox_show`.

## See Also

- [README.md](README.md) — user-facing intro + v0.1 quickstart
- [HANDOVER.md](HANDOVER.md) — context entry point for new sessions
- [AGENTS.md](AGENTS.md) — cross-tool dev guidance (R1-R12)
- [docs/kit-functional-spec.md](docs/kit-functional-spec.md) — **authoritative v0.1 contract**
- [docs/kit-deliberation-2026-05-12.md](docs/kit-deliberation-2026-05-12.md) — cross-CLI ratification record
- [docs/design.md](docs/design.md) — founding-discussion history (superseded as decision record)
- [docs/conventions.md](docs/conventions.md) — coding conventions, Windows hardening
- [progress/contract-map.yaml](progress/contract-map.yaml) — frozen signed component contract map (revision 1)
- [tasks.md](tasks.md) — phased backlog (Phase 1 ✅, Phase 2 next)
- [remote_claude.md](remote_claude.md) — cross-machine handover bridge (linux-dev04 ⇄ windows-laptop)
- [cross-repo-review.md](cross-repo-review.md) — cross-repo pollination queue with vs-code-foundry (AGENTS.md R12)
- [vs-code-foundry](https://github.com/joogy06/vs-code-foundry) — sibling project (private)
