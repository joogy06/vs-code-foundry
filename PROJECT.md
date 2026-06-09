# vs-code-foundry

A standalone agentic workflow for **VS Code + GitHub Copilot** that delivers a `design → build → review` cascade equivalent to the Claude Code forge → bob → alf → pa pattern, using only Copilot's native customization stack (custom agents, agent skills, MCP) plus two focused Python MCP servers.

> **This is a deliberate fork.** It is NOT coupled to Claude Code. It can be used by users who have only VS Code + Copilot (no `claude` CLI installed). The optional Claude bridge is off by default.

> **v0.3.0 (2026-05-18)** — vs-code-personal-os was merged in as the `personal-os/` subtree. KIT (`@kit` universal-altitude persona) now ships alongside the forge/bob/alf/pa cascade. Two MCP servers co-register: `foundry-server` (16 visible tools / 17 distinct schemas incl. the hidden Claude bridge, as of v0.4.0+) and `personal-os-server` (14 tools). See [`personal-os/PROJECT.md`](personal-os/PROJECT.md) for the subsystem deep dive.

## Tech Stack

| Layer | Technology |
|---|---|
| Front-end | GitHub Copilot Chat (VS Code 1.107+) + Copilot CLI 1.0.44+ |
| Custom agents | `*.agent.md` files at `.github/agents/` (workspace) and `~/.copilot/agents/` (user) |
| Skills | `agentskills.io` spec — `SKILL.md` files (Microsoft-standardized as of 2026-05-13) |
| Orchestration server | Python 3.10+ stdlib (NO pip deps), JSON-RPC 2.0 over stdio, MCP spec 2025-11-25 with Tasks primitive |
| Cross-model delegation | subprocess to Codex CLI 0.118+ (GPT-5.4 / 5.5), Gemini CLI 0.36+ (Gemini 3.1 Pro), optional Claude CLI 2.1.x+ |
| Storage | SQLite (task store) + JSONL (action log) under `~/.vs-code-foundry/` |
| Installer | Python 3.10+ (`install-foundry.py`) with platform wrappers (`.sh`, `.cmd` → `.ps1`) |
| Tests | Python stdlib `unittest` |
| Documentation | Markdown at repo root + `docs/` |

## Components

