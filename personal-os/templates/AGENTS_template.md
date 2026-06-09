# AGENTS.md — {{PROJECT_NAME}}

> Canonical cross-tool developer guidance for this workspace. Read by
> Claude Code (via `CLAUDE.md` symlink), GitHub Copilot CLI, Codex CLI,
> Gemini CLI. When working in this workspace, follow this file.

## What this project does

{{BRIEF}}

## Hard rules (inherited from vs-code-personal-os AGENTS.md)

These rules apply to ANY workspace KIT scaffolds. If you change them, also
update the source-of-truth at `vs-code-personal-os/AGENTS.md`.

- **R5** — `.vscode/mcp.json` uses an absolute Python path (not `"python3"`).
- **R6** — No `Co-Authored-By: Claude` in commit messages. No AI
  attribution lines. No `--no-verify` unless explicitly asked.
- **R8** — Python stdlib only by default. If you need a pip dep, document
  it here first.
- **R11** — No background daemons / cron jobs / file watchers.

## Build / test / lint

(none yet — fill in as the project takes shape)

## Repo layout

```
.
├── PROJECT.md
├── HANDOVER.md
├── AGENTS.md
├── CLAUDE.md → AGENTS.md
├── README.md
├── tasks.md
├── history.md
├── .gitignore
└── .gitattributes
```

## Cross-references

- [HANDOVER.md](HANDOVER.md)
- [PROJECT.md](PROJECT.md)
- [README.md](README.md)
