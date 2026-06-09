> **HISTORICAL** — superseded by root [/AGENTS.md](../AGENTS.md) (R1-R13) after the 2026-05-18 merge into vs-code-foundry. This file is the v0.1 personal-os rule record.

# AGENTS.md — vs-code-personal-os developer guidance

> Canonical cross-tool dev guidance for this repo. Read by Claude Code (via `CLAUDE.md` symlink), GitHub Copilot CLI (natively reads `AGENTS.md`), Codex CLI (natively reads `AGENTS.md`), Gemini CLI (via `GEMINI.md @AGENTS.md` import if you set one up). When working on vs-code-personal-os, follow this file.
>
> Many rules here are **inherited from vs-code-foundry** (sibling project). Where a rule differs or extends, it's marked **[personal-os-specific]**.

## What this project does

vs-code-personal-os is a **personal command-desk agent layer** for VS Code + GitHub Copilot. Universal altitude — task tracking across all your projects, scheduling, day planning, coaching for IT developer/manager workflows. Sits **above** vs-code-foundry; can run standalone or call foundry's MCP tools for coding consultancy.

This repo is **deliberately separate** from vs-code-foundry. Personal-os does NOT modify foundry's state. It MAY read foundry's `tasks.db` for cross-workspace task visibility (read-only).

## Build / test / lint (Phase 1+)

```bash
# Run the test suite (planned — personal-os-server unit tests)
cd personal-os-server
python3 -m unittest tests.test_personal_os_server -v

# Validate JSON files
python3 -c "import json; json.load(open('templates/.vscode/mcp.json'))"

# Validate Python syntax across all files
python3 -c "import ast, glob; [ast.parse(open(f).read()) for f in glob.glob('personal-os-server/**/*.py', recursive=True) + glob.glob('installer/*.py')]"

# Smoke-test the installer locally (isolated prefix)
python3 installer/install-personal-os.py --yes --prefix /tmp/personal-os-test-$(date +%s) --skip-smoke
```

There is no lint config (Python stdlib-only, hand-formatted). If you add `ruff` or `black`, document it here.

## CRITICAL RULES (read first)

### R1 — Windows installer hardening (NEVER violate)

**Inherited verbatim from foundry.** The `.cmd` and `.ps1` files target enterprise-hardened Windows 11 Pro machines. These constraints apply to ANY future installer or helper script in this repo:

| Rule | Why |
|---|---|
| **NO `-ExecutionPolicy Bypass`** | Hardened machines disable bypass at GPO level |
| **NO dot-source (`.`)** | Runs in caller scope; often blocked by AppLocker / CLM |
| **NO `-Command` (`-c`)** | `-File` is safer; `-Command` allows arbitrary script-block injection |
| **`-NoProfile`** | `$PROFILE` not loaded — reproducible, immune to profile hijacking |
| **`-NonInteractive`** | PowerShell `Read-Host` disabled; Python stdin still works |
| **`-File` only for `.ps1`** | The `.cmd` invokes `.ps1` via `-File`; `.ps1` invokes Python via `&`. Never any other shape. |
| **CRLF on Windows scripts** | `.gitattributes` enforces; `.cmd`/`.bat`/`.ps1` are `text eol=crlf`; `.sh`/`.py`/`.md` are `text eol=lf` |
| **PowerShell 7+ preferred, 5.1 fallback** | `pwsh.exe` first, `powershell.exe` second |
| **Zone Identifier detection** | If `.ps1` has `:Zone.Identifier` ADS, print 3-option remediation |
| **Cross-platform Python detection** | Try `python`, `python3`, `py` in that order |
| **No `.ps1` >200 lines without modules** | Thin wrappers; complex logic stays in Python |

### R2 — Personal-os NEVER touches foundry's state writes [personal-os-specific]

