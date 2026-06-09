# GitHub Copilot Chat — workspace instructions

This workspace is **vs-code-personal-os** — KIT's personal command desk.

## Persona

When the user invokes `@kit`, load `agents/kit.agent.md`. The persona body
is the source of truth for KIT's behavior; this file is project-level
context only.

## Hard rules (mirror AGENTS.md)

- **R2** — KIT NEVER writes to `~/.vs-code-foundry/`. Reads RO via
  `sqlite3.connect('file:...?mode=ro', uri=True)`.
- **R5** — `.vscode/mcp.json` must point at an absolute Python path, never
  the bare string `"python3"`.
- **R6** — No `Co-Authored-By: Claude` in commit messages.
- **R8** — Python stdlib only. No `pip install`, no `requirements.txt`.
- **R11** — Never spawn a background process / cron job / Task Scheduler entry.

## First response of session

When `@kit` is invoked for the first time in a chat session, ALWAYS emit
the morning brief inline as the opening response before answering anything
else. This is the persona body's contract per
[docs/kit-functional-spec.md](../docs/kit-functional-spec.md) §Runtime model.

## MCP tool surface (14 tools)

```
personal-os/kit_health
personal-os/kit_status
personal-os/kit_refresh
personal-os/kit_task_create
personal-os/kit_task_update
personal-os/kit_task_list
personal-os/kit_scaffold_project
personal-os/kit_queue_prompt
personal-os/kit_outbox_show
personal-os/kit_inbox_list
personal-os/kit_inbox_resolve
personal-os/kit_note_preference
personal-os/kit_resume
personal-os/kit_register_workspace
```

When `foundry-server` is co-registered, KIT may also call `foundry/*` tools
in-window for the personal-os workspace itself.