| Component | Purpose | Docs |
|---|---|---|
| `foundry-server/` | Python MCP server (MCP 2025-11-25, 16 surfaced tools as of v0.4.0 incl. `foundry_capabilities` [read-only capability hint]; 17 schemas with the hidden Claude bridge; Tasks primitive, sampling, resources). First-start daemon-thread scan writes the capabilities manifest when missing. | [docs/architecture.md](docs/architecture.md) |
| `foundry-server/foundry_env.py` | Shared stdlib capability scanner (v0.4.0): bounded `probe_binary()` (2s/binary), `probe_all()`, `compute_tier()`, `build_manifest()` (schema v1), atomic `write_manifest_atomic()` + corrupt-quarantine `read_manifest()`. Imported by both the server and the installer so there is one manifest schema. | [skills/vs-code-copilot-foundry/references/capability-tiers.md](skills/vs-code-copilot-foundry/references/capability-tiers.md) |
| `foundry-server/refresh_capabilities.py` | Standalone manual capability refresh (v0.4.0): re-probe → atomic rewrite → print old→new tier delta. Deployed beside the server file; the explicit user-/persona-driven refresh affordance. | [skills/vs-code-copilot-foundry/references/capability-tiers.md](skills/vs-code-copilot-foundry/references/capability-tiers.md) |
| `foundry-server/roster.py` | Stdlib model roster + perspective-plan resolver (v0.5.0): `DEFAULT_ROSTER` (baked safe default), `read_roster()` (deep-merges a `config.json` `model_roster` block; corrupt-safe; R14 secret-strip; never raises), `resolve_perspectives()` (complexity → `(stance, model, angle, independent)` tuples, vendor-expansion, deterministic truncation, lead-self `independent:false`, tier-qualified diversity). Imported by the server (`foundry_capabilities`' `perspective_policy` sibling key) and the installer (deployed beside the server). | [docs/plans/2026-06-08-dynamic-perspective-dispatch-design.md](docs/plans/2026-06-08-dynamic-perspective-dispatch-design.md) |
| `personal-os/personal-os-server/` | Python MCP server for the KIT universal-altitude persona; 14 MCP tools (tasks / status / bootstrap / outbox / inbox / prefs / registry); ships alongside foundry-server as of v0.3.0 | [personal-os/docs/kit-functional-spec.md](personal-os/docs/kit-functional-spec.md) |
| `agents/` | 10 custom Copilot persona files as of v0.5.0 — 6 coordinators (`foundry`, `forge`, `bob`, `alf`, `pa`, `kit`) + 4 Tier-0 stance workers (`challenger`, `analyst`, `proposer`, `steelman`; `user-invocable: false`, subagent-only, **model-agnostic with cross-vendor fallback arrays**). Full bodies, not thin wrappers. As of v0.5.1 each carries a `FOUNDRY_SENTINEL` HTML comment after the frontmatter close (the managed-file marker the installer's hash-verified dedup requires). `kit` hoisted from `personal-os/agents/` at v0.3.0; `challenger`/`analyst` added v0.4.0; `proposer`/`steelman` added v0.5.0 for the `(stance × model × angle)` dynamic dispatch fan-out. | [docs/architecture.md](docs/architecture.md) §personas |
| `skills/vs-code-copilot-foundry/` | Parent skill family (`SKILL.md` + 8 references) deployed to `~/.copilot/skills/` at install time (v0.2.0+ — MS Agent Skills standardized global path; was `~/.vs-code-foundry/skills/` in v0.1.x) | [skills/vs-code-copilot-foundry/SKILL.md](skills/vs-code-copilot-foundry/SKILL.md) |
| `installer/` | Cross-platform installer: `install-foundry.py` (impl, installs BOTH servers as of v0.3.0; v0.5.1 adds the `agent_reconcile` engine — safe persona dedup/cleanup-on-run via a hash-bearing `installed-agents.json` manifest, `safe_write`/`safe_delete_candidate`, deploy-before-delete, `.foundry-backup/`, `--agent-scope {global,workspace}` default global, metadata-only `~/.claude/` collision warning), `install-personal-os.py` (shim delegating to `install-foundry.py --with-personal-os`), `.sh` (POSIX wrapper), `.cmd` → `.ps1` (Windows wrappers, **enterprise-hardened**; v0.5.1 forwards `-AgentScope`/`-NoWorkspaceAgents`), `verify-foundry-setup.{sh,ps1,cmd}` (post-install verifiers, **14 G-checks** as of v0.5.1 — G14 = no duplicate personas across the Copilot-scanned roots) | [INSTALL.md](INSTALL.md) |
| `templates/` | Workspace assets deployed by installer: `AGENTS.md`, `.vscode/mcp.json` (uses `servers` key; registers BOTH foundry-server and personal-os-server as of v0.3.0), `.github/copilot-instructions.md`, `.github/agents/README.md`, `.github/skills/README.md` (v0.2.0+) | [INSTALL.md](INSTALL.md) §Step 2 |
| `foundry-server/tests/` | `test_foundry_server.py` — 136 unit tests (as of v0.5.0; 93 at v0.4.0, 33 at v0.3.0), stdlib unittest, no external deps | [docs/conventions.md](docs/conventions.md) §testing |
| `personal-os/personal-os-server/tests/` | `test_personal_os_server.py` — 43 unit tests (as of v0.3.0, +1 for `FOUNDRY_HOME` env override in persona-zoo enumerator), stdlib unittest | [personal-os/docs/conventions.md](personal-os/docs/conventions.md) |
| `docs/` | `design.md` (historical decision doc), `spec-review.md`, `architecture.md` (current-state), `conventions.md` (rules + Windows hardening), `CONTRIBUTING.md`, `plans/2026-05-18-personal-os-merge-design.md` (v0.3.0 merge design) | [docs/architecture.md](docs/architecture.md) |
| `personal-os/` | Subsystem subtree merged from `joogy06/vs-code-personal-os` on 2026-05-18 — full history preserved; source repo archived. See [Personal-os subsystem](#personal-os-subsystem) below. | [personal-os/PROJECT.md](personal-os/PROJECT.md) |
| `research/2026-05-11/` | 5 research briefs + foundry-server sketch — captured during the 2026-05-11 design session | (browse the directory) |

## Relationship to Microsoft Visual Studio Agent Skills

On 2026-05-13 Microsoft announced [Agent Skills in Visual Studio](https://devblogs.microsoft.com/visualstudio/agent-skills-in-visual-studio/) (Insiders), standardizing on the [agentskills.io](https://agentskills.io/specification) spec — the same spec Foundry adopted in v0.1.x. MS Copilot auto-discovers skills from four canonical paths: `.github/skills/`, `~/.copilot/skills/`, `~/.claude/skills/`, and `~/.agents/skills/`.

Foundry v0.2.0 aligns with that standard:

- **Foundry's `vs-code-copilot-foundry` skill family installs to `~/.copilot/skills/`** so VS Copilot, VS Code Copilot, and any agentskills.io-conformant client auto-discovers it natively — no need to route through the `foundry_skill_invoke` MCP tool.
- **The workspace installer scaffolds `<workspace>/.github/skills/`** with a small README so users can drop project-specific `SKILL.md` files and have MS Copilot pick them up automatically.
- **Backward-compat symlink** at the v0.1.x location `~/.vs-code-foundry/skills/vs-code-copilot-foundry` is created automatically for one minor version, then documented as removable in v0.3.x.

Where Foundry adds value MS doesn't ship out-of-the-box:

- **The orchestration layer** — the 5 personas (`@foundry` / `@forge` / `@bob` / `@alf` / `@pa`) implementing a disciplined design → build → review cascade.
- **Cross-CLI delegation** — `foundry_codex`, `foundry_gemini`, and the opt-in `foundry_claude` MCP tools deliver true multi-model orchestration with the user's own OAuth subscriptions.
- **Async long-running jobs** via the MCP Tasks primitive — design exploration, full Codex runs, and bob execution don't block the chat.
- **Local task + action lifecycle** — SQLite task store + JSONL action log scoped per-workspace.

`~/.claude/skills/` is OUT OF SCOPE for foundry-server enumeration unless the user dual-opts-in (config flag AND per-call parameter, see AGENTS.md R2 / F4 fix). MS Copilot's *native* auto-read of `~/.claude/skills/` is a separate ecosystem concern.

## Integration Map

```
User opens VS Code in a foundry-enabled workspace
         │
         │  Copilot Chat (Ctrl+Alt+I / ⌃⌘I)
         │  Model picker: pick Opus 4.8 / GPT-5.5 / Gemini 3.5 Flash / ...
         │  Type: @foundry <task>
         ▼
.github/agents/foundry.agent.md    ←── reads workspace AGENTS.md +
   (classifies task complexity)         .github/copilot-instructions.md
         │
         │  TRIVIAL/SIMPLE → act directly via built-in tools
         │  MEDIUM/COMPLEX → runSubagent('forge', ...)
         ▼
.github/agents/forge.agent.md
   (design phase, triple-model)
         │
         │  MCP tool call: foundry_codex (challenger) + foundry_gemini (analyst)
         │  Synthesize → write docs/plans/<date>-<topic>-design.md
         │  Handoff button → @bob
         ▼
.github/agents/bob.agent.md
   (execution)
         │
         │  Reads design doc
         │  WP loop: edit/applyPatch + execute/runInTerminal
         │  Per-WP commits; final test run; report
         │
         │  (OPTIONAL) foundry_claude for users who enabled the bridge
         │            spawns `claude -p --agent bob` as a subprocess
         ▼
foundry-server (~/.vs-code-foundry/server/foundry_server.py)
   (Python stdlib JSON-RPC 2.0 stdio)
         │
         │  subprocesses (depending on tool):
         │   - codex exec --ephemeral -s read-only
         │   - GOOGLE_CLOUD_PROJECT= GEMINI_API_KEY= gemini -m gemini-3.1-pro-preview -p
         │   - claude -p [--agent <name>]   (opt-in only)
         ▼
External CLIs (user-installed, separately authed)


   ── ALSO co-registered in workspace .vscode/mcp.json (v0.3.0+) ──

@kit (universal altitude — task tracking, day planning, cross-workspace surfacing)
         │
         │  MCP tool call: personal_os_* (14 tools — kit_task_create, kit_status,
         │                                kit_refresh, kit_queue_prompt, ...)
         ▼
personal-os-server (~/.vs-code-foundry/personal-os/server/personal_os_server.py)
   (Python stdlib JSON-RPC 2.0 stdio, MCP 2025-11-25)
         │
         │  State subtree: ~/.vs-code-foundry/personal-os/
         │   - kit.db (SQLite WAL)        - events.jsonl (append-only)
         │   - state/last-session.json    - outbox/<ws>/, inbox/<ws>/
         │
         │  Reads foundry-server state READ-ONLY (R13):
         │   - ~/.vs-code-foundry/tasks.db  (URI mode=ro)
         │   - ~/.vs-code-foundry/status/<ws>.json
```

## Personal-os subsystem

The `personal-os/` subtree is the merged-in `vs-code-personal-os` project (subtree merge 2026-05-18, full 6-commit history preserved; source repo `joogy06/vs-code-personal-os` archived in tombstone period). It ships **KIT** — a universal-altitude `@kit` persona that sits above the coding-altitude forge/bob/alf cascade. KIT tracks tasks across workspaces, renders a daily `morning-brief.md`, queues cross-workspace prompts via a JSON-envelope outbox/inbox, and integrates with the local wiki for personalization. Personal-os-server reads foundry-server state read-only (AGENTS.md R13) and writes only inside its own `~/.vs-code-foundry/personal-os/` subtree. For the locked v0.1 contract see [`personal-os/docs/kit-functional-spec.md`](personal-os/docs/kit-functional-spec.md); for the cross-CLI ratification record see [`personal-os/docs/kit-deliberation-2026-05-12.md`](personal-os/docs/kit-deliberation-2026-05-12.md); for the full subsystem architecture see [`personal-os/PROJECT.md`](personal-os/PROJECT.md).

## External Dependencies

| Service | Purpose | Failure Impact |
|---|---|---|
| GitHub Copilot subscription | Front-end LLM for all 5 personas; provides the model picker and chat surface | Cannot use Foundry — `@foundry` won't load |
| Anthropic API via Copilot or BYOK | Claude Opus 4.8 access for primary persona model | Falls back through persona `model:` chain (GPT-5.5 → Sonnet 4.6) |
| OpenAI API via Codex CLI OAuth | `foundry_codex` MCP tool — full Codex agent loop | `foundry_codex` reports "codex CLI not available"; design phase loses challenger perspective |
| Google Vertex / Gemini via Gemini CLI OAuth | `foundry_gemini` MCP tool — full Gemini agent loop | Same — analyst perspective lost |
| (Optional) Anthropic via Claude CLI | `foundry_claude` MCP tool, off by default | Bridge unavailable; native execution path unaffected |
| Python 3.10+ runtime | foundry-server itself | Server cannot start — install-foundry will refuse |
| `python3` / `python` / `py` in PATH | All entry points (.sh, .cmd, .ps1, .py) | Installer fails fast with clear error |

## Entry Points

| Entry Point | What Happens |
|---|---|
| **`installer/install-foundry.sh`** (POSIX) | Interactive installer (Linux / macOS); installs both servers by default |
| **`installer/install-foundry.cmd`** (Windows) | Enterprise-hardened cmd wrapper → ps1 → py. NO `-ExecutionPolicy Bypass`, NO dot-source, NO `-Command`. See [docs/conventions.md](docs/conventions.md) §windows. |
| `installer/install-foundry.ps1` | PowerShell entry point (can be called directly if user's policy allows) |
| `installer/install-foundry.py` | Cross-platform Python impl (called by the wrappers; can be invoked directly). v0.3.0 flags: `--with-personal-os` (default ON), `--migrate-legacy`. |
| `installer/install-personal-os.py` | Shim — delegates to `install-foundry.py --with-personal-os` (v0.3.0+) |
| `installer/verify-foundry-setup.{sh,cmd,ps1}` | Post-install verification (**14 G-checks as of v0.5.1**: foundry home, server file, 6 **coordinator** personas [worker personas present-if-globbed, never name-asserted], config.json, skill family, Python, optional CLIs, Claude bridge state, MCP protocol smoke, personal-os server file, personal-os state subtree, two-server mcp.json, **G13 capabilities.json manifest schema v1**, **G14 no duplicate foundry personas across the Copilot-scanned roots**) |
| `@foundry <task>` / `@kit <query>` in VS Code Copilot Chat | Top-level orchestration entries once installed |
| Direct `python3 ~/.vs-code-foundry/server/foundry_server.py` (stdin JSON-RPC) | MCP server smoke test or debugging |
| Direct `python3 ~/.vs-code-foundry/personal-os/server/personal_os_server.py` (stdin JSON-RPC) | personal-os-server smoke test or debugging |

## Configuration

| File / Variable | Purpose | Required |
|---|---|---|
| `~/.vs-code-foundry/config.json` | Foundry runtime config (Claude bridge on/off, timeouts, max concurrent jobs, paths) | Yes (auto-created by installer) |
| `~/.vs-code-foundry/capabilities.json` | Capability manifest (schema v1, v0.4.0+): presence-detected tool inventory + computed tier. **Presence hint, never a routing authority; never contains secrets/auth state (R14).** Written at install + first server start; refreshed via `refresh_capabilities.py`. | Auto-created (first run) |
| `~/.vs-code-foundry/tasks.db` | Local SQLite task store (per workspace via `workspace_id`) | Auto-created |
| `~/.vs-code-foundry/actions.jsonl` | Append-only action log | Auto-created |
| `<workspace>/.vscode/mcp.json` | Wires foundry-server as MCP server (uses `servers` key, NOT `mcpServers`) | Created by installer |
| `<workspace>/.github/copilot-instructions.md` | Workspace-specific Copilot guidance | Created by installer (if absent) |
| `<workspace>/.github/agents/*.agent.md` | 6 custom Copilot personas (workspace copy of the 6 in `~/.vs-code-foundry/agents/`, includes `kit` as of v0.3.0) | Created by installer |
| `~/.copilot/agents/*.agent.md` | 6 personas — user-level MS-standardized auto-discovery path that VS Code Copilot Chat scans natively. Deployed by `install_agents()` alongside the `~/.vs-code-foundry/agents/` bookkeeping copy (v0.3.3+) | Created by installer |
| `~/.vs-code-foundry/personal-os/` | Personal-os state subtree (kit.db, events.jsonl, state/, outbox/, inbox/) — v0.3.0+ | Auto-created when `--with-personal-os` (default) |
| `PERSONAL_OS_HOME` env var | Override default `${FOUNDRY_HOME:-~/.vs-code-foundry}/personal-os/` for personal-os state only | Optional |
| `<workspace>/.github/skills/README.md` | Workspace skills scaffold (drop project-specific `SKILL.md` files here for MS Copilot auto-discovery) | Created by installer (v0.2.0+) |
| `<workspace>/AGENTS.md` | Cross-tool project conventions | Template provided; user fills in (if absent) |
| `FOUNDRY_HOME` env var | Override default `~/.vs-code-foundry/` | Optional |
| `FOUNDRY_WORKSPACE` env var | Override workspace path resolution | Optional |

## See Also

- [README.md](README.md) — user-facing intro
- [INSTALL.md](INSTALL.md) — full install walk-through (Linux / macOS / Windows enterprise)
- [AGENTS.md](AGENTS.md) — canonical cross-tool dev guidance
- [docs/architecture.md](docs/architecture.md) — current-state architecture deep-dive
- [docs/design.md](docs/design.md) — original fork-architecture design (2026-05-11)
- [docs/spec-review.md](docs/spec-review.md) — subagent spec review of the design
- [docs/conventions.md](docs/conventions.md) — coding conventions + Windows cmd/ps1 enterprise-hardening rules
- [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md) — dev loop, test, commit, release
- [history.md](history.md) — repo history
- [tasks.md](tasks.md) — v1.1 backlog + Personal-os roadmap (post-merge)
- [personal-os/PROJECT.md](personal-os/PROJECT.md) — Personal-os subsystem architecture deep-dive
- [docs/plans/2026-05-18-personal-os-merge-design.md](docs/plans/2026-05-18-personal-os-merge-design.md) — v0.3.0 merge design doc
- [research/2026-05-11/](research/2026-05-11/) — 5 research briefs + implementation sketch
