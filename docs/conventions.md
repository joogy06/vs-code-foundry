# Coding conventions

All rules in here are enforceable: anyone (Claude, Copilot, human) editing this repo must follow them. Several of these are non-negotiable for enterprise compatibility — see the Windows section first.

> **Rule of thumb:** if it's listed here as a HARD-RULE, the build is broken if you violate it. If it's listed as a convention, deviation is fine when you can justify it in the commit message.

> **Note on `personal-os/docs/conventions.md`:** the personal-os subsystem (subtree-merged in v0.3.0) carries a legacy `personal-os/docs/conventions.md` from its v0.1 history. **This file supersedes it** for everything except v0.1-historical context. When a rule appears in both, this file wins.

## 1. Windows installer hardening (HARD-RULES — enterprise compatibility)

The `.cmd` and `.ps1` files in `installer/` are designed for **enterprise-hardened Windows** machines: AppLocker enforced, Constrained Language Mode common, `-ExecutionPolicy Bypass` blocked at GPO level, code-signing required for many tools. The constraints below are not optional.

### 1.1 PowerShell invocation rules

| Rule | Why | How to comply |
|---|---|---|
| **NO `-ExecutionPolicy Bypass`** | Hardened machines disable bypass at GPO. Using it FAILS and also signals disrespect for the policy. | Invoke `powershell.exe` / `pwsh.exe` without an `-ExecutionPolicy` flag entirely. The user's policy applies. |
| **NO dot-source (`. <script>`)** | Dot-source runs the script in the caller's scope, leaks variables/functions, and is commonly blocked by AppLocker + Constrained Language Mode. Also confuses script signing requirements. | Use the call operator `&` for invocation (`& $python.Source @args`). Use `-File` for `.ps1` invocation from CMD. NEVER `. .\script.ps1`. |
| **NO `-Command` / `-c`** | `-Command` passes an inline script block. Quoting accidents allow script injection. | Use `-File` exclusively. |
| **`-NoProfile`** | `$PROFILE` not loaded — reproducible runs, immune to profile-based hijacking. | All `.ps1` invocations from `.cmd` pass `-NoProfile`. |
| **`-NonInteractive`** | PowerShell's `Read-Host` disabled — prevents the script from hanging on a hidden prompt. Python's stdin still works at a different layer (foundry-server prompts the user via Python's `input()`, which is fine). | All `.ps1` invocations from `.cmd` pass `-NonInteractive`. |
| **`-File` only** | The `.cmd` invokes the `.ps1` only via `-File`. The `.ps1` invokes Python only via the call operator `&`. No other invocation shape allowed. | See [`installer/install-foundry.cmd`](../installer/install-foundry.cmd) for the canonical pattern. |
| **Prefer pwsh.exe (7+), fall back to powershell.exe (5.1)** | pwsh.exe is faster, better-supported, and the future. Windows 10/11 always has powershell.exe 5.1; pwsh may or may not be present. | `.cmd` tries `where pwsh.exe`, falls back to `where powershell.exe`. |
| **`#Requires -Version 5.1` in every `.ps1`** | Documents minimum PowerShell version, gives a clear error on older shells. | Add `#Requires -Version 5.1` as the FIRST line of every `.ps1`. |
| **CmdletBinding + named parameters** | Avoids positional-argument ambiguity. Makes scripts self-documenting via `Get-Help`. | Every `.ps1` declares `[CmdletBinding()] param(...)` with explicit `[string]`, `[switch]` types. |
| **`$ErrorActionPreference = 'Stop'`** | Treats errors as fatal — no silent failures. | First line of script body after `param()`. |
| **Use `Test-Path -LiteralPath`** | Avoids globbing surprises. | `Test-Path -LiteralPath $PSCommandPath -PathType Leaf`. |
| **Use `$PSScriptRoot` for the script directory** | Auto-variable, no cmdlet call. Avoids the PowerShell 7.6.x bug where `Split-Path -LiteralPath <path> -Parent` throws `Parameter set cannot be resolved`. | `Join-Path -Path $PSScriptRoot -ChildPath 'install-foundry.py'`. Never `Split-Path -LiteralPath ... -Parent`. |
| **Use `Join-Path -Path X -ChildPath Y`** | Avoids hardcoded slashes / backslashes. | Replaces string concatenation. |
| **Use `Get-Command` for binary lookup** | Cleaner than `where` / `which`. | Try `python` / `python3` / `py` in order via `Get-Command -ErrorAction SilentlyContinue`. |
| **No PowerShell scripts > 200 lines without modules** | Wrappers stay thin. Complex logic stays in Python. | If a `.ps1` grows past 200 lines, refactor logic into Python. |

### 1.2 CMD file rules

| Rule | Why | How to comply |
|---|---|---|
| **`@echo off` always** | Avoids polluting output with command echoes. | First line of every `.cmd`. |
| **`setlocal ENABLEEXTENSIONS`** | Local variable scope; clears on `endlocal`. | Second line. |
| **Quote all `set "VAR=value"`** | Prevents whitespace + special-char accidents. | Always use the quoted form. |
| **`%~dp0` for script directory** | Cross-platform safe. Trailing backslash included. | `set "SCRIPT_DIR=%~dp0"` is canonical. |
| **Detect missing tools with `where TOOL >NUL 2>&1`** | Silent probe; check `errorlevel`. | See `install-foundry.cmd` Find PowerShell section. |
| **Capture `%ERRORLEVEL%` BEFORE `endlocal`** | `endlocal` clears the local environment. Save the exit code first. | `set "EXIT_CODE=%ERRORLEVEL%"` then `endlocal & exit /b %EXIT_CODE%`. The `%EXIT_CODE%` is expanded BEFORE `endlocal` runs by the cmd parser. |
| **Don't use `goto :eof` blindly** | Subtle behavior with `setlocal` + `endlocal`. | Use explicit `exit /b` with code. |
| **Zone Identifier detection on failure** | Hardened machines may block downloaded `.ps1` files. Detect and provide remediation. | If `%ERRORLEVEL% != 0` AND `exist "%PS1_PATH%:Zone.Identifier"`, print 3-option remediation. |
| **Use `^|` to escape `|` in echo** | Otherwise cmd interprets pipe. | `echo Option 3: Get-ChildItem -Recurse ^| Unblock-File`. |
| **Escape `(` and `)` in echos inside `if (...)` blocks** | An unescaped `)` inside an `echo` closes the enclosing block early, producing `or was unexpected at this time`. | `echo Install PowerShell 5.1 ^(built into Windows 10/11^) or PowerShell 7+`. |

### 1.3 Line endings (`.gitattributes`)

The repo's `.gitattributes` enforces:

```
*.cmd  text eol=crlf
*.bat  text eol=crlf
*.ps1  text eol=crlf
*.sh   text eol=lf
*.py   text eol=lf
```

On Linux dev machines, git stores files as LF in the repo but converts to CRLF on Windows checkout. The warnings you see during commit are NORMAL — they confirm `.gitattributes` is working:

```
warning: in the working copy of 'installer/install-foundry.cmd', LF will be replaced by CRLF the next time Git touches it
```

### 1.4 What happens when a Windows user runs `install-foundry.cmd`

```
1. User: install-foundry.cmd
2. cmd.exe parses the .cmd file, runs setlocal, sets SCRIPT_DIR, looks for ps1
3. cmd.exe finds pwsh.exe (or powershell.exe) via `where`
4. cmd.exe invokes:  pwsh.exe -NoProfile -NonInteractive -File install-foundry.ps1 <args>
5. PowerShell starts.
   - Its ExecutionPolicy is whatever GPO/user policy says (e.g., RemoteSigned).
   - If install-foundry.ps1 has no Zone Identifier ADS (git clone produces local-zone files),
     PowerShell loads + runs it under RemoteSigned.
   - If the ps1 was downloaded as .zip and extracted, it has a Zone Identifier.
     PowerShell blocks under RemoteSigned. The cmd detects this AFTER the fail and
     prints the 3-option remediation.
6. ps1 reads its params, finds Python (python / python3 / py via Get-Command).
7. ps1 invokes:  & $python.Source install-foundry.py <args>
8. Python runs the cross-platform installer (sys.executable substitution into mcp.json,
   workspace template deployment, etc.).
9. Python exits with code N. ps1 returns N. cmd returns N to the user.
```

### 1.5 No path manipulation tricks

- No `${env:X}` or `%X%` in committed config files where it can't be resolved by all consumers
- No `~` shell expansion in committed files (Windows doesn't expand it)
- Absolute paths get written by the installer using `sys.executable` and `foundry_home` at install time — see `_customize_mcp_template()` in `install-foundry.py`

## 2. Python conventions

### 2.1 Standard library ONLY

vs-code-foundry is committed to **zero pip dependencies**. The installer must not run `pip install`. The server must not `import` anything outside the standard library.

| Allowed | NOT allowed |
|---|---|
| `json`, `sqlite3`, `subprocess`, `threading`, `pathlib`, `urllib`, etc. | `requests`, `pytest`, `numpy`, anything from PyPI |
| Standard `unittest` for tests | `pytest`, `nose`, `behave` |
| `argparse` for CLI parsing | `click`, `typer`, `fire` |

This constraint is load-bearing for the installer smoke test (no install delay), for Windows compatibility (no compile chains for native deps), and for security (smaller supply-chain surface). If you find yourself wanting a pip dep, propose an alternative using stdlib first.

### 2.2 Python version

- Minimum: Python 3.10 (uses `|` union types, `dict[str, Any]` style, `match` statements where natural)
- Tested against: 3.10, 3.11, 3.12
- Avoid: 3.12-only features like type-parameter syntax (`def f[T](...)`) until 3.10 EOL

### 2.3 Style

- 4-space indent
- ~100 char line limit (rough; not enforced by formatter)
- Strings: prefer double quotes; single quotes for nested
- Type hints on public function signatures (helpers optional)
- Docstrings on classes + public functions
- Errors: explicit exception types, not bare `except:`
- Logging: stderr only (stdout is reserved for MCP JSON-RPC transport)

### 2.4 No async unless justified

foundry-server uses threads + subprocess for concurrency, not `asyncio`. This matches the pa-server reference implementation and avoids the async/sync interop complexity of mixing MCP's JSON-RPC with subprocess management. If you have a strong case for asyncio (e.g., a future HTTP transport), discuss in an issue first.

## 3. Custom Copilot persona body conventions

Each `agents/<name>.agent.md` is a complete persona definition. Conventions:

### 3.1 Frontmatter

```yaml
---
name: <lowercase-hyphenated>
description: <one-line, ≤1024 chars, ends with a period>
model:
  - 'Claude Opus 4.7 (anthropic)'   # display-name string, NOT 'claude-opus-4-7' ID
  - 'GPT-5.5 (openai)'              # explicit vendor in parens for clarity
  - 'Claude Sonnet 4.6 (anthropic)' # fallback chain
tools:
  - 'foundry/*'                      # MCP server wildcard
  - 'search/codebase'                # explicit Copilot built-in
  - 'edit/applyPatch'
agents: [forge, bob, alf, pa]        # subagent allowlist
handoffs:
  - label: '<button text>'
    agent: <name>
    prompt: '<auto-prompt>'
    send: false                       # user reviews before submit
argument-hint: '<task description>'
target: vscode                        # or omit for all targets
user-invocable: true
---
```

### 3.2 Body structure

1. **One-line title** (`# @<name> — <role>`)
2. **Purpose paragraph** — 2-3 sentences. What this persona does, what it does NOT do.
3. **Sections** in this order:
   - Input contract (what the persona accepts)
   - Protocol (the step-by-step it follows)
   - Tool inventory (which `foundry/*` tools it uses, when)
   - Subagent delegation (which other personas it spawns and why)
   - Hard rules (numbered; must include "no Co-Authored-By", "no --no-verify", "no push to main")
   - Anti-patterns (table)
   - See also

### 3.3 Length

- Aim for 100-200 lines body (excluding frontmatter)
- Each turn the persona is invoked, this body is injected into context — short and dense beats long and verbose

### 3.4 Cross-references to other personas

Use the `@name` syntax. Example: "Hand off to @bob via the handoff button."

### 3.5 Cross-references to foundry-server tools

Use `foundry_<tool>` syntax (matches the MCP tool name). Example: "Call `foundry_codex(prompt, kind='adversarial-review')` for parallel challenger output."

## 4. Commit message conventions

- **NO `Co-Authored-By: Claude`** (or any AI attribution) lines. Use a HEREDOC for multi-line messages.
- **NO `--no-verify`** to bypass git hooks unless the user explicitly asks.
- Subject line under ~80 chars; imperative mood ("Add Windows installer", not "Added Windows installer").
- Body wraps at ~72 chars.
- Reference issue numbers if applicable (no issue tracker yet — use plain prose).
- For multi-file commits: enumerate the major files affected in the body.

Example:

```
Windows installer (enterprise-hardened) + cross-platform Python path fix

Adds .cmd/.ps1 entry points designed for hardened enterprise Windows
machines where ExecutionPolicy bypass is forbidden and dot-sourcing
is unwelcome.

New files:
- installer/install-foundry.cmd (83 lines): Windows entry point. ...
- installer/install-foundry.ps1: rewritten with CmdletBinding ...
- .gitattributes (17 lines): line-ending normalization

Updated:
- installer/install-foundry.py: workspace .vscode/mcp.json is now
  CUSTOMIZED at install time — uses sys.executable for 'command' ...
```

## 5. Test conventions

### 5.1 Unit tests

- `foundry-server/tests/test_foundry_server.py` — 19 unit tests, 9 test classes
- Each test class targets one logical area (TestInitialize, TestToolList, TestFoundryHealth, TestTaskCRUD, ...)
- `setUp` creates isolated temp dirs (`tempfile.mkdtemp(prefix='foundry-test-')`); `tearDown` removes them
- Use `subprocess.Popen` with isolated `FOUNDRY_HOME` env var to run the server
- One assertion per test method (or closely-related cluster); keep tests focused

### 5.2 Running tests

```bash
cd foundry-server
python3 -m unittest tests.test_foundry_server -v
```

Should complete in ~4 seconds. If a test takes > 1 second, it's doing too much.

### 5.3 New functionality requires new tests

If you add a new tool to `foundry_server.py`, add at least one test case for it. If you add a new MCP capability, add an `initialize` round-trip test that asserts the capability is declared correctly.

### 5.4 Smoke tests vs unit tests

- **Unit tests** (`foundry-server/tests/`): run on every commit; ~4 sec
- **Smoke tests**: built into `install-foundry.py` and `verify-foundry-setup.{sh,ps1}`; run on every install
- **Manual E2E smoke** (not automated yet): clone the repo, install, open VS Code, `@foundry health`, try a real task

## 6. Documentation conventions

| File | Cap | Purpose |
|---|---|---|
| `README.md` | ~400 lines | User-facing intro. What it is, how to install, quick start. |
| `INSTALL.md` | ~400 lines | Full install walk-through. Platform-specific sections. Troubleshooting. |
| `PROJECT.md` | ~400 lines | Architecture map (auto-read by Claude Code session start). |
| `AGENTS.md` | ~400 lines | Canonical dev guidance (this file's sibling — different but related to). |
| `history.md` | uncapped | Session history. Tail-readable. |
| `tasks.md` | uncapped | Backlog. Can grow. |
| `docs/*.md` | uncapped | Deep dives. |
| `skills/vs-code-copilot-foundry/SKILL.md` | < 500 lines | Cross-tool portability rule. |
| `skills/vs-code-copilot-foundry/references/*.md` | uncapped | Detailed reference content. |

## 7. No Claude Code coupling

| Aspect | Rule |
|---|---|
| Reading `~/.claude/` | Only via the OPT-IN Claude bridge, only via the `claude` CLI subprocess, never via direct file access |
| Writing to `~/.claude/` | NEVER. Foundry installs to `~/.vs-code-foundry/`. |
| Importing from internal-rnd | NEVER. This is a separate repo. |
| Referencing internal-rnd paths in committed files | Avoid. Use generic `<workspace>` or `${workspaceFolder}` if a path is needed. The exception is `docs/design.md` and `research/2026-05-11/` which are historical records that mention the original internal-rnd R&D location — leave those as-is. |
| Dependency on Claude Code | None. Foundry works standalone. |

## 8. Repo separation

| Repo | Relationship |
|---|---|
| `internal-rnd-mirror` | SEPARATE. Private. Mirror of `/path/to/internal-rnd/`. Foundry was authored there but the canonical artifacts now live HERE. |
| `joogy06/agent-foundry` | SEPARATE. Public. Claude Code skills/agents published from internal-rnd-mirror. Belt-and-braces guards in `~/.claude/publish-config.json` prevent vs-code-foundry content from ever leaking here. |
| `joogy06/vs-code-foundry` (this) | Canonical. Private. The distributable. |

Do NOT push branches from this repo to internal-rnd-mirror or agent-foundry. Do NOT add `internal-rnd-mirror.git` or `joogy06/agent-foundry.git` as remotes here.

## See also

- [AGENTS.md](../AGENTS.md) — top-level summary of these rules
- [PROJECT.md](../PROJECT.md) — architecture map
- [docs/architecture.md](architecture.md) — internal architecture deep-dive
- [docs/CONTRIBUTING.md](CONTRIBUTING.md) — dev loop
- [installer/install-foundry.cmd](../installer/install-foundry.cmd) — canonical pattern reference
- [installer/install-foundry.ps1](../installer/install-foundry.ps1) — canonical pattern reference
