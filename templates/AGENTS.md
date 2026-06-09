# Project: <NAME>

> Replace this placeholder content with project-specific conventions. The structure below is the canonical AGENTS.md layout — Linux Foundation Agentic AI Foundation spec, read by 20+ AI tools including GitHub Copilot CLI, OpenAI Codex CLI, Cursor, Aider, and (with `chat.useAgentsMdFile: true`) VS Code Copilot Chat.

## What this project does

<1-2 sentences describing the project and its primary user.>

## Build / test / dev commands

- Install: `<command>`
- Build: `<command>`
- Test (all): `<command>`
- Test (single): `<command>`
- Lint: `<command>`
- Type-check: `<command>`
- Dev server: `<command>`

## Code style

- Language: `<TypeScript / Python / Go / etc.>`
- Formatter: `<prettier / black / gofmt / ...>` — auto-format on save recommended
- Linter: `<eslint / ruff / golangci-lint / ...>` — must pass before commit
- Type-checking: `<strict / standard / loose>`
- Line length: `<N chars>`
- Naming conventions: `<camelCase / snake_case / ...>`

## Project structure

- `src/` — application code
- `tests/` — test files mirroring src/ layout
- `docs/` — project documentation
- `<other>/` — `<what's there>`

## Testing instructions

<How to write a test in this project, where they live, what frameworks. Mention coverage thresholds if any.>

## Security considerations

- Never commit `.env`, `.env.local`, or any file matching `*.secret.*` patterns.
- Authentication tokens use the `${input:...}` MCP secret prompt pattern (see `.vscode/mcp.json`); never hardcode in YAML/JSON.
- Vulnerability scanning: `<cmd>` runs in CI.
- Dependencies are pinned to exact versions; bumps go through review.

## Commit & PR guidelines

- Commit messages: `<conventional / freeform / project pattern>`
- Branch naming: `<feature/.../, fix/..., chore/...>`
- PR template: see `.github/PULL_REQUEST_TEMPLATE.md` (if present)
- Squash on merge: `<yes/no>`
- Required reviewers: `<list or "any team member">`

## Foundry workflow (this project uses VS Code Foundry)

- Use `@foundry` in Copilot Chat for any non-trivial change. It routes to `@forge` for design, `@bob` for execution, `@alf` for review.
- Designs go to `docs/plans/YYYY-MM-DD-<topic>-design.md`.
- The `foundry-server` MCP server is configured at `.vscode/mcp.json` and runs from `~/.vs-code-foundry/server/`.
- See `~/.vs-code-foundry/skills/vs-code-copilot-foundry/SKILL.md` for the full reference.

## KIT — universal-altitude assistant (v0.3.0+)

Workspaces using foundry also get **KIT**, the personal-os subsystem that operates at universal altitude (across all your workspaces, not just this one). Invoke `@kit` in Copilot Chat for cross-workspace task tracking, project scaffolding, cross-window orchestration, day planning, and personalization. KIT shares the same MCP transport as foundry — `personal-os-server` is co-registered alongside `foundry-server` in `.vscode/mcp.json`, with state at `~/.vs-code-foundry/personal-os/`.

## Boundaries (DO NOT)

- Do NOT add `Co-Authored-By: Claude` (or any AI attribution) to commit messages — local convention.
- Do NOT use `--no-verify` to bypass git hooks unless the user explicitly asks.
- Do NOT push directly to `main` / `master` — use PRs.
- Do NOT modify `<list project-specific off-limits paths>`.
- Do NOT downgrade dependencies without explicit user approval.
- Do NOT commit binary artifacts to source control (use `.gitignore`).

## Cross-references

- Architecture: see `docs/<file>.md` or `PROJECT.md` if present
- Per-component docs: `docs/components/<name>/COMPONENT.md` (if applicable)
- Decision log: `docs/decisions/` (ADRs, if applicable)
- Wiki: `<wiki location>` (if applicable)

## See also

- `.github/copilot-instructions.md` — Copilot-specific guidance (loaded automatically)
- `~/.vs-code-foundry/skills/vs-code-copilot-foundry/SKILL.md` — Foundry parent skill