| Aspect | Constraint |
|---|---|
| Install location | `~/.vs-code-personal-os/` ONLY. Never `~/.vs-code-foundry/`. Never `~/.claude/`. |
| Foundry state reads | Allowed — but READ-ONLY. Personal-os may open foundry's `~/.vs-code-foundry/tasks.db` for cross-workspace task visibility. Never write. Never lock for write. Use `sqlite3.connect('file:...?mode=ro', uri=True)` to enforce. |
| Foundry tools | May invoke via MCP (e.g., `foundry_codex` for consultancy) when both servers are registered in the workspace's `.vscode/mcp.json`. |
| Claude bridge | If/when implemented, `personal_os_claude` is OFF by default (same defense-in-depth pattern as foundry's `foundry_claude`). |

### R3 — MCP spec conformance (when Phase 1 starts)

- `protocolVersion`: `"2025-11-25"`
- Declare BOTH `tools.tasks: true` AND top-level `tasks: {}` in `initialize` response (foundry's M3 fix)
- Long-running tools return Task handles, never block
- Streaming progress via the MCP Tasks primitive
- `readOnlyHint: true` annotation on read-only tools

### R4 — Tool count budget [personal-os-specific]

VS Code Copilot caps tools per chat request at **128**. Foundry uses ~15-16. Personal-os should target **≤ 15 tools** so both can coexist comfortably (combined ≤ 30, leaving headroom for other MCP servers a user might install).

### R5 — Cross-platform Python in mcp.json

**Inherited from foundry.** The workspace `.vscode/mcp.json` deployed by the installer **MUST** use `sys.executable` (the absolute Python path), NOT the string `"python3"`. Windows users don't have `python3` on PATH by default. The `_customize_mcp_template()` helper in the foundry installer is the reference implementation — port it.

### R6 — Commit conventions

**Inherited from foundry, verbatim:**

- **NO `Co-Authored-By: Claude`** (or any AI attribution) lines in commit messages
- **NO `--no-verify`** to bypass git hooks unless the user explicitly asks
- **NO direct push to `main`** in a multi-author setup (currently single-author; safe but use PRs when you scale)
- Subject lines under ~80 chars; body wraps at ~72
- For changes to `personal-os-server/` files, run the test suite before commit (once tests exist)

### R7 — Tests must pass (Phase 1+)

- Stdlib `unittest` only — do NOT introduce `pytest` or other test framework deps
- New functionality requires a new test class or test method
- Run before any commit that touches `personal-os-server/` or `installer/install-personal-os.py`

### R8 — Python conventions

**Inherited from foundry, verbatim:**

- Python 3.10+ (uses `|` union types, `dict[str, Any]` style)
- **STDLIB ONLY** — no `requirements.txt`, no `pyproject.toml` dependencies, no `pip install` step in the installer
- Type hints on public function signatures (interior helpers optional)
- Docstrings on classes + public functions, one-line on private helpers
- 4-space indent, ~100 char line limit (rough)
- Strings: prefer double quotes; use single quotes for nested
- Errors: explicit exception types, not bare `except:`

### R9 — Persona body conventions

**Inherited from foundry, verbatim:**

- Frontmatter `model:` uses display-name strings: `'Claude Opus 4.6 (anthropic)'`, NOT IDs
- `tools:` lists are explicit (no wildcards unless intentional). `personal-os/*` is fine for personal-os-server tools, `foundry/*` for foundry-server tools when both are registered.
- `agents:` declares the subagent allowlist. `@kit`'s body declares `bob` / `forge` / `alf` / `pa` for delegation.
- `handoffs:` provides clickable buttons (matches foundry pattern)
- Body uses `@name` references for other personas

### R10 — Documentation

**Inherited from foundry, verbatim:**

- Top-level files (PROJECT.md, AGENTS.md, README.md, INSTALL.md, history.md, tasks.md) must NOT exceed ~400 lines each
- Detail goes to `docs/`
- `docs/` files can be long
- Markdown style: ATX headers (`#`), fenced code blocks, tables, no horizontal rules except section breaks

### R11 — Anti-over-engineering [personal-os-specific]

The user has **explicitly asked for the simple version** of this project. The following are **out of scope** unless the user explicitly asks:

| Out of scope (do NOT add) | Why |
|---|---|
| Background daemons / services | Over-engineered; needs elevation or AppLocker exceptions on hardened Win 11 |
| Windows Task Scheduler integration (`schtasks`) | Locked down in enterprise GPO |
| Cron / launchd / systemd timers | Same — out of user's policy reach on the target machine |
| File watchers (`watchdog`, `inotify`, etc.) | Stdlib has no portable watcher; not worth a pip dep |
| Always-on processes outside VS Code | The runtime model is: VS Code is open during work hours; scheduling happens inside the session |
| WebSocket / SSE servers | Over-complicated; stdio MCP is fine |
| Heavy state synchronization (CRDTs, vector clocks) | Single user, single machine; SQLite + `BEGIN IMMEDIATE` is sufficient |

If a future requirement seems to need one of these, push back and ask the user before building.

### R12 — Cross-repo coordination with foundry [personal-os-specific]

This repo has a **sibling**: vs-code-foundry. They share concepts (forge / bob / alf / pa / desk cascade, MCP server patterns, Windows hardening). Improvements often apply both ways.

**Whenever you add a new persona, MCP tool, installer feature, or cross-CLI pattern, consider whether it should be backported to foundry** — and vice versa. Track in `cross-repo-review.md` (to be created when first cross-pollination opportunity arises).

## Repo layout

```
.
├── README.md                    ← user-facing intro
├── HANDOVER.md                  ← entry point for new sessions
├── PROJECT.md                   ← architecture map
├── AGENTS.md                    ← this file
├── CLAUDE.md → AGENTS.md        ← symlink (Claude Code reads CLAUDE.md natively)
├── history.md                   ← repo history
├── tasks.md                     ← phased backlog
├── session_control.md           ← active session tracker
├── index.md                     ← doc index
├── LICENSE                      ← MIT
├── .gitattributes               ← line-ending normalization (LF for code, CRLF for .cmd/.ps1)
├── .gitignore
├── docs/
│   ├── design.md                ← founding design discussion + decisions
│   ├── conventions.md           ← coding conventions deep-dive
│   └── CONTRIBUTING.md          ← dev loop
├── agents/                       ← persona definitions
│   └── kit.agent.md             ← `@kit` master persona (v0.1 shipped 2026-05-12)
├── .wiki/                       ← local markdown wiki
│   ├── WIKI.md
│   └── index.md
├── personal-os-server/          ← Python MCP server (v0.1 shipped) + tests + smoke runner
├── installer/                   ← cross-platform Python installer (v0.1) + Win hardening (Phase 2)
├── templates/                   ← workspace assets (v0.1)
├── progress/                    ← signed contract map (revision 1, HMAC-signed)
├── .forge/                      ← forge session material (session-id + session.key 0600)
├── bridges/                     ← (Phase 4+) Confluence + Jira REST adapters
└── plugin/                      ← (Phase 5+) optional VSIX
```

## Branches + repos

| Repo | Visibility | Purpose |
|---|---|---|
| `joogy06/vs-code-personal-os` | PRIVATE | This repo (pushed 2026-05-11) |
| `joogy06/vs-code-foundry` | PRIVATE | Sibling — coding agent layer |

Branch policy: `main` only for v0.x. Feature branches when scope warrants; PR back to main.

> Pushed to private GitHub on 2026-05-11 as `joogy06/vs-code-personal-os`. Single-author; use PRs when scaling to multi-author.

## When you start a Claude Code / Copilot / Codex session in this repo

1. **[`docs/kit-functional-spec.md`](docs/kit-functional-spec.md)** — authoritative v0.1 contract (READ FIRST after KIT shipped)
2. **`PROJECT.md`** — architecture
3. **`tasks.md`** — current backlog (Phase 2 is next)
4. **`session_control.md`** — active session tracker
5. **`history.md`** — what's happened
6. **`HANDOVER.md`** — founding-conversation history (for context on early decisions)
7. **`docs/kit-deliberation-2026-05-12.md`** — cross-CLI ratification record

## Cross-references

- [HANDOVER.md](HANDOVER.md) — context entry point
- [PROJECT.md](PROJECT.md) — components + integration map
- [docs/conventions.md](docs/conventions.md) — full Windows hardening + Python conventions + commit rules
- [docs/design.md](docs/design.md) — design discussion
- [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md) — dev loop
- [history.md](history.md) — repo history
- [tasks.md](tasks.md) — backlog
- Sibling repo: `/path/to/vs-code-foundry/` (locally); private GitHub: `joogy06/vs-code-foundry`
