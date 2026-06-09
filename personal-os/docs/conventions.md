# Coding Conventions — vs-code-personal-os

Most conventions are **inherited from vs-code-foundry** (sibling project). This doc captures both inherited rules and personal-os-specific extensions.

## Python conventions

**Inherited from foundry R8, verbatim:**

- **Python 3.10+** — use `|` union types, `dict[str, Any]` style
- **Stdlib only** — NO `requirements.txt`, NO `pyproject.toml` deps, NO `pip install` in installer
- **Type hints** on public function signatures (interior helpers optional)
- **Docstrings** on classes + public functions (one-line on private helpers)
- **4-space indent**, ~100 char line limit (rough; not enforced)
- **Strings**: prefer double quotes; single quotes for nested
- **Errors**: explicit exception types, never bare `except:`

### Stdlib choices

| Need | Stdlib choice |
|---|---|
| HTTP client | `urllib.request` + `urllib.error` (NOT `requests`) |
| JSON | `json` |
| SQLite | `sqlite3` (use `BEGIN IMMEDIATE` for write transactions, WAL mode in PRAGMA) |
| Process spawning | `subprocess` (with `text=True`, explicit `cwd=`, never `shell=True` on untrusted input) |
| Scheduling timestamps | `datetime.datetime.now(timezone.utc).isoformat()` — UTC ISO 8601 everywhere |
| File watching | NOT supported in stdlib; **don't use file watchers** (R11) |
| Async | `asyncio` for the MCP server; `threading` for background jobs (mirroring foundry-server) |
| Encryption / secrets | `cryptography` is a pip dep — instead, file permissions (`chmod 600`) and OS-level user isolation. Do not roll your own crypto. |

### Imports

```python
# Standard library first, alphabetized
import json
import sqlite3
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

# (No third-party imports — stdlib only)

# Local imports last
from .jobs import JobRegistry
from .skills import SkillRegistry
```

## Windows hardening (R1 — inherited from foundry)

When (and if) we ship a `.cmd`/`.ps1` installer:

### `.cmd` wrapper rules

```cmd
@echo off
setlocal enabledelayedexpansion

REM Prefer PowerShell 7+, fall back to 5.1
where pwsh.exe >nul 2>&1
if %errorlevel%==0 (
    set "PS=pwsh.exe"
) else (
    set "PS=powershell.exe"
)

REM ONLY -NoProfile -NonInteractive -File. NEVER -ExecutionPolicy Bypass.
"%PS%" -NoProfile -NonInteractive -File "%~dp0install-personal-os.ps1" %*
```

**NEVER**:
- `-ExecutionPolicy Bypass` (GPO will block it)
- `-Command` (allows arbitrary script-block injection)
- Dot-sourcing (`. .\script.ps1`)
- Implicit `-File` with positional args

**ALWAYS escape `(` and `)` inside `echo` lines that live inside `if (...)` blocks.** Unescaped `)` will close the enclosing `if` block early, producing `or was unexpected at this time` before PowerShell ever runs.

```cmd
REM BAD — the ) inside the echo closes the if-block early
if not defined PS_EXE (
    echo Install PowerShell 5.1 (built into Windows 10/11) or PowerShell 7+
    exit /b 2
)

REM GOOD — escape with ^( and ^)
if not defined PS_EXE (
    echo Install PowerShell 5.1 ^(built into Windows 10/11^) or PowerShell 7+
    exit /b 2
)
```

(Inbound from `vs-code-foundry` 2026-05-13 — see `cross-repo-review.md`.)

### `.ps1` body rules

