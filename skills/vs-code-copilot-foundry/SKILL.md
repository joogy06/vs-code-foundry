---
name: vs-code-copilot-foundry
description: Use when setting up, using, or troubleshooting the Foundry agentic workflow inside VS Code with GitHub Copilot — `@foundry` custom agent + `foundry-server` MCP + 5 persona files. Covers VS Code Chat, Copilot CLI, multi-model orchestration (Opus 4.7 / GPT-5.4 / Gemini 3.1 Pro), AGENTS.md and `.vscode/mcp.json` templates, BYOK setup. Foundry is a standalone fork that does NOT depend on or modify a Claude Code installation.
---

# VS Code Copilot Foundry

A self-contained agentic workflow for **VS Code + GitHub Copilot**. Implements a `design → build → review` cascade (forge → bob → alf, with pa for task lifecycle) using Copilot's native customization stack — custom agents (`*.agent.md`), agent skills (`SKILL.md`), and MCP servers — plus a focused Python MCP server (`foundry-server`).

This SKILL.md is the parent of the `vs-code-copilot-*` family. Read the relevant `references/*.md` files for setup walk-throughs, multi-model patterns, and tool reference.

## Foundry is a fork, not an extension

Foundry has its own home (default `~/.vs-code-foundry/`), its own persona files, and its own MCP server. It does NOT install into, read from, or modify `~/.claude/`. Users who have Claude Code installed can use it in parallel; users who don't can adopt Foundry without ever installing the `claude` CLI.

The optional `foundry_claude` MCP tool (disabled by default) is the ONE place Foundry ever touches Claude Code — and only via the `claude` CLI as a subprocess, never directly.

## When to use this skill

- Setting up a project to use the Foundry workflow inside VS Code Copilot Chat
- Authoring or modifying `*.agent.md` persona files for `@foundry` / `@forge` / `@bob` / `@alf` / `@pa`
- Wiring `foundry-server` into `.vscode/mcp.json`
- Switching between Opus 4.7 / GPT-5.4 / Gemini 3.1 Pro inside one Copilot Chat session
- Bringing your own provider keys (BYOK on Copilot Business / Enterprise)
- Migrating an existing project to a foundry-enabled VS Code workspace
- Troubleshooting persona loading, MCP server startup, or model-routing failures

## When NOT to use this skill

- Building a brand-new orchestration system from scratch with no chat front-end
- Working in `claude` CLI only — use Claude Code's own forge skill instead
- Configuring Claude Code's VS Code extension (the `anthropic.claude-code` Marketplace extension) — that's a separate tool (Claude Code IN the IDE, not a Copilot integration)
- Per-project Confluence / Jira sync — Foundry's `@pa` has a local task store but doesn't ship Jira/Confluence sync in v1

## Quick task index

| Task | Read |
|---|---|
| Install Foundry into a fresh workspace | [`references/setup-vscode-chat.md`](references/setup-vscode-chat.md) |
| Use Foundry from the standalone Copilot CLI | [`references/setup-copilot-cli.md`](references/setup-copilot-cli.md) |
| Switch models mid-conversation | [`references/multi-model.md`](references/multi-model.md) |
| Bring your own provider keys (Business / Enterprise) | [`references/byok-setup.md`](references/byok-setup.md) |
| Author a new custom agent persona | [`references/custom-agents-spec.md`](references/custom-agents-spec.md) |
| Call a foundry-server MCP tool from your own agent | [`references/mcp-tools-spec.md`](references/mcp-tools-spec.md) |
| Architecture deep-dive (how foundry-server delegates to codex/gemini) | [`references/architecture.md`](references/architecture.md) |
| Diagnose a misbehaving setup | [`references/troubleshooting.md`](references/troubleshooting.md) |

## Architecture in one paragraph

