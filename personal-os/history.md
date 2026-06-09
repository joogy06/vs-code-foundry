# history.md — vs-code-personal-os

## 2026-05-16 — Project rule promoted to global; wiki binding triaged (deferred)

Lightweight session, no project source changes. Two outputs, both off-repo:

1. **AGENTS.md R6 promoted to global hard-rules checklist.** SessionStart hard-rule scanner flagged 5 directives from this repo as potentially missing from `~/.claude/skills/_meta/hard-rules-checklist.md`. Triage: only **R6 "NO `Co-Authored-By: Claude` (or any AI attribution) in commit messages"** is universal across all projects on this machine and merits global lift. Added as a new bullet under REVIEW / COMPLETION with provenance noting its origin in `vs-code-personal-os` / `vs-code-foundry` AGENTS.md. The other 4 flagged items were correctly left untouched: **R8 STDLIB ONLY** is project-specific (Django/Flask/Node projects would legitimately violate it); the no-push-to-main rule is already harness-enforced via `Bash(git push*)` ask; two flagged lines were doc references the scanner mistook for directives.
2. **Wiki binding triage — deferred.** `.wiki/` exists with stub `WIKI.md`/`index.md` self-describing `role: specific` and auto-consultable, but there's no `.wiki-link` declarative file at the repo root AND no entry in `~/.wiki-registry.yaml`. Effect: agents opening this repo don't auto-consult the wiki. Fix is two small writes — deferred until the wiki gets its first real page (ADR / playbook / note). Tracked under tasks.md § Housekeeping.

**Decisions**:
- Project-local hard rules promote to the global checklist **only** when the rule is universal across all projects (`R6` qualifies; `R8` does not).
- Empty wikis don't need binding declarations — wire the binding when content arrives.

**Off-repo changes** (NOT in this git repo): one bullet added to `~/.claude/skills/_meta/hard-rules-checklist.md`. Project tree was clean on entry and on exit; nothing to push to `origin/main`.

## 2026-05-13 — Cross-machine bridge + foundry-inbound Windows hardening (continuation)

Two short follow-ups to the v0.1 ship:

1. **`remote_claude.md` added** (commit `5c0140e`) — cross-machine handover bridge between `linux-dev04` (dev box) and `windows-laptop` (user's hardened Win 11 Pro target). Append-only log syncing via the git repo; seeded with thread T001 (full handover context for the Windows side: reading order, 5 known cross-platform soft spots, Phase 2 scope, what NOT to touch), T002 (placeholder for the Windows laptop's first-pull baseline). Conventions: ISO 8601 UTC timestamps, machine tags, severity markers (ERROR / ISSUE / UPDATE / QUESTION / ANSWER / DECISION / RESOLVED), `→ machine-tag` routing.
2. **Inbound from vs-code-foundry** (commit `a34b1dd`) — verified foundry's commit `fa816f0` ("Fix Windows installer: cmd parens-in-echo + PS 7.6 Split-Path bug"). Two bugs that surface only on real Windows 11 + PowerShell 7.6.1: (a) unescaped `)` inside `echo` inside `if (...)` block closes the if-block early; (b) `Split-Path -LiteralPath $PSCommandPath -Parent` throws `Parameter set cannot be resolved` on PS 7.6.x. Applied **pre-emptively** to personal-os: `docs/conventions.md` got both rules added (BAD/GOOD examples); `tasks.md` § Phase 2 opens with a "pre-existing landmines" callout; `remote_claude.md` gained thread T003 warning windows-laptop; **`cross-repo-review.md`** created (overdue per AGENTS.md R12 — first cross-pollination event), with the inbound entry status `adopted (pre-emptive)`.

