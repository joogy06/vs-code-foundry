# vs-code-personal-os

A personal **command desk** agent layer for VS Code + GitHub Copilot. Sibling to [vs-code-foundry](https://github.com/joogy06/vs-code-foundry) — whereas foundry handles **coding work in a single workspace**, personal-os is the **universal layer above**: task tracking across all your projects, day planning, scheduling, IT-developer/manager workflow, personal coaching.

> **Status**: v0.1 — KIT persona + personal-os-server MCP layer ship. The
> sibling cross-workspace orchestration story still depends on a Phase 3
> R12 backport in foundry; KIT v0.1 is feature-complete in self-surface
> mode (morning brief + `kit_outbox_show`). See [docs/kit-functional-spec.md](docs/kit-functional-spec.md)
> for the locked v0.1 contract and [HANDOVER.md](HANDOVER.md) for full session context.

## What it is

vs-code-personal-os is a **separate, optional project** that sits **above** vs-code-foundry. You can use foundry without personal-os. Personal-os can also run standalone (without foundry), though it can *tap into* foundry as a consultancy layer when a life-management task involves coding.

```
ALTITUDE            │ Project                │ Agents
────────────────────┼────────────────────────┼─────────────────────────
universal           │ vs-code-personal-os    │ @kit  (life management,
(this project)      │                        │         scheduling, coach)
────────────────────┼────────────────────────┼─────────────────────────
workspace coding    │ vs-code-foundry        │ @foundry → @forge →
                    │                        │ @bob → @alf, plus @pa
────────────────────┼────────────────────────┼─────────────────────────
shared infra        │ (each project owns its state, but they CAN read
                    │  each other's files — never the source of truth)
```

## The simple flow

1. User logs in to Windows.
2. **Startup-folder shortcut** launches VS Code, opening the dedicated personal-os workspace.
3. User opens Copilot Chat → `@kit` — sees today's tasks, schedule, alerts.
4. If a task involves coding, `@kit` hands off (or the user manually opens) the relevant project workspace where foundry's `@foundry` cascade takes over.
5. If a workspace's `@pa` flags "needs user input," `@kit` surfaces it via inbox files; user clicks → focuses to that workspace.

**No background daemon.** No Windows Task Scheduler. No admin elevation. Everything runs in VS Code's process when VS Code is open — and VS Code auto-opens at login via a user-profile shortcut.

## Target platform

**Windows 11 Pro — enterprise-hardened** is the primary target:

- No admin / no GPO modifications
- No PowerShell ExecutionPolicy bypass (uses `-NoProfile -NonInteractive -File` per foundry's R1)
- No dot-sourcing, no `-Command` flag
- No Windows Task Scheduler (often locked down)
- No services / no daemons
- Everything in `%USERPROFILE%` — user-owned, AppLocker-friendly

Linux / macOS support is secondary (will follow once Windows shape is solid).

## Constraints

- **Python stdlib only** (no pip deps, matching foundry R8)
- **VS Code 1.107+** with GitHub Copilot Chat as the front-end
- **GitHub Copilot subscription** for the model picker (Opus 4.x, GPT-5.x, Gemini)
- Optional but recommended: foundry installed alongside (for `@foundry` consultancy delegation)

## What's planned

See [tasks.md](tasks.md) for the phased backlog. High-level:

- **Phase 0** ✅ — Scaffolding, design docs, handover (2026-05-11)
- **Phase 1** ✅ — KIT v0.1: persona + MCP server + 14 tools + tests + smoke + installer (2026-05-12)
- **Phase 2** *(next)* — Hardened Windows installer (`.cmd`/`.ps1`) + Startup-folder `.lnk`
- **Phase 3** — Cross-workspace task tracking (R12 backport to foundry: `@pa` reads outbox + writes inbox)
- **Phase 4** — Confluence / Jira sync (port from Claude `pa-server`)
- **Phase 5** — Optional VSIX plugin (auto-inject queued prompts + status bar + notifications)

## v0.1 install + invoke quickstart

```bash
# 1. Clone the repo (anywhere — the installer points at it via absolute paths)
git clone https://github.com/joogy06/vs-code-personal-os.git
cd vs-code-personal-os

# 2. Run the cross-platform Python installer. It creates
#       ~/.vs-code-personal-os/         (state — kit.db, events.jsonl, outbox, inbox)
#       ~/personal-os-workspace/        (the VS Code workspace KIT lives in)
#    and wires .vscode/mcp.json with an absolute Python path (R5).
python3 installer/install-personal-os.py --yes

# 3. Verify the install
python3 installer/verify-personal-os-setup.py
#   verify: PASS

# 4. (Optional) re-run the end-to-end smoke against the live state dir
python3 personal-os-server/smoke_runner.py
#   status: PASS

# 5. Open the workspace and chat
code ~/personal-os-workspace
#   In Copilot Chat: @kit status
```

The installer is idempotent — re-running with the same flags is a no-op.
The smoke runner sandboxes itself in a tempdir so it never touches your
real state.

### Run the unit tests

```bash
cd personal-os-server && python3 -m unittest tests.test_personal_os_server -v
# 42 tests, ~0.5s
```

### Custom install locations

```bash
python3 installer/install-personal-os.py \
    --yes \
    --prefix       /opt/kit/state \
    --workspace-dir /opt/kit/workspace
```

`PERSONAL_OS_HOME` and `PERSONAL_OS_WORKSPACE_ROOT` env vars override at
runtime if you need to relocate later.

## See also

- [docs/kit-functional-spec.md](docs/kit-functional-spec.md) — **the authoritative v0.1 contract**
- [HANDOVER.md](HANDOVER.md) — **read this first** if you're a new Claude / Copilot / Codex session picking up this project
- [PROJECT.md](PROJECT.md) — architecture map
- [AGENTS.md](AGENTS.md) — cross-tool developer guidance
- [agents/kit.agent.md](agents/kit.agent.md) — the KIT persona body
- [docs/design.md](docs/design.md) — full design discussion (decisions + rationale; superseded by the spec)
- [tasks.md](tasks.md) — phased backlog
- [vs-code-foundry](https://github.com/joogy06/vs-code-foundry) — the sibling project
