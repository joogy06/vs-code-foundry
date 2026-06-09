# tasks.md — vs-code-personal-os backlog

Phased plan. **Do NOT skip phases.** Each phase delivers something usable end-to-end before the next begins.

## Phase 0 — Scaffolding ✅

- [x] Create repo skeleton (folders, README, PROJECT, AGENTS, HANDOVER)
- [x] Design doc (`docs/design.md`)
- [x] Coding conventions doc (`docs/conventions.md`)
- [x] Contributing doc (`docs/CONTRIBUTING.md`)
- [x] Wiki starter (`.wiki/WIKI.md`)
- [x] `.gitattributes`, `.gitignore`, `LICENSE`
- [x] `CLAUDE.md → AGENTS.md` symlink
- [x] Local git init + initial commit
- [x] Push to private GitHub: `gh repo create joogy06/vs-code-personal-os --private --source=. --push` (done 2026-05-11)

## Phase 1 — KIT v0.1: MCP server + persona + installer + tests ✅

**Shipped 2026-05-12.** Locked spec in [docs/kit-functional-spec.md](docs/kit-functional-spec.md). Cross-CLI ratification (Claude + Codex + Gemini) in [docs/kit-deliberation-2026-05-12.md](docs/kit-deliberation-2026-05-12.md). Frozen contract map at [progress/contract-map.yaml](progress/contract-map.yaml) (revision 1, signed).

- [x] `personal-os-server/personal_os_server.py` — Python stdlib MCP server, JSON-RPC 2.0 over stdio, protocolVersion 2025-11-25
- [x] `personal-os-server/db.py` — kit.db schema (4 tables + 3 indexes), WAL + busy_timeout=5000 + PRAGMA user_version=1, threading.Lock-protected writes
- [x] `personal-os-server/events.py` — events.jsonl append-only writer with 17-action closed enum
- [x] `personal-os-server/state.py` — last-session.json atomic write (tempfile + os.replace) + scratchpad helpers
- [x] `personal-os-server/brief.py` — pure morning-brief renderer (Resuming-from + 6 sections)
- [x] `personal-os-server/tools/` — 14 MCP tool implementations:
  - [x] `kit_health` — pre-flight (foundry detected? wiki bound? db ok? paths?)
  - [x] `kit_status` — render current dashboard markdown
  - [x] `kit_refresh` — rewrite morning-brief.md, return change summary
  - [x] `kit_task_create` / `kit_task_update` / `kit_task_list` — local SQLite task CRUD with status enum enforcement
  - [x] `kit_scaffold_project` — generate PROJECT/HANDOVER/tasks/AGENTS/README .md bundle, drop in target dir, launch VS Code
  - [x] `kit_queue_prompt` — write JSON envelope to outbox/<target-ws>/
  - [x] `kit_outbox_show` — list pending queued prompts (self-surface)
  - [x] `kit_inbox_list` / `kit_inbox_resolve` — read escalations, write replies via outbox
  - [x] `kit_note_preference` — explicit-only personalization to ~/wiki-local/personal/
  - [x] `kit_resume` — emit "where you left off" summary from checkpoint
  - [x] `kit_register_workspace` — add a foundry workspace to the registry
- [x] `agents/kit.agent.md` — full `@kit` persona body
- [x] `templates/` — workspace assets (mcp.json with sys.executable placeholder per R5, tasks.json, settings.json, copilot-instructions.md, kit.agent.md verbatim copy, project-bundle templates)
- [x] `installer/install-personal-os.py` — cross-platform Python installer (idempotent, stdlib only)
- [x] `installer/verify-personal-os-setup.py` — post-install verifier
- [x] `personal-os-server/tests/test_personal_os_server.py` — 42 stdlib unittest cases (all PASS)
- [x] `personal-os-server/smoke_runner.py` — end-to-end smoke runner (server subprocess + all 14 tools + clean shutdown; PASS in 0.15s)
- [x] G2 contract-map schema validation: PASS
- [x] G1 HMAC signature verification: PASS (binding=True)
- [x] Persona enumeration safety: 200ms wall-clock cap + filename allowlist + frontmatter schema validation + name-stem check + control-character rejection

**Verification** (re-runnable):
```bash
cd personal-os-server && python3 -m unittest tests.test_personal_os_server
python3 personal-os-server/smoke_runner.py
SANDBOX=/tmp/kit-test-$$ && python3 installer/install-personal-os.py --yes --prefix "$SANDBOX/state" --workspace-dir "$SANDBOX/ws"
python3 installer/verify-personal-os-setup.py --prefix "$SANDBOX/state" --workspace-dir "$SANDBOX/ws"
python3 ~/.claude/skills/_meta/gates.py G1 .
python3 ~/.claude/skills/_meta/gates.py G2 progress/contract-map.yaml --project-root .
```