The user opens VS Code with Copilot Chat enabled and types `@foundry build a small feature`. Copilot loads `.github/agents/foundry.agent.md` (workspace) or `~/.copilot/agents/foundry.agent.md` (user-level), depending on what the installer set up. The agent classifies complexity (TRIVIAL / SIMPLE / MEDIUM / COMPLEX). For TRIVIAL/SIMPLE it acts directly with built-in tools. For MEDIUM/COMPLEX it calls `runSubagent` to invoke `@forge`; forge calls foundry-server MCP tools (`foundry_codex`, `foundry_gemini`) for triple-model challenger output; user reviews the design; forge hands off to `@bob` via a chat handoff button; bob decomposes into work packages and edits files using Copilot's native edit/execute tools. Optional: if user has enabled the Claude bridge, bob can delegate complex sub-tasks to `foundry_claude` which spawns `claude -p` as a subprocess.

## Components in this fork

| Component | Path (during R&D) | Path (after install) |
|---|---|---|
| Parent skill | `vs-code-foundry/skills/vs-code-copilot-foundry/SKILL.md` | `~/.vs-code-foundry/skills/vs-code-copilot-foundry/SKILL.md` |
| 8 reference docs | `vs-code-foundry/skills/vs-code-copilot-foundry/references/` | `~/.vs-code-foundry/skills/vs-code-copilot-foundry/references/` |
| 5 persona files | `vs-code-foundry/agents/{foundry,forge,bob,alf,pa}.agent.md` | `~/.vs-code-foundry/agents/` AND workspace `.github/agents/` |
| foundry-server | `vs-code-foundry/foundry-server/foundry_server.py` | `~/.vs-code-foundry/server/foundry_server.py` |
| Workspace templates | `vs-code-foundry/templates/` | applied to workspace by installer |
| Installer | `vs-code-foundry/installer/install-foundry.{sh,ps1,py}` | runs from clone; not installed itself |

## What this does NOT install or modify

| Path | Status |
|---|---|
| `~/.claude/` (any subdirectory) | NEVER modified |
| `~/.codex/` | NEVER modified (only `codex exec` invoked as subprocess) |
| `~/.gemini/` | NEVER modified (only `gemini -p` invoked as subprocess) |
| Existing project files (AGENTS.md, .vscode/mcp.json, .github/copilot-instructions.md) | Backed up to `.foundry-backup/<timestamp>/` if present, then merged or replaced per user choice |

## Quick install

See [INSTALL.md](../../../INSTALL.md) for the full walk-through. TL;DR:

```bash
git clone https://github.com/<owner>/vs-code-foundry ~/vs-code-foundry-src
cd ~/vs-code-foundry-src
bash installer/install-foundry.sh

# Then in VS Code Copilot Chat:
@foundry health
```

## Multi-model orchestration

Three layers:

| Layer | Mechanism | Where |
|---|---|---|
| 1. Narrator | User picks Copilot model in chat dropdown | Chat UI |
| 2. Persona fallback | `model: ['Opus 4.7', 'GPT-5.5', ...]` chain in `*.agent.md` frontmatter | Each foundry persona file |
| 3. Sub-task delegation | `runSubagent({ name, model, prompt })` for native Copilot models; `foundry_codex` / `foundry_gemini` MCP tools for full external CLI sessions | Inside agent body |

For Business / Enterprise: BYOK lets you plug your own Anthropic / OpenAI / Google keys directly into Copilot's model picker. See [`references/byok-setup.md`](references/byok-setup.md).

## Cross-CLI orchestration

`foundry-server` exposes Codex + Gemini (and optional Claude) delegation as MCP tools:

- `foundry_codex(prompt, kind)` → `codex exec --ephemeral -s read-only` subprocess
- `foundry_gemini(prompt, kind)` → `GOOGLE_CLOUD_PROJECT= GEMINI_API_KEY= gemini -m gemini-3.1-pro-preview -p` subprocess (host directive for OAuth path)
- `foundry_claude(prompt, agent)` → OPT-IN: `claude -p --output-format json` subprocess

All three run with timeouts and capture output via stdout. Foundry has its own job manager (`foundry_jobs.py`) tracking subprocess state.

## Hard rules

This skill (and Foundry as a whole) honors:

