# Workspace Agent Skills

Drop project-specific `SKILL.md` files here. Microsoft Visual Studio Copilot
(Insiders, 2026-05-13+) and GitHub Copilot CLI auto-discover skills from this
path. The agentskills.io specification is the canonical format.

## Layout

    .github/skills/
      my-skill-name/
        SKILL.md           # the skill definition (frontmatter + body)
        templates/         # optional supporting files
        examples/          # optional supporting files
      another-skill/
        SKILL.md

## What goes here vs. elsewhere

- `.github/skills/` (this directory) — **workspace-level skills** scoped to
  this project. Auto-discovered by MS Copilot per the agentskills.io spec.
- `.github/agents/` (sibling) — **personas / agents**, e.g., `@foundry`,
  `@forge`, `@bob`, `@alf`, `@pa`. Different layer; agents orchestrate work
  and may invoke skills.
- `~/.copilot/skills/` — **global skills** available across all workspaces.
  Foundry's `vs-code-copilot-foundry` family installs here.
- `~/.claude/skills/` — Claude Code's global skills; also auto-read by VS
  Copilot Insiders per the MS announcement.

## See also

- https://devblogs.microsoft.com/visualstudio/agent-skills-in-visual-studio/
- https://agentskills.io/specification
- https://github.com/github/awesome-copilot — curated community skills
