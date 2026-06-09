@echo off
REM ==========================================================================
REM install-foundry.cmd
REM Windows entry point for VS Code Foundry installer (v0.3.1+).
REM
REM Two-path install:
REM   PRIMARY:  install-foundry.cmd -> install-foundry.ps1 -> install-foundry.py
REM   FALLBACK: install-foundry.cmd -> install-foundry.py (direct, no PowerShell)
REM
REM The .cmd dispatcher tries the PowerShell wrapper first. If PowerShell is
REM unavailable OR the .ps1 is rejected by ExecutionPolicy / AppLocker / WDAC /
REM CLM / GPO / Zone.Identifier, the .ps1 never gets to write a sentinel file
REM in %TEMP% — and the .cmd detects that absence and falls back to invoking
REM the cross-platform Python installer directly with translated arguments.
REM
REM Detection strategy: the .cmd sets %FOUNDRY_PS1_SENTINEL% to a unique temp
REM path before launching the .ps1. The .ps1's first executable statement
REM touches that file. If after the PS1 invocation the file does NOT exist,
REM the script never started (policy block, missing engine, etc.) and the
REM fallback fires. If the file DOES exist, the PS1 ran; its exit code is
REM honored as-is (real install failures are not auto-retried — that would
REM double-run a genuine failure and confuse diagnostics).
REM
REM Pass -NoPowerShell to skip the PS1 path entirely (recommended for
REM enterprise environments known to block PowerShell scripts).
REM
REM Enterprise-hardened design (R1):
REM   - NO -ExecutionPolicy Bypass (respects machine/user policy)
REM   - NO dot-source (no scope leakage)
REM   - NO -Command (uses -File)
REM   - Skips $PROFILE via -NoProfile
REM   - Non-interactive via -NonInteractive (Python prompts via stdin directly)
REM   - Prefers PowerShell 7+ (pwsh.exe); falls back to Windows PowerShell 5.1
REM   - Falls back to direct Python if PowerShell is unavailable / blocked
REM   - Detects Zone.Identifier and prints remediation hint
REM
REM Usage:
REM   install-foundry.cmd
REM   install-foundry.cmd -Yes
REM   install-foundry.cmd -PrefixPath C:\foundry-home
REM   install-foundry.cmd -WorkspacePath C:\dev\myproject -Yes
REM   install-foundry.cmd -EnableClaudeBridge -Yes
REM   install-foundry.cmd -SkipSmoke -Yes
REM   install-foundry.cmd -NoPersonalOs           ^(skip personal-os subsystem^)
REM   install-foundry.cmd -MigrateLegacy          ^(opt-in auto-move^)
REM   install-foundry.cmd -AgentScope workspace   ^(commit personas to workspace^)
REM   install-foundry.cmd -NoWorkspaceAgents      ^(alias: -AgentScope global^)
REM   install-foundry.cmd -NoPowerShell -Yes      ^(skip PS path entirely^)
REM ==========================================================================

setlocal ENABLEEXTENSIONS ENABLEDELAYEDEXPANSION

set "SCRIPT_DIR=%~dp0"
set "PS1_PATH=%SCRIPT_DIR%install-foundry.ps1"
set "PY_PATH=%SCRIPT_DIR%install-foundry.py"

REM --- Sanity: Python installer must exist for either path ---------------
if not exist "%PY_PATH%" (
    echo ERROR: install-foundry.py not found at "%PY_PATH%"
    endlocal & exit /b 2
)

REM --- Detect Python (used by both primary and fallback) -----------------
REM Try python.exe -> python3.exe -> py.exe in that order. Windows
REM convention is `python` from python.org or Microsoft Store. `py` is
REM the Python launcher; `python3` is rare on Windows but sometimes set
REM as an alias on hardened machines.
set "PY_EXE="
where python.exe >NUL 2>&1
if not errorlevel 1 set "PY_EXE=python.exe"
if not defined PY_EXE (
    where python3.exe >NUL 2>&1
    if not errorlevel 1 set "PY_EXE=python3.exe"
)
if not defined PY_EXE (
    where py.exe >NUL 2>&1
    if not errorlevel 1 set "PY_EXE=py.exe"
)

REM --- Parse -NoPowerShell flag (case-insensitive substring scan) --------
set "ARGS_RAW=%*"
set "NO_PS=0"
echo " %ARGS_RAW% " | findstr /I /C:" -NoPowerShell " >NUL
if not errorlevel 1 set "NO_PS=1"

if "%NO_PS%"=="1" (
    echo INFO: -NoPowerShell specified; using direct Python invocation.
    goto :try_python_direct
)

REM --- Detect PowerShell. pwsh.exe (7+) preferred, powershell.exe (5.1) ok.
set "PS_EXE="
where pwsh.exe >NUL 2>&1
if not errorlevel 1 set "PS_EXE=pwsh.exe"
if not defined PS_EXE (
    where powershell.exe >NUL 2>&1
    if not errorlevel 1 set "PS_EXE=powershell.exe"
)

REM --- Branch: no PS but yes Python => auto-fallback with INFO log -------
if not defined PS_EXE (
    if defined PY_EXE (
        echo INFO: Neither pwsh.exe nor powershell.exe in PATH; using direct Python invocation.
        goto :try_python_direct
    )
    echo ERROR: Neither PowerShell nor Python found in PATH.
    echo Install PowerShell 5.1 ^(built into Windows 10/11^) or PowerShell 7+,
    echo OR install Python 3.10+ from python.org / Microsoft Store, then retry.
    endlocal & exit /b 2
)

