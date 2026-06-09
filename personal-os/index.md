# Documentation index — vs-code-personal-os

## Top-level docs (start here)

| Doc | Purpose |
|---|---|
| [README.md](README.md) | User-facing intro + v0.1 install + invoke quickstart |
| [HANDOVER.md](HANDOVER.md) | **First read for new sessions.** Founding-conversation context |
| [PROJECT.md](PROJECT.md) | Architecture map — components, integration, dependencies, entry points |
| [AGENTS.md](AGENTS.md) | Developer guidance (R1-R12) — Windows hardening, Python conventions, commit rules |
| [tasks.md](tasks.md) | Phased backlog (Phase 0 ✅ → Phase 1 ✅ → Phase 2 next) |
| [session_control.md](session_control.md) | Active session tracker |
| [history.md](history.md) | Repo history |
| [remote_claude.md](remote_claude.md) | Cross-machine handover bridge (linux-dev04 ⇄ windows-laptop via git) |
| [cross-repo-review.md](cross-repo-review.md) | Cross-repo pollination queue (personal-os ⇄ vs-code-foundry, per AGENTS.md R12) |

## Spec + decision records

| Doc | Purpose |
|---|---|
| [docs/kit-functional-spec.md](docs/kit-functional-spec.md) | **AUTHORITATIVE v0.1 contract** — what KIT does, MCP tools, state, protocols |
| [docs/kit-deliberation-2026-05-12.md](docs/kit-deliberation-2026-05-12.md) | Cross-CLI ratification record (Claude + Codex + Gemini verdicts) |
| [docs/design.md](docs/design.md) | Founding-discussion history (2026-05-11) — superseded as decision record by the spec, kept for rationale |
| [docs/conventions.md](docs/conventions.md) | Coding conventions deep-dive — Windows hardening, Python style, persona conventions |
| [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md) | Dev loop — clone, branch, test, commit, PR |
| [progress/contract-map.yaml](progress/contract-map.yaml) | Frozen signed component contract map (revision 1, HMAC-signed) |
| [progress/contract-map.yaml.sig](progress/contract-map.yaml.sig) | HMAC signature payload |

## Wiki

| Path | Purpose |
|---|---|
| [.wiki/WIKI.md](.wiki/WIKI.md) | Local knowledge base (starter — to be expanded as project matures) |
| [.wiki/index.md](.wiki/index.md) | Wiki index |

## Personas

| Path | Purpose |
|---|---|
| [agents/kit.agent.md](agents/kit.agent.md) | `@kit` master persona body (v0.1 — 14 tools, locked decisions) |

## Implementation (v0.1, shipped 2026-05-12)

| Path | Purpose |
|---|---|
| `personal-os-server/personal_os_server.py` | JSON-RPC 2.0 stdio MCP server |
| `personal-os-server/db.py` / `events.py` / `state.py` / `brief.py` | Storage + state + renderer |
| `personal-os-server/tools/` | 14 MCP tool implementations |
| `personal-os-server/smoke_runner.py` | End-to-end smoke runner (~0.15s) |
| `personal-os-server/tests/test_personal_os_server.py` | 42 stdlib unittest cases |
| `installer/install-personal-os.py` / `verify-personal-os-setup.py` | Cross-platform installer + verifier |
| `templates/` | Workspace assets (mcp.json, tasks.json, settings.json, copilot-instructions.md, persona, bundle templates) |

## See also

- Sibling repo: `/path/to/vs-code-foundry/` (locally), `joogy06/vs-code-foundry` (private GitHub)
- This repo on GitHub: `joogy06/vs-code-personal-os` (private, pushed 2026-05-11)
- Sibling doc index: `/path/to/vs-code-foundry/index.md`
