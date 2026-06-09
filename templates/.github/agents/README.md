# `.github/agents/` — Foundry custom Copilot agents

This directory contains the 6 Foundry custom Copilot agent persona files:

- `foundry.agent.md` — top-level orchestrator
- `forge.agent.md` — design exploration
- `bob.agent.md` — execution
- `alf.agent.md` — review / evolution
- `pa.agent.md` — task lifecycle (workspace altitude)
- `kit.agent.md` — universal-altitude assistant for cross-workspace task tracking, project scaffolding, cross-window orchestration, day planning (v0.3.0+, personal-os subsystem)

**These files are deployed by the Foundry installer** (`bash installer/install-foundry.sh` or the equivalent PowerShell / Python entry point). The installer copies them from `vs-code-foundry/agents/` in the source tree (or `~/.vs-code-foundry/agents/` on installed systems) into this workspace `.github/agents/` directory.

## Why this README exists in the template

When you `git clone` the foundry source repo, this README is what you see in `templates/.github/agents/`. The 5 actual `*.agent.md` files are NOT duplicated here — they live in `vs-code-foundry/agents/` as the single source of truth. The installer copies them in at install time.

After install, your workspace `.github/agents/` will contain the 5 `*.agent.md` files plus this README. Commit them all — they're project conventions.

## Updating the personas

If you want to update the personas (e.g., to add project-specific guidance):

1. Edit the file directly here, OR
2. Edit `~/.vs-code-foundry/agents/<name>.agent.md` (source of truth) and run `~/.vs-code-foundry/bin/foundry-cli redeploy --workspace .`

Option 2 makes the change persistent across workspaces. Option 1 is workspace-scoped.

## VS Code settings to enable

```jsonc
// .vscode/settings.json
{
  "chat.useCustomizationsInParentRepositories": true,
  "chat.subagents.allowInvocationsFromSubagents": true
}
```

These let workspace `.github/agents/*.agent.md` files be loaded, and let `@foundry` invoke `@forge` invoke `@bob` (depth-5 max per Copilot constraint).

## Sibling: `.github/skills/`

Microsoft Visual Studio Copilot (Insiders, 2026-05-13+) standardized auto-discovery on a four-path set: `.github/skills/`, `~/.copilot/skills/`, `~/.claude/skills/`, and `~/.agents/skills/`. The agentskills.io specification is the canonical format.

Foundry's installer creates `.github/skills/` as a sibling to this directory and drops a small README explaining what goes there:

- **`.github/skills/`** — workspace-level skills (project-scoped, agentskills.io spec).
- **`.github/agents/`** (this directory) — workspace-level personas / agents. Different layer; agents orchestrate work and may invoke skills.
- **`~/.copilot/skills/`** — global skills available across all workspaces. Foundry's `vs-code-copilot-foundry` family installs here (v0.2.0+ — was `~/.vs-code-foundry/skills/` in v0.1.x).
- **`~/.copilot/agents/`** — global personas. Foundry's 5 personas can be deployed here too if you want them in every workspace without the `chat.useCustomizationsInParentRepositories` flag.

## See also

- `~/.copilot/skills/vs-code-copilot-foundry/references/custom-agents-spec.md` — full `*.agent.md` schema
- `~/.copilot/skills/vs-code-copilot-foundry/SKILL.md` — Foundry parent skill
- https://devblogs.microsoft.com/visualstudio/agent-skills-in-visual-studio/ — Microsoft's 2026-05-13 announcement
- https://agentskills.io/specification — canonical SKILL.md format