REM --- Set up sentinel: PS1 will touch this file on first executable line.
REM Unique per-run; survives only if PS1 actually starts executing.
set "PS_SENTINEL=%TEMP%\foundry-ps1-started-%RANDOM%-%TIME:~6,5%.tmp"
REM Ensure clean slate (paranoid; %RANDOM% collisions are rare but possible).
if exist "%PS_SENTINEL%" del /Q "%PS_SENTINEL%" >NUL 2>&1
set "FOUNDRY_PS1_SENTINEL=%PS_SENTINEL%"

REM --- Primary path: invoke .ps1 via -File (R1-compliant) ----------------
"%PS_EXE%" -NoProfile -NonInteractive -File "%PS1_PATH%" %*
set "EXIT_CODE=%ERRORLEVEL%"

REM --- Sentinel check: did the PS1 actually start? -----------------------
if not exist "%PS_SENTINEL%" (
    echo.
    echo INFO: PowerShell wrapper did not start ^(no sentinel at %PS_SENTINEL%^).
    echo       Likely cause: ExecutionPolicy / AppLocker / WDAC / CLM / GPO block,
    echo       or PS engine startup failure. Falling back to direct Python.
    echo.
    REM Clear FOUNDRY_PS1_SENTINEL so direct-Python doesn't inherit it.
    set "FOUNDRY_PS1_SENTINEL="
    goto :try_python_direct
)

REM PS1 ran; clean up sentinel and honor its exit code.
del /Q "%PS_SENTINEL%" >NUL 2>&1
set "FOUNDRY_PS1_SENTINEL="

REM --- Zone.Identifier remediation hint on any non-zero exit -------------
if not "%EXIT_CODE%"=="0" (
    if exist "%PS1_PATH%:Zone.Identifier" (
        echo.
        echo ----------------------------------------------------------------
        echo NOTE: install-foundry.ps1 has a Zone.Identifier alternate data
        echo stream marking it as downloaded from the internet.
        echo PowerShell ExecutionPolicy on hardened machines may have blocked it.
        echo.
        echo Workarounds ^(pick one^):
        echo   1. Clone with git instead of downloading a zip:
        echo        git clone https://github.com/joogy06/vs-code-foundry.git
        echo   2. In Explorer: right-click install-foundry.ps1 -^> Properties -^> Unblock
        echo   3. In PowerShell: Get-ChildItem -Recurse "%SCRIPT_DIR%.." ^| Unblock-File
        echo   4. Re-run this installer with -NoPowerShell to bypass the .ps1 entirely:
        echo        install-foundry.cmd -NoPowerShell %ARGS_RAW%
        echo ----------------------------------------------------------------
        echo.
    )
)

endlocal & exit /b %EXIT_CODE%

REM ==========================================================================
REM :try_python_direct
REM Direct Python invocation — bypasses install-foundry.ps1 entirely.
REM Translates PowerShell-style args (-Yes, -PrefixPath PATH) to Python-style
REM args (--yes, --prefix PATH) via case-insensitive batch substitution.
REM
REM Path arguments with spaces remain quoted; substitution only matches the
REM flag name + trailing space.
REM ==========================================================================
:try_python_direct
if not defined PY_EXE (
    echo ERROR: Python not found ^(tried python.exe, python3.exe, py.exe^).
    echo Install Python 3.10+ from python.org or the Microsoft Store, then retry.
    endlocal & exit /b 2
)

REM Strip -NoPowerShell first (it's our flag, not the .py installer's).
set "ARGS=%ARGS_RAW%"
set "ARGS=!ARGS: -NoPowerShell=!"
set "ARGS=!ARGS:-NoPowerShell =!"
set "ARGS=!ARGS:-NoPowerShell=!"

REM Translate PS-style flags to Python-style flags.
REM Batch `set` substitution is case-insensitive — handles -Yes / -yes / -YES.
REM Order matters: longer/specific names FIRST so -EnableClaudeBridge isn't
REM partially matched by a shorter prefix.
set "ARGS=!ARGS:-EnableClaudeBridge=--enable-claude-bridge!"
set "ARGS=!ARGS:-CleanStaleWorkspaces=--clean-stale-workspaces!"
set "ARGS=!ARGS:-NoWorkspaceAgents=--no-workspace-agents!"
set "ARGS=!ARGS:-WithPersonalOs=--with-personal-os!"
set "ARGS=!ARGS:-NoPersonalOs=--no-personal-os!"
set "ARGS=!ARGS:-MigrateLegacy=--migrate-legacy!"
set "ARGS=!ARGS:-SkipSmoke=--skip-smoke!"
set "ARGS=!ARGS:-AgentScope =--agent-scope !"
set "ARGS=!ARGS:-PrefixPath =--prefix !"
set "ARGS=!ARGS:-WorkspacePath =--workspace !"
set "ARGS=!ARGS:-Yes=--yes!"

echo INFO: Direct Python install: "%PY_EXE%" "%PY_PATH%" !ARGS!
"%PY_EXE%" "%PY_PATH%" !ARGS!
set "EXIT_CODE=%ERRORLEVEL%"
endlocal & exit /b %EXIT_CODE%
