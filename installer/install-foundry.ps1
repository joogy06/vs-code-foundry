#Requires -Version 5.1
<#
.SYNOPSIS
  VS Code Foundry installer (Windows wrapper).

.DESCRIPTION
  Invoked from install-foundry.cmd. Forwards to install-foundry.py.

  Enterprise-hardened:
    - NO -ExecutionPolicy Bypass (respects machine/user policy)
    - NO dot-source (no scope leakage)
    - NO -Command (caller uses -File)
    - Skips $PROFILE via -NoProfile (set by the cmd wrapper)
    - All Python execution via the call operator (&), never dot-source
    - Forwards positional + named parameters cleanly

.PARAMETER PrefixPath
  Foundry home directory. Default: $env:USERPROFILE\.vs-code-foundry

.PARAMETER WorkspacePath
  Workspace to install Foundry templates into. Skip to install user-level only.

.PARAMETER EnableClaudeBridge
  Enable optional foundry_claude tool. Off by default.

.PARAMETER SkipSmoke
  Skip the post-install MCP smoke test.

.PARAMETER Yes
  Accept all defaults non-interactively.

.PARAMETER AgentScope
  Where to deploy persona agent files: 'global' (~/.copilot/agents/, default) or
  'workspace' (<ws>/.github/agents/, opt-in; never auto-deletes global). v0.5.1.

.PARAMETER NoWorkspaceAgents
  Alias for -AgentScope global (do not write agent files into the workspace). v0.5.1.

.PARAMETER CleanStaleWorkspaces
  Remove hash-proven UNTRACKED foundry persona leftovers from the nearest repo
  root's .github/agents/ under global scope (backed up first; git-tracked files
  are always preserved). Required for non-interactive cleanup; -Yes alone never
  cleans. v0.6.

.EXAMPLE
  install-foundry.cmd

.EXAMPLE
  install-foundry.cmd -PrefixPath C:\foundry-home -WorkspacePath C:\dev\myproject -Yes

.EXAMPLE
  install-foundry.cmd -AgentScope workspace -WorkspacePath C:\dev\myproject

.NOTES
  This script is intentionally a thin shim. All install logic lives in
  install-foundry.py (cross-platform). The shim adds parameter mapping and
  Python detection.
#>

[CmdletBinding()]
param(
    [string]$PrefixPath,
    [string]$WorkspacePath,
    [switch]$EnableClaudeBridge,
    [switch]$SkipSmoke,
    [switch]$Yes,
    [ValidateSet('global', 'workspace')]
    [string]$AgentScope,
    [switch]$NoWorkspaceAgents,
    [switch]$CleanStaleWorkspaces
)

# Sentinel: tell the .cmd dispatcher (install-foundry.cmd v0.3.1+) that the
# PowerShell wrapper has actually started executing. The .cmd sets the
# FOUNDRY_PS1_SENTINEL env var to a unique %TEMP% path before launching us;
# if this file doesn't exist after we return, the .cmd will fall back to
# invoking install-foundry.py directly (bypassing PowerShell entirely).
#
# This is the FIRST executable statement deliberately — if ExecutionPolicy,
# AppLocker, WDAC, Constrained Language Mode, or GPO blocks us mid-script,
# the sentinel never appears and the fallback fires automatically.
#
# Set-Content (vs New-Item / [IO.File]) is CLM-tolerant; if even Set-Content
# is blocked, the script will fail HERE, the sentinel still won't be written,
# and fallback still fires. Self-correcting by construction.
if ($env:FOUNDRY_PS1_SENTINEL) {
    Set-Content -Path $env:FOUNDRY_PS1_SENTINEL -Value "started" -ErrorAction SilentlyContinue
}

$ErrorActionPreference = 'Stop'

# Resolve script directory via $PSScriptRoot. Works in 5.1 and 7+.
# (Avoid `Split-Path -LiteralPath ... -Parent` — that combo throws
# "Parameter set cannot be resolved" on PowerShell 7.6.x.)
$PyInstaller = Join-Path -Path $PSScriptRoot -ChildPath 'install-foundry.py'

if (-not (Test-Path -LiteralPath $PyInstaller -PathType Leaf)) {
    Write-Error "install-foundry.py not found at $PyInstaller"
    exit 2
}

# Find Python. Windows convention is `python`; some envs have `python3` or `py`.
$Python = $null
foreach ($cand in @('python', 'python3', 'py')) {
    $cmd = Get-Command -Name $cand -ErrorAction SilentlyContinue
    if ($cmd) { $Python = $cmd; break }
}

if (-not $Python) {
    Write-Error 'Python 3.10+ is required. Install from python.org or Microsoft Store, then retry.'
    exit 2
}

# Build positional + flag argument list for install-foundry.py
$PyArgs = [System.Collections.Generic.List[string]]::new()
$PyArgs.Add($PyInstaller)

if ($PrefixPath)         { $PyArgs.Add('--prefix');               $PyArgs.Add($PrefixPath) }
if ($WorkspacePath)      { $PyArgs.Add('--workspace');            $PyArgs.Add($WorkspacePath) }
if ($EnableClaudeBridge) { $PyArgs.Add('--enable-claude-bridge') }
if ($SkipSmoke)          { $PyArgs.Add('--skip-smoke') }
if ($Yes)                { $PyArgs.Add('--yes') }
if ($AgentScope)         { $PyArgs.Add('--agent-scope');          $PyArgs.Add($AgentScope) }
if ($NoWorkspaceAgents)  { $PyArgs.Add('--no-workspace-agents') }
if ($CleanStaleWorkspaces) { $PyArgs.Add('--clean-stale-workspaces') }

# Invoke Python via the call operator (&). NEVER dot-source.
# Pass args via splatting (also non-dot-source).
& $Python.Source @PyArgs
exit $LASTEXITCODE
