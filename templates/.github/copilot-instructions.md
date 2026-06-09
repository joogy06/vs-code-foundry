# Copilot Instructions for this project

This project uses **VS Code Foundry** — a `design → build → review` agentic workflow built on Copilot's custom-agent + MCP customization stack.

## How to invoke Foundry

Type one of these in Copilot Chat:

- `@foundry <task>` — top-level entry; auto-routes by complexity
- `@forge <task>` — design exploration directly
- `@bob <design path or WPs>` — execution
- `@alf <target>` — review/audit
- `@pa <command>` — task lifecycle / status / routing (workspace altitude)
- `@kit <command>` — universal-altitude assistant for cross-workspace task tracking, project scaffolding, cross-window orchestration, and day planning

Foundry's persona files are at `.github/agents/*.agent.md` (workspace, committed) AND at `~/.vs-code-foundry/agents/*.agent.md` (user-level source-of-truth). VS Code Copilot loads the workspace versions first.

## When to use what

| Situation | Use |
|---|---|
| One-line fix / config tweak | Direct chat (no `@foundry` needed) |
| Single-file change, clear output | `@bob` or direct |
| Multi-file change with design decisions | `@foundry` (routes to `@forge` then `@bob`) |
| Architectural / multi-approach | `@foundry` (full COMPLEX path) |
| "Is X still current / safe?" | `@alf` |
| Tracking work / status / routing recs | `@pa` |

## Conventions you should follow

- **NEVER add `Co-Authored-By: Claude`** (or any AI attribution) to commit messages.
- **NEVER use `--no-verify`** to bypass git hooks unless the user explicitly asks.
- **NEVER push to `main`** without explicit user approval.
- **ALWAYS read `AGENTS.md`** in the workspace root before starting non-trivial work — it has the project's build/test/lint commands and code-style conventions.
- **ALWAYS read `docs/plans/`** for any pre-existing design docs related to the area you're working in.
- **ALWAYS run the full test suite at completion**, not just the tests you wrote.

## Model selection

Default model fallback chain (declared per-persona):

1. Claude Opus 4.8 — primary for design + execution (requires Copilot Pro+ or Business/Enterprise)
2. GPT-5.5 — fallback for design (Pro+ tier)
3. Claude Sonnet 4.6 — last-resort fallback

For cross-model orchestration (challenger / analyst / second opinion), Foundry delegates to:

- `foundry_codex` MCP tool → Codex CLI (GPT-5.4) full agent session
- `foundry_gemini` MCP tool → Gemini CLI (Gemini 3.1 Pro) full agent session
- `foundry_claude` MCP tool → Claude CLI (OPT-IN; off by default)

You don't need to call these explicitly — `@forge` does it automatically for MEDIUM/COMPLEX tasks.

## Debugging Foundry behavior

If `@foundry` isn't appearing in the agent dropdown:
- Confirm `.github/agents/foundry.agent.md` exists in the workspace
- Reload VS Code window (Ctrl+Shift+P → "Developer: Reload Window")
- Check the chat **References** pane after a turn — it lists which files were injected

If foundry-server isn't starting:
- Check the VS Code MCP output channel (Output → "MCP")
- Verify `python3` is in PATH: `which python3`
- Verify the foundry-server file exists: `ls ~/.vs-code-foundry/server/foundry_server.py`
- Run `@foundry health` — if it returns a backend report, server is up

If `foundry_codex` / `foundry_gemini` are failing:
- Check `codex --version` / `gemini --version` in your terminal
- Ensure OAuth is current: `codex auth login` / `gemini auth login`
- Check Foundry config: `cat ~/.vs-code-foundry/config.json`

## Optional Claude Code bridge

If you have Claude Code installed and want `foundry_claude` available:

```bash
~/.vs-code-foundry/bin/foundry-cli enable claude-bridge
```

This adds `foundry_claude` to the tool list. `@bob` can then delegate sub-tasks to `claude -p --output-format json` when useful. Disabled by default; users without Claude Code see no difference.

## See also

- `AGENTS.md` (workspace root) — project conventions (cross-tool)
- `.github/agents/*.agent.md` — the 5 Foundry personas
- `~/.vs-code-foundry/skills/vs-code-copilot-foundry/SKILL.md` — Foundry parent skill + references/
