# vs-code-foundry — index

Quick navigation across all docs in this repo.

## Top-level

| File | Purpose |
|---|---|
| [README.md](README.md) | User-facing intro — what it is, who it's for, quick install |
| [INSTALL.md](INSTALL.md) | Full install walk-through — POSIX + Windows enterprise |
| [PROJECT.md](PROJECT.md) | Architecture map — components, integration edges, external deps (auto-read by Claude Code at session start) |
| [AGENTS.md](AGENTS.md) | Canonical cross-tool dev guidance (read by Claude / Copilot / Codex / Gemini) |
| [CLAUDE.md](CLAUDE.md) | Symlink to AGENTS.md (Claude Code session-start convention) |
| [CHANGELOG.md](CHANGELOG.md) | Keep-a-Changelog per-release notes — v0.1.0 through v0.5.0 |
| [history.md](history.md) | Repo history (auto-read at session start) |
| [tasks.md](tasks.md) | Current backlog |
| [session_control.md](session_control.md) | Active session tracker |
| [remote_claude.md](remote_claude.md) | Cross-machine handover bridge (Linux dev box ↔ Windows laptop, git-synced) |
| [cross-repo-review.md](cross-repo-review.md) | Cross-pollination queue with internal-rnd sibling (per R11) |
| [LICENSE](LICENSE) | MIT |
| [.gitattributes](.gitattributes) | Line-ending normalization (CRLF for `.cmd`/`.ps1`, LF for `.sh`/`.py`/`.md`) |

## Components (subdirectories)

| Path | Purpose |
|---|---|
| [`installer/`](installer/) | Cross-platform installer + verifier (sh, cmd, ps1, py); v0.3.0 also ships `install-personal-os.py` shim |
| [`foundry-server/`](foundry-server/) | Python MCP server (16 tools; v0.5 adds a `perspective_policy` sibling key on `foundry_capabilities` — no new tool) + `foundry_env.py` (capability scanner) + `refresh_capabilities.py` (manual refresh) + `roster.py` (model roster + perspective-plan resolver, v0.5.0) + 136 unit tests (93 at v0.4.0, 33 at v0.3.0) |
| [`personal-os/`](personal-os/) | Personal-os subsystem (merged 2026-05-18) — KIT MCP server, persona, templates, installer shim, pre-merge history preserved |
| [`personal-os/personal-os-server/`](personal-os/personal-os-server/) | Python MCP server for KIT + 43 unit tests (as of v0.3.0) |
| [`.github/workflows/`](.github/workflows/) | GitHub Actions CI (`ci.yml` — 6-job matrix: Ubuntu + macOS × Python 3.10/3.11/3.12) |
| [`docs/plans/`](docs/plans/) | Per-bundle design docs (`2026-05-11-f1-f2-f3-bundle-design.md`, `2026-05-13-v013-cleanup-design.md`, `2026-05-15-v020-ms-agent-skills-alignment-design.md`, `2026-05-18-personal-os-merge-design.md`, `2026-05-23-testbed-design-WIP.md`, `2026-06-06-env-adaptive-cascade-design.md`, `2026-06-08-dynamic-perspective-dispatch-design.md`, `2026-06-08-installer-agent-reconcile-design.md`, `2026-06-08-v0.6-agent-foundry-bridge-design-BRIEF.md`) |
| [`agents/`](agents/) | 10 custom Copilot personas — 6 coordinators (foundry, forge, bob, alf, pa, kit) + 4 Tier-0 stance workers (challenger, analyst added v0.4.0; proposer, steelman added v0.5.0; subagent-only, model-agnostic) |
| [`.wiki/`](.wiki/) | Project knowledge base (embedded git repo, gitignored) — VS Code 1.123 + multi-model-orchestration research/analysis. Bound via `.wiki-link`. Not a shipped product component. |
| [`skills/vs-code-copilot-foundry/`](skills/vs-code-copilot-foundry/) | Parent skill family — SKILL.md + 8 references + scripts |
| [`templates/`](templates/) | Workspace assets deployed by installer (AGENTS.md template, .vscode/mcp.json template registering BOTH servers in v0.3.0, .github/copilot-instructions.md template, .github/agents/README.md) |
| [`docs/`](docs/) | Design + spec review + architecture + conventions + CONTRIBUTING |
| [`research/2026-05-11/`](research/2026-05-11/) | 5 research briefs + implementation sketch (the input to the v0.1.0 design) |

## Deep docs in `docs/`