- **NEVER** modify `~/.claude/` for any reason during install, runtime, or upgrade.
- **NEVER** require Claude Code to be installed. All foundry features work standalone.
- **NEVER** add `Co-Authored-By: Claude` lines to git commits.
- **NEVER** bypass git hooks unless the user explicitly asks.
- **ALWAYS** back up existing workspace files to `.foundry-backup/<timestamp>/` before overwriting.
- **ALWAYS** use the canonical Gemini host directive for `gemini` subprocess invocations (`GOOGLE_CLOUD_PROJECT= GEMINI_API_KEY= gemini -m gemini-3.1-pro-preview`).
- **OPT-IN** for the optional Claude bridge — disabled by default; user must explicitly enable in `~/.vs-code-foundry/config.json` or via `foundry-cli enable claude-bridge`.

## Anti-patterns

| Don't | Why |
|---|---|
| Install foundry-server to `~/.claude/foundry-server/` to "save space" | Violates the fork principle. Use `~/.vs-code-foundry/` exclusively. |
| Symlink foundry persona files to `~/.claude/agents/*.md` | Different ecosystems. Foundry has its own persona files in `.github/agents/` (workspace) or `~/.copilot/agents/` (user). |
| Use `gemini` headlessly without the host directive | OAuth path requires `GOOGLE_CLOUD_PROJECT=` and `GEMINI_API_KEY=` to be empty in the subprocess env. foundry_gemini does this automatically. |
| Enable `foundry_claude` bridge without verifying `claude` is in PATH | `foundry-server` rejects the call with a clear error, but better to verify at install time. |
| Run `foundry-server` outside of VS Code's MCP lifecycle | Server expects to be a subprocess of VS Code Copilot. Standalone is only for smoke testing. |
| Edit `.github/agents/*.agent.md` directly and lose the changes on next upgrade | Either commit the workspace files (they're tracked) OR edit `~/.vs-code-foundry/agents/*.agent.md` (source of truth) and re-deploy. |
| Trust per-token billing math across the 2026-06-01 GitHub multiplier flip | Check `docs.github.com/copilot/concepts/billing` for live numbers. |
| Use AGENTS.md with internal secrets | Plaintext, committed. Use env-var references and `${input:...}` MCP inputs instead. |

## See also

- `claude-code-cli` (Claude Code CLI reference — for users who have Claude Code)
- `gh-copilot-cli` (GitHub Copilot CLI reference — for users who want the headless `copilot` CLI experience)
- `gemini-cli` (Gemini CLI reference)
- `codex-orchestration` (cross-CLI delegation patterns — foundry-server reuses the codex/gemini subprocess pattern)
- `git-cli-bridge` (sandbox bridge — pattern reused by foundry-server for restricted environments)
- `mcp-server-creator` (MCP server authoring reference)

## Verified facts (May 2026)

| Fact | Status | Source |
|---|---|---|
| VS Code Copilot 1.107+ supports MCP spec 2025-11-25 with Tasks primitive | VERIFIED | `research/vs-code-copilot-2026/03-mcp-integration.md` |
| `.vscode/mcp.json` uses top-level key `servers` | VERIFIED | research brief 03 §1.2 |
| Custom agent format is `*.agent.md` in `.github/agents/` (workspace) or `~/.copilot/agents/` (user) | VERIFIED | research brief 02 §1 |
| Custom agents support `model:` fallback chains | VERIFIED | research brief 02 §1, brief 04 §A |
| `runSubagent` max depth 5; sub-model ≤ parent cost-tier | VERIFIED | research brief 01 §3, brief 04 §B |
| BYOK GA in VS Code 1.117 (Apr 22 2026) on Business/Enterprise | VERIFIED | research brief 04 §1 |
| Per-token billing flips 2026-06-01 | VERIFIED | research brief 01 §0, brief 04 §1 |
| `~/.claude/agents/*.agent.md` auto-discovery in VS Code | NEEDS-FOLLOWUP | spec-review M1; foundry installs to `.github/agents/` and `~/.copilot/agents/` as primary instead |
| `tools.tasks: true` vs top-level `tasks: {}` capability shape | NEEDS-FOLLOWUP | spec-review M3; foundry-server declares both, lets client pick |