```powershell
#Requires -Version 5.1

# Top of file: $ErrorActionPreference and strict mode
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

# Detect Python via call operator (NOT Start-Process, NOT Invoke-Expression)
$python = $null
foreach ($candidate in @('python', 'python3', 'py')) {
    $cmd = Get-Command $candidate -ErrorAction SilentlyContinue
    if ($cmd) { $python = $cmd.Source; break }
}
if (-not $python) { throw "Python 3.10+ required but not found on PATH." }

# Invoke Python via & operator (NEVER iex, NEVER Invoke-Expression)
& $python "$PSScriptRoot\install-personal-os.py" @args
exit $LASTEXITCODE
```

**NEVER**:
- `Invoke-Expression` (`iex`)
- `Add-Type` with arbitrary source (works on most systems but creeps toward CLM violation)
- `Read-Host` (won't work with `-NonInteractive`)
- Writing to `HKLM` (admin-only)
- **`Split-Path -LiteralPath $PSCommandPath -Parent`** — throws `Parameter set cannot be resolved using the specified named parameters` on **PowerShell 7.6.x** (`-LiteralPath` and `-Parent` collide in this version). Use the **`$PSScriptRoot` auto-variable** instead (works on 5.1 + every 7.x release):
  ```powershell
  # BAD on PowerShell 7.6.x
  $ScriptDir = Split-Path -LiteralPath $PSCommandPath -Parent
  $PyInstaller = Join-Path -Path $ScriptDir -ChildPath 'install-personal-os.py'

  # GOOD — no cmdlet call needed
  $PyInstaller = Join-Path -Path $PSScriptRoot -ChildPath 'install-personal-os.py'
  ```
  (Inbound from `vs-code-foundry` 2026-05-13 — see `cross-repo-review.md`.)

### Startup-folder shortcut creation

```powershell
# Inside install-personal-os.ps1 — runs under -NoProfile -NonInteractive -File
$startup = [Environment]::GetFolderPath('Startup')
$lnkPath = Join-Path $startup 'personal-os.lnk'

# Uses COM, not script execution — passes hardened policy
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($lnkPath)
$shortcut.TargetPath  = (Get-Command code.exe).Source
$shortcut.Arguments   = "`"$env:USERPROFILE\personal-os-workspace`""
$shortcut.WorkingDirectory = $env:USERPROFILE
$shortcut.WindowStyle = 4   # Normal
$shortcut.Description = "VS Code Foundry — Personal OS workspace"
$shortcut.Save()
```

### Line endings

Per `.gitattributes`:
- `.cmd`, `.bat`, `.ps1` → CRLF (`text eol=crlf`)
- `.sh`, `.py`, `.md`, `.json`, `.yaml` → LF (`text eol=lf`)
- Everything else → `auto`

## Commit conventions (R6 — inherited from foundry)

- **NO `Co-Authored-By: Claude`** or any AI attribution
- **NO `--no-verify`** unless user explicitly asks
- **NO direct push to `main`** in multi-author setup (currently single-author; safe but use PRs when you scale)
- **Subject lines** under ~80 chars
- **Body** wraps at ~72 chars

### Subject prefix conventions

- `Add` — wholly new feature/file/component
- `Update` — enhancement to existing feature
- `Fix` — bug fix
- `Refactor` — restructure without behavior change
- `Docs` — documentation only
- `Test` — test-only changes
- `Chore` — dependency bumps, build config, no feature change

Examples:
```
Add @kit persona body (v0.1 — replaces the @desk provisional name)
Update PROJECT.md with state directory decision
Fix Windows Startup-folder shortcut target path quoting
Docs: clarify R11 anti-over-engineering rule scope
```

## Persona conventions (R9 — inherited from foundry)

Each `agents/<name>.agent.md` is a complete persona definition:

- Frontmatter `model:` uses **display-name strings**: `'Claude Opus 4.6 (anthropic)'`, NOT IDs like `'claude-opus-4-6'`. Display names portable across VS Code, Copilot CLI, JetBrains.
- `tools:` lists are **explicit** (no wildcards unless intentional). Namespaces:
  - `personal-os/*` for personal-os-server tools
  - `foundry/*` for foundry-server tools (when both servers are registered)
  - Native: `search/codebase`, `search/usages`, `readfile`, `edit/applyPatch`, `execute/runInTerminal`, `web/fetch`
- `agents:` declares the subagent allowlist (e.g., `@kit` declares `bob` / `forge` / `alf` / `pa`).
- `handoffs:` provides clickable buttons — `label`, `agent`, `prompt`, `send: false` (user reviews before send).
- Body uses `@name` references for other personas (e.g., `@kit`, `@bob`).
- Body uses `runSubagent` and `personal_<tool>` / `foundry_<tool>` syntax for orchestration calls.
- HARD rules in personas should match this AGENTS.md (e.g., no Co-Authored-By).

## State files (R2 — personal-os-specific)

| File | Owner | Read by | Write by |
|---|---|---|---|
| `~/.vs-code-personal-os/kit.db` | personal-os (KIT) | personal-os | personal-os only |
| `~/.vs-code-personal-os/events.jsonl` | personal-os (KIT) | personal-os | personal-os only (append-only) |
| `~/.vs-code-personal-os/state/last-session.json` | personal-os (KIT) | personal-os | personal-os only (atomic rewrite) |
| `~/.vs-code-personal-os/outbox/<ws>/*.json` | personal-os (KIT) writes; target workspace's `@pa` reads (Phase 3) | personal-os, foundry workspaces | personal-os only |
| `~/.vs-code-personal-os/inbox/<ws>/*.json` | foundry workspaces write (Phase 3); KIT reads | personal-os, foundry workspaces | foundry workspaces only |
| `~/.vs-code-personal-os/inbox/<ws>/*.json` | foundry workspaces (write) | personal-os (read+consume) | foundry workspaces |
| `~/.vs-code-personal-os/outbox/<ws>/*.json` | personal-os (write) | foundry workspaces (read+consume) | personal-os |
| `~/.vs-code-foundry/tasks.db` | foundry | foundry, personal-os (READ-ONLY, `mode=ro` URI) | foundry only |
| `~/.vs-code-foundry/actions.jsonl` | foundry | foundry, personal-os (optional) | foundry only |

**Personal-os MUST NEVER write to foundry's state.** Use `sqlite3.connect("file:" + path + "?mode=ro", uri=True)` to enforce.

## Anti-over-engineering (R11 — personal-os-specific)

Repeating verbatim from `AGENTS.md` R11 because it's important:

| Out of scope (do NOT add) | Why |
|---|---|
| Background daemons / services | Over-engineered; needs elevation or AppLocker exceptions |
| Windows Task Scheduler integration | Locked down in user's enterprise GPO |
| Cron / launchd / systemd timers | Out of policy reach on the target machine |
| File watchers | Stdlib has no portable watcher; not worth a pip dep |
| Always-on processes outside VS Code | Runtime model: VS Code open during work hours |
| WebSocket / SSE servers | Over-complicated; stdio MCP is fine |
| Heavy state sync (CRDTs, vector clocks) | Single user, single machine; SQLite WAL is sufficient |

If a requirement seems to need one of these, **push back** and ask the user.

## Documentation conventions (R10 — inherited from foundry)

- Top-level files (PROJECT.md, AGENTS.md, README.md, INSTALL.md, history.md, tasks.md) must NOT exceed **~400 lines** each.
- Detail goes to `docs/`.
- `docs/` files can be long.
- Markdown style: ATX headers (`#`), fenced code blocks, tables for tabular data, no horizontal rules except section breaks.
- Avoid emoji unless the user requests them (default: no).

## See also

- [AGENTS.md](../AGENTS.md) — R1-R12 rules (the authoritative source)
- [docs/design.md](design.md) — architecture decisions
- [docs/CONTRIBUTING.md](CONTRIBUTING.md) — dev loop
- Sibling: [vs-code-foundry/docs/conventions.md](../../vs-code-foundry/docs/conventions.md)