| File | Purpose |
|---|---|
| [docs/design.md](docs/design.md) | Original 2026-05-11 fork-architecture decision doc (v2 — rewritten after user clarified the fork constraint) |
| [docs/spec-review.md](docs/spec-review.md) | Subagent review of `design.md` — APPROVED with 3 MODERATE issues (M1/M2/M3 — all addressed in v0.1.0/v0.1.1) |
| [docs/architecture.md](docs/architecture.md) | Current-state internal architecture (layers, persona orchestration, server internals, installer chain, multi-model, security model) |
| [docs/conventions.md](docs/conventions.md) | Coding conventions deep-dive — **especially Windows cmd/ps1 enterprise-hardening rules** |
| [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md) | Dev loop — clone, edit, test, commit, release |
| [docs/plans/2026-05-18-personal-os-merge-design.md](docs/plans/2026-05-18-personal-os-merge-design.md) | v0.3.0 merge design — 16 WPs, R1-R13 reconciliation, two-server topology, fail-fast on legacy |
| [docs/plans/2026-06-06-env-adaptive-cascade-design.md](docs/plans/2026-06-06-env-adaptive-cascade-design.md) | v0.4 env-adaptive cascade design (#46/#47) — first-run capability scan, capabilities.json, foundry_capabilities tool, Tier-0 native-subagent floor, challenger/analyst worker personas, contract map rev 3 |
| [docs/plans/2026-06-08-dynamic-perspective-dispatch-design.md](docs/plans/2026-06-08-dynamic-perspective-dispatch-design.md) | v0.5.0 — roster.py `(stance×model×angle)` dispatch, `perspective_policy` sibling, stance workers (proposer/steelman), 3-fact diversity honesty, contract map rev 4 |
| [docs/plans/2026-06-08-installer-agent-reconcile-design.md](docs/plans/2026-06-08-installer-agent-reconcile-design.md) | v0.5.1 — safe hash-verified persona dedup, deploy-before-delete, `KNOWN_PERSONA_HASHES` migration, `--agent-scope`, #20 collision warning, verifier G14 |
| [docs/plans/2026-06-08-v0.6-agent-foundry-bridge-design-BRIEF.md](docs/plans/2026-06-08-v0.6-agent-foundry-bridge-design-BRIEF.md) | **v0.6 DESIGN BRIEF** (not yet built) — vs-code-foundry as the thin VS Code bridge to agent-foundry: generated subagent-team floor + CLI delegation + skills routing. Start a fresh forge cycle on it |

## Personal-os subsystem docs (merged 2026-05-18)

| File | Purpose |
|---|---|
| [personal-os/PROJECT.md](personal-os/PROJECT.md) | Personal-os subsystem architecture map — components, integration map, external deps |
| [personal-os/docs/kit-functional-spec.md](personal-os/docs/kit-functional-spec.md) | **Authoritative v0.1 KIT contract** — 14 tools, state shapes, persona-zoo invariants. Read first when working in personal-os/. |
| [personal-os/docs/kit-deliberation-2026-05-12.md](personal-os/docs/kit-deliberation-2026-05-12.md) | Cross-CLI ratification record (Claude + Codex + Gemini) for the locked v0.1 contract |
| [personal-os/docs/design.md](personal-os/docs/design.md) | Founding-discussion design history (superseded as decision record by kit-functional-spec.md) |
| [personal-os/docs/conventions.md](personal-os/docs/conventions.md) | Personal-os legacy coding conventions (superseded by root [docs/conventions.md](docs/conventions.md) post-merge) |
| [personal-os/progress/contract-map.yaml](personal-os/progress/contract-map.yaml) | **Rev 1 (historical, immutable, signed)** — personal-os-only contract map from the 2026-05-12 KIT ship. HMAC-signed under personal-os's own `.forge/session.key`. Do not re-sign under foundry's key. |
| `progress/contract-map.yaml` (root, rev 2) | **Rev 2 (current) — generated by WP-15** of the v0.3.0 merge. Foundry-wide: both servers, all 6 personas, all components. Will land after this WP-08 commit. |
| [personal-os/AGENTS.md](personal-os/AGENTS.md) | **HISTORICAL** — v0.1 personal-os rule record, superseded by root AGENTS.md R1-R13 |

## Reference docs in `skills/vs-code-copilot-foundry/references/`

| File | Status | Purpose |
|---|---|---|
| [setup-vscode-chat.md](skills/vs-code-copilot-foundry/references/setup-vscode-chat.md) | DONE (v0.1.0) | Step-by-step VS Code Chat setup |
| [multi-model.md](skills/vs-code-copilot-foundry/references/multi-model.md) | DONE (v0.1.0) | Six-tier multi-model orchestration (picker / persona chain / runSubagent / foundry_codex / foundry_gemini / BYOK) |
| [mcp-tools-spec.md](skills/vs-code-copilot-foundry/references/mcp-tools-spec.md) | DONE (v0.1.0) | Complete schema reference for the 15 surfaced MCP tools |
| [capability-tiers.md](skills/vs-code-copilot-foundry/references/capability-tiers.md) | DONE (v0.4.0) | Tier 0/1/2 model, `capabilities.json` schema, routing semantics, Tier-0 native-subagent floor, refresh affordance, cost-tier ceiling guidance |
| [architecture.md](skills/vs-code-copilot-foundry/references/architecture.md) | STUB (v1.2) | (see tasks.md #2) |
| [byok-setup.md](skills/vs-code-copilot-foundry/references/byok-setup.md) | STUB (v1.2) | (see tasks.md #3) |
| [custom-agents-spec.md](skills/vs-code-copilot-foundry/references/custom-agents-spec.md) | STUB (v1.2) | (see tasks.md #4) |
| [setup-copilot-cli.md](skills/vs-code-copilot-foundry/references/setup-copilot-cli.md) | STUB (v1.2) | (see tasks.md #5) |
| [troubleshooting.md](skills/vs-code-copilot-foundry/references/troubleshooting.md) | STUB (v1.2) | (see tasks.md #6) |

## Research briefs in `research/2026-05-11/`

| File | Topic |
|---|---|
| [01-chat-agent-mode.md](research/2026-05-11/01-chat-agent-mode.md) | VS Code Copilot Agent Mode (May 2026) — three personas, three permission tiers, full slash-command list, subagent depth, 8 hook lifecycle events |
| [02-custom-modes-agents.md](research/2026-05-11/02-custom-modes-agents.md) | `.chatmode.md` → `.agent.md` rename (early 2026), six composable customization layers, agentskills.io spec, `.claude/agents/` first-class detection |
| [03-mcp-integration.md](research/2026-05-11/03-mcp-integration.md) | `.vscode/mcp.json` uses `servers` key (NOT `mcpServers`), MCP spec 2025-11-25 with Tasks primitive, 128-tool ceiling, sampling support |
| [04-multi-model.md](research/2026-05-11/04-multi-model.md) | Exact model availability table (Opus 4.5/4.6/4.7, Sonnet 4.5/4.6, Haiku 4.5; GPT-5.4/5.5; Gemini 2.5/3.1 Pro), BYOK GA in 1.117, per-token billing flip 2026-06-01 |
| [05-extension-apis.md](research/2026-05-11/05-extension-apis.md) | 7 integration paths (Chat Participant, LM API, Tool API, Provider API, MCP contribution, Custom Agent, Skill), reference extensions to study |
| [foundry-server-sketch.md](research/2026-05-11/foundry-server-sketch.md) | Implementation reference used during WP-4/WP-5 of the build — modules, JsonRpcServer, JobManager, SkillRegistry sketches |

## Quick navigation by task

| I want to... | Read |
|---|---|
| Install foundry as a user | [INSTALL.md](INSTALL.md) |
| Understand the architecture before editing | [PROJECT.md](PROJECT.md) → [docs/architecture.md](docs/architecture.md) |
| Follow the dev rules | [AGENTS.md](AGENTS.md) → [docs/conventions.md](docs/conventions.md) |
| Work on the Windows installer | [docs/conventions.md](docs/conventions.md) §1 (HARD-RULES) → [installer/install-foundry.cmd](installer/install-foundry.cmd) (canonical pattern) |
| Add a new MCP tool | [docs/architecture.md](docs/architecture.md) §foundry-server-internals → [foundry-server/foundry_server.py](foundry-server/foundry_server.py) `TOOL_SCHEMAS` → write a test in [foundry-server/tests/](foundry-server/tests/) |
| Edit a persona | [agents/<name>.agent.md](agents/) + smoke-test in VS Code Chat |
| Release a new version | [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md) §Release process |
| Understand why we forked | [docs/design.md](docs/design.md) §0 (Scope clarification) |
| See what's left to do | [tasks.md](tasks.md) |
| Trace what happened on 2026-05-11 | [history.md](history.md) |