## Phase 2 — Windows hardened installer + Startup-folder shortcut (target: 3-5 days)

> **Pre-existing landmines from `vs-code-foundry` 2026-05-13 — DO NOT reintroduce when porting**:
>
> 1. **cmd parens-in-echo bug** — an unescaped `)` inside an `echo` inside an `if (...)` block closes the if-block early (`or was unexpected at this time`). Escape `(` and `)` as `^(` and `^)` in every such echo. See `docs/conventions.md` § `.cmd wrapper rules`.
> 2. **PowerShell 7.6.x `Split-Path` regression** — `Split-Path -LiteralPath $PSCommandPath -Parent` throws `Parameter set cannot be resolved` on PS 7.6.x (`-LiteralPath` + `-Parent` collide). Use the `$PSScriptRoot` auto-variable directly — no cmdlet call needed. See `docs/conventions.md` § `.ps1 body rules`.
>
> Both bugs surfaced ONLY on a real Windows 11 + PowerShell 7.6.1 machine. Neither could be caught from a Linux box. Cross-repo R12 reference: `cross-repo-review.md` § Inbound. When porting foundry's `install-foundry.cmd` / `.ps1` as the v0.2 starting point, take the **post-fix** versions (foundry commit `fa816f0` or later, currently on `main`).

- [ ] `installer/install-personal-os.cmd` — Windows hardened cmd wrapper (no `-ExecutionPolicy Bypass`, no dot-source, no `-Command`) — per AGENTS.md R1. **Escape `^(` / `^)` in every echo inside an `if` block.**
- [ ] `installer/install-personal-os.ps1` — hardened PS1 entry (`-NoProfile -NonInteractive -File`; PowerShell 7 preferred, 5.1 fallback). **Use `$PSScriptRoot`, never `Split-Path -LiteralPath ... -Parent`.**
- [ ] Startup-folder shortcut creator (PowerShell COM `WScript.Shell.CreateShortcut`):
  - Path: `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\personal-os.lnk`
  - Target: `code.exe`
  - Arguments: `"%USERPROFILE%\personal-os-workspace"`
- [ ] Optional Start Menu Programs shortcut (`Programs\KIT.lnk`) for manual launch
- [ ] `installer/verify-personal-os-setup.{sh,cmd,ps1}` — wrappers around the existing Python verifier
- [ ] Zone-Identifier ADS detection + 3-option remediation on first run
- [ ] Cross-platform Python detection (`python`, `python3`, `py` in order)
- [ ] Smoke test on a clean Win 11 Pro VM (or container)

**Exit criteria**: Fresh install on Windows → Startup shortcut created → next login auto-launches VS Code → `@kit` works.

## Phase 3 — Foundry-side R12 backport: cross-workspace surface (target: 1 week)

Cross-repo coordination with `vs-code-foundry`. Without this, KIT's outbox writes are inert in foundry workspaces (the user must run `kit_outbox_show` from personal-os to see queued prompts).

- [ ] Foundry-side: each foundry workspace writes `~/.vs-code-foundry/status/<workspace-id>.json` on agent transitions (50 LOC)
- [ ] Foundry-side: `@pa` gains a `pa_inbox_list` tool reading `~/.vs-code-personal-os/outbox/<this-workspace>/*.json` (JSON envelope parser)
- [ ] Foundry-side: `@pa` surfaces queued KIT prompts as the first chat response on workspace open
- [ ] Foundry-side: `@pa` writes escalations to `~/.vs-code-personal-os/inbox/<this-workspace>/*.json` (JSON envelope) when blocked on user input
- [ ] KIT-side: handle resolved prompts moved to `outbox/<ws>/consumed/`
- [ ] PR or proposal in `vs-code-foundry` for the schema + tool additions
- [ ] Sample end-to-end: KIT `kit_queue_prompt` → user opens target workspace → `@pa` reveals → user acts → `@pa` writes resolution → KIT `kit_inbox_resolve` sees the close

**Exit criteria**: User opens VS Code → `@kit` reports `pc-store-site: bob waiting on design decision (queued 2d ago) → focus`; user clicks, target workspace opens, `@pa` re-emits the queued prompt.

## Phase 4 — Confluence / Jira bridge (target: 1-2 weeks)

