@echo off
REM ==========================================================================
REM verify-foundry-setup.cmd
REM Post-install verification entry point for Windows.
REM Wraps verify-foundry-setup.ps1 with the same enterprise-hardened pattern
REM as install-foundry.cmd: no ExecutionPolicy Bypass, no dot-source, no
REM -Command. See install-foundry.cmd for design rationale.
REM
REM Usage:
REM   verify-foundry-setup.cmd                                            default home
REM   verify-foundry-setup.cmd -PrefixPath C:\custom\foundry-home
REM   verify-foundry-setup.cmd -PrefixPath C:\foundry -WorkspacePath C:\proj
REM
REM Runs 14 G-checks (G1-G14). G12 (workspace mcp.json) + G14 (persona dedup
REM across global vs workspace) are only validated when -WorkspacePath is
REM supplied; otherwise they are skipped (counted as PASS). G13 verifies the v0.4
REM capabilities.json manifest; G14 is the v0.5.1 `2x bob` dedup gate.
REM ==========================================================================

setlocal ENABLEEXTENSIONS

set "SCRIPT_DIR=%~dp0"
set "PS1_PATH=%SCRIPT_DIR%verify-foundry-setup.ps1"

if not exist "%PS1_PATH%" (
    echo ERROR: verify-foundry-setup.ps1 not found at "%PS1_PATH%"
    endlocal
    exit /b 2
)

set "PS_EXE="
where pwsh.exe >NUL 2>&1
if not errorlevel 1 set "PS_EXE=pwsh.exe"
if not defined PS_EXE (
    where powershell.exe >NUL 2>&1
    if not errorlevel 1 set "PS_EXE=powershell.exe"
)
if not defined PS_EXE (
    echo ERROR: Neither pwsh.exe nor powershell.exe found in PATH.
    endlocal
    exit /b 2
)

"%PS_EXE%" -NoProfile -NonInteractive -File "%PS1_PATH%" %*
set "EXIT_CODE=%ERRORLEVEL%"

endlocal & exit /b %EXIT_CODE%