**Decisions**:
- KIT v0.1's pure-Python `install-personal-os.py` is unaffected — both bugs live in the hardened `.cmd`/`.ps1` wrappers that are Phase 2 territory.
- When Phase 2 starts, port from foundry's `main` (post-fix) — NOT any earlier commit.
- Cross-repo coordination from now on goes through `cross-repo-review.md` (mirroring foundry's file shape).

**Next session entry point** (windows-laptop): `git pull` → read `remote_claude.md` head + T001 + T003 → fill in T002 with the Windows baseline → start Phase 2.

## 2026-05-12 — KIT v0.1 shipped

**Context**: Six-hour delivery push. User locked the functional intent through ~10 Q&A turns, then granted "allow all" autonomy with the instruction to "use your judgement after consultations with codex/gemini." Single Claude Code session orchestrated forge → bob with cross-CLI ratification in the design-team phase and a doc sweep at the end.

**Key conversation arc**:

1. **Read HANDOVER + create private GitHub repo** — `joogy06/vs-code-personal-os` pushed, resolving the founding-session "not yet pushed" note.
2. **Functional intent exploration**: user named the master persona **KIT** (replacing `@desk`); we co-defined four then five pillars across ~10 turns:
   - A — Status surface (cross-workspace task / escalation dashboard)
   - B — Project bootstrapper (`kit_scaffold_project` drops a PROJECT/HANDOVER/tasks/AGENTS bundle and opens VS Code)
   - C — Cross-window orchestrator (queue + reveal v0.1; auto-inject = VSIX Phase 5)
   - D — Personalization (passive + confirm initially; revised to **explicit-only** in v0.1 per cross-CLI deliberation)
   - E — Resilience (events.jsonl + last-session.json checkpoint + scratchpad)
3. **Sub-decisions locked**: session-start proactive trigger via `morning-brief.md` auto-write + persona-body inline emit; coordination protocol layered (tasks.db RO + foundry status files + escalation inbox); skill/agent awareness via local persona zoo; MCP server name `personal-os`; tool count target ≤ 15.
4. **Cross-CLI ratification** (Claude challenger + Codex 0.130 + Gemini): three parallel reviews on `docs/kit-functional-spec.md` with 5 ratification questions. APPROVE_WITH_CHANGES verdict (3-of-3 on Q4 personalization → explicit-only; 3-of-3 on Q5 outbox format → JSON envelope; Q1 VSIX skip held against Gemini's push for build-it-now; persona-zoo enumeration flagged as a Claude-only sixth blocker → validation + 200ms cap). Snapshot: `docs/kit-deliberation-2026-05-12.md`.
5. **Contract map** generated, G2-validated, HMAC-signed: `progress/contract-map.yaml` (15 components, 7 flows, revision 1, schema 1.0.0) + `progress/contract-map.yaml.sig`. Session material under `.forge/session-id` + `.forge/session.key` (0600).
6. **Bob direct-execute** (~27 min wall-clock; spawn prompt waived S029 pause cycle): built all 15 components, 14 MCP tools, 42 unit tests, smoke runner, cross-platform Python installer + verifier, workspace templates.
7. **Forge spot-check** (independent re-run): unittest 42/42 PASS, smoke PASS in 0.15s, G1+G2 PASS, mcp.json template R5-compliant (sys.executable placeholder), no `Co-Authored-By: Claude` trailers, no pip deps.
8. **Doc sweep**: PROJECT.md / tasks.md / session_control.md / agents/kit.agent.md / docs/kit-functional-spec.md refreshed for the 13→14 tool count, KIT rename, Phase 1 ✅ status.

**Decisions** (locked recap):

| # | Decision |
|---|---|
| 1 | Name: **KIT** (replaces `@desk`) |
| 2 | Altitude: universal, cross-workspace |
| 3-7 | Pillars A-E as locked above |
| 8 | Interaction trigger: persona-body inline emit on first @kit (PRIMARY); `.vscode/tasks.json` runOn:folderOpen is best-effort polish |
| 9 | Coordination protocol: tasks.db RO + foundry status files + JSON-envelope escalation inbox |
| 10 | Skill/agent awareness: local persona zoo (`~/.vs-code-personal-os/agents/` + `~/.vs-code-foundry/agents/`) with 200ms cap + validation |
| 11 | Delegation: foundry-server co-registered; `kit_queue_prompt` for cross-window |
| 12 | MCP server name in `.vscode/mcp.json`: `personal-os` |
| 13 | Outbox/inbox file format: JSON envelope w/ `body_md` (R8 — stdlib has no YAML parser) |
| 14 | Single `kit.db` (WAL + busy_timeout=5000 + PRAGMA user_version=1 + threading.Lock) |
| 15 | 14 MCP tools (under R4 cap of 15) |

**Deliverables (this session)**:

- `docs/kit-functional-spec.md` — v0.1 authoritative contract
- `docs/kit-deliberation-2026-05-12.md` — cross-CLI ratification record
- `progress/contract-map.yaml` (revision 1, HMAC-signed) + `.forge/session.key` (0600)
- `agents/kit.agent.md` (renamed from `desk.agent.md` via `git mv`)
- `personal-os-server/` — full MCP server (15 components per the contract map)
- `personal-os-server/tests/test_personal_os_server.py` — 42 unit tests passing
- `personal-os-server/smoke_runner.py` — end-to-end smoke (0.15s PASS)
- `installer/install-personal-os.py` + `installer/verify-personal-os-setup.py` (cross-platform Python, stdlib only, idempotent)
- `templates/` — workspace assets (mcp.json with R5-compliant placeholder, tasks.json, settings.json, copilot-instructions.md, kit.agent.md verbatim, project-bundle templates)
- README / PROJECT / tasks / session_control / agents / docs/design `superseded-by` pointer refreshed
- GitHub repo pushed to `joogy06/vs-code-personal-os` (private)

**Next session entry point**: Read `docs/kit-functional-spec.md` (authoritative contract), then `tasks.md` (Phase 2 punch list). Hardened Windows `.cmd`/`.ps1` installer + Startup-folder shortcut is the next phase. Cross-repo R12 backport to foundry (Phase 3) is the dependency that unlocks Pillar C's full reveal mechanism.

## 2026-05-11 — Founding session

**Context**: Spun up during a Claude Code session in the sibling project (vs-code-foundry). The user, an IT developer/manager working on Windows 11 Pro Enterprise Hardened, was exploring how foundry's multi-model orchestration could extend into life management: cross-workspace task tracking, scheduling, day planning, coaching.

**Key conversation arc**:

1. Started from a question about local plugins for cross-model interaction → confirmed foundry already handles that via `foundry_codex` / `foundry_gemini` / `foundry_claude` MCP tools.
2. Explored a static-3-reviewers pattern (Claude + Codex + Gemini always available regardless of lead).
3. Discussed the model-switching documentation; drafted `docs/models.md` in foundry but recognized it needed to be retargeted (not pinned to a specific roster).
4. Bigger question emerged: **master personal-assistant agent aware of all projects**, with cross-workspace dispatch, scheduling, Confluence/Jira bridge, IT-developer/manager workflow support, personal coaching.
5. Realized this is a **separate project**, not a foundry feature. Overlap is real but limited (only with foundry's `@pa`). Resolution: sibling project, different altitude, clean naming.
6. Pivoted away from over-engineering: NO Windows Task Scheduler (locked down in user's enterprise), NO background daemon. Simple flow: Startup-folder `.lnk` shortcut → VS Code launches at login → opens personal-os workspace → `@desk` persona handles scheduling/tracking from inside the live VS Code session.

**Decisions**:
- Sibling repo: `vs-code-personal-os` (separate from `vs-code-foundry`)
- Master persona: `@desk` (provisional name)
- Server topology: independent MCP server; can read foundry state files (read-only)
- Scheduler: NO daemon, NO schtasks; Startup-folder shortcut launches VS Code at login
- Target platform: Windows 11 Pro Enterprise Hardened (primary), Linux/macOS later
- Constraints inherited from foundry: stdlib-only Python, no `Co-Authored-By: Claude`, R1 Windows hardening rules verbatim

**Deliverables (this session)**:
- Repo scaffolding (Phase 0 of [tasks.md](tasks.md))
- Design captured in [docs/design.md](docs/design.md)
- Handover ready for next session ([HANDOVER.md](HANDOVER.md))
- Local git init; initial commit
- NOT yet pushed to GitHub (requires `gh repo create joogy06/vs-code-personal-os --private --source=. --push` — user to confirm)

**Next session entry point**: Read [HANDOVER.md](HANDOVER.md), then [docs/design.md](docs/design.md), then [tasks.md](tasks.md). Confirm 4 open questions with user before starting Phase 1.