- [ ] `bridges/confluence/client.py` — minimal REST client (stdlib `urllib` + `json`), API tokens from `~/.vs-code-personal-os/secrets.json` (chmod 600)
- [ ] `bridges/confluence/sync.py` — bidirectional: ingest Confluence pages as task context; write status reports back
- [ ] `bridges/jira/client.py` — minimal REST client
- [ ] `bridges/jira/sync.py` — pull assigned issues into `kit.db`; push status updates on transition
- [ ] `kit_confluence_*` and `kit_jira_*` MCP tools (or fold into the existing 14 — re-evaluate tool budget under R4)
- [ ] Reference: port from Claude `pa-server` (`pa_sync_confluence`, `pa_sync_jira`) — same shape, different namespace
- [ ] Configurable sync interval (polled on `@kit` invocation, not background)
- [ ] Conflict resolution: prefer remote on conflict, log to `events.jsonl` (port `pa_resolve_conflict` pattern)

**Exit criteria**: User adds Confluence + Jira credentials → `@kit` shows their assigned Jira issues + recent Confluence pages alongside local tasks.

## Phase 5 — Optional VSIX plugin (target: 1-2 weeks, ONLY IF needed)

> **Trigger**: only build this if Phases 1-4 prove the value and the user reports "KIT is invisible" — the queue+self-surface mechanism is too passive. Cross-CLI deliberation 2026-05-12 chose to skip VSIX for v0.1; revisit only with evidence.

- [ ] TypeScript VSIX project (`plugin/`)
- [ ] Status bar item: "KIT: 3 tasks due, 1 escalation"
- [ ] **Auto-inject** queued prompts into Copilot Chat on workspace open (the magic version of Pillar C)
- [ ] Notification on "needs user input" inbox items
- [ ] Command palette entries:
  - `KIT: Focus to workspace with pending input` → `code --reuse-window <path>`
  - `KIT: Open personal-os workspace`
- [ ] Settings UI: bridge credentials, sync intervals, persona model overrides
- [ ] Settings UI integrates with `~/.vs-code-personal-os/config.json` as the source of truth
- [ ] Package + sideload: `vsce package` → `code --install-extension personal-os-0.x.y.vsix`

**Exit criteria**: Plugin installed → status bar updates without opening chat → notifications surface cross-workspace alerts.

## Phase 6+ — Coach layer, automations, etc.

- [ ] Pillar D Phase-1.5 expansion: passive pattern detection over `events.jsonl` tool-arg histograms (NOT chat content); threshold ≥ 3 observations across ≥ 2 sessions; surface as "KIT noticed" with confirm-before-save
- [ ] Pattern detection: "you've deferred this task 3 days in a row — talk to me about why"
- [ ] Weekly review prompts (Friday afternoon: "what shipped this week?")
- [ ] Calendar integration (Outlook / Google)
- [ ] Email triage helpers
- [ ] Pomodoro / focus-time tracking
- [ ] AI-summarized standup notes from `events.jsonl`
- [ ] Event log rotation: weekly archive into `events.YYYY-WW.jsonl.gz`

## Housekeeping (deferred, low priority)

- [ ] **Wire wiki binding when `.wiki/` gets its first real page** — currently `.wiki/WIKI.md` is a stub that self-describes `role: specific` + auto-consultable, but no `.wiki-link` exists at the repo root and the registry doesn't list this wiki. Two-file fix: create `.wiki-link` (`embedded: .wiki, role: specific, auto_consult: true, auto_filing: false`) and add a `~/.wiki-registry.yaml` entry mirroring the `process-assistant-ai` shape with `path: /path/to/vs-code-personal-os/.wiki`. Trigger to act: first ADR / playbook / note lands in `.wiki/`. (Triaged 2026-05-16; deferred per session_control.md.)

## Open questions

| Question | Status |
|---|---|
| ~~State dir: `~/.vs-code-personal-os/` vs `%LOCALAPPDATA%\vs-code-personal-os\`?~~ | **Locked**: `~/.vs-code-personal-os/`; `PERSONAL_OS_HOME` env var overrides |
| ~~Master persona name: `@desk` final, or something else?~~ | **Locked**: `@kit` |
| ~~MCP server name in `.vscode/mcp.json`: `personal-os` vs `desk`?~~ | **Locked**: `personal-os` |
| Workspace location: `%USERPROFILE%\personal-os-workspace\` standard, or configurable? | **Locked**: configurable via installer `--workspace-dir`; defaults to `~/personal-os-workspace/` |
| Confluence vs local-markdown-wiki primary in Phase 4? | Defer to Phase 4 design |

## Spec / contract changes

Any change to the locked v0.1 contract in `docs/kit-functional-spec.md` requires:
1. A revision bump on `progress/contract-map.yaml` (currently revision 1)
2. Re-signing per AGENTS.md / forge §8a.2
3. Re-running G1 + G2 gates
4. A new line in [docs/kit-deliberation-YYYY-MM-DD.md](docs/) if cross-CLI deliberation was used
