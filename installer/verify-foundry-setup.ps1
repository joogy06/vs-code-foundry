#Requires -Version 5.1
<#
.SYNOPSIS
  VS Code Foundry post-install verification (Windows). Mirrors verify-foundry-setup.sh.
.DESCRIPTION
  14 G-checks (G1-G14), mirroring verify-foundry-setup.sh: home/server/personas/
  config/skills/python/CLIs/bridge/MCP-smoke/personal-os/kit.db/workspace-mcp.json/
  capabilities-manifest, plus G14 (v0.5.1) = no duplicate personas across the
  Copilot-scanned roots (global + workspace). Each check's meaning is documented
  inline at its G-marker below. Designed for AllSigned/RemoteSigned policy
  without -ExecutionPolicy Bypass.
.PARAMETER PrefixPath
  Foundry home. Default: $env:USERPROFILE\.vs-code-foundry
.PARAMETER WorkspacePath
  Optional workspace; when set, G12 validates mcp.json + G14 checks workspace dups.
#>

[CmdletBinding()]
param(
    [string]$PrefixPath,
    [string]$WorkspacePath
)

$ErrorActionPreference = 'Stop'

if (-not $PrefixPath) {
    $PrefixPath = Join-Path -Path $env:USERPROFILE -ChildPath '.vs-code-foundry'
}

$Script:Pass = 0
$Script:Fail = 0

function Write-Pass([string]$msg) { Write-Host "  [PASS] $msg" -ForegroundColor Green; $Script:Pass++ }
function Write-Fail([string]$msg) { Write-Host "  [FAIL] $msg" -ForegroundColor Red;   $Script:Fail++ }
function Write-Info([string]$msg) { Write-Host "  ...  $msg" }

Write-Host '=========================================='
Write-Host 'VS Code Foundry - Setup Verification'
Write-Host "FOUNDRY_HOME=$PrefixPath"
if ($WorkspacePath) { Write-Host "WORKSPACE=$WorkspacePath" }
Write-Host '=========================================='

# G1
if (Test-Path -LiteralPath $PrefixPath -PathType Container) { Write-Pass "Foundry home exists: $PrefixPath" }
else { Write-Fail "Foundry home not found: $PrefixPath"; exit 1 }

# G2
$Server = Join-Path -Path $PrefixPath -ChildPath 'server\foundry_server.py'
if (Test-Path -LiteralPath $Server -PathType Leaf) { Write-Pass "Server file present: $Server" }
else { Write-Fail "Server file missing: $Server" }

# G3 - 6 coordinator personas name-asserted (incl. kit); workers globbed-only.
$ExpectedAgents = @('foundry', 'forge', 'bob', 'alf', 'pa', 'kit')
foreach ($name in $ExpectedAgents) {
    $agentFile = Join-Path -Path $PrefixPath -ChildPath "agents\$name.agent.md"
    if (Test-Path -LiteralPath $agentFile -PathType Leaf) {
        Write-Pass "Coordinator persona: $name.agent.md"
    } else {
        Write-Fail "Coordinator persona missing: $name.agent.md"
    }
}
$WorkerCount = 0
foreach ($w in @('challenger', 'analyst')) {
    if (Test-Path -LiteralPath (Join-Path $PrefixPath "agents\$w.agent.md") -PathType Leaf) { $WorkerCount++ }
}
Write-Info "Worker personas present (globbed, not asserted): $WorkerCount"

# G4
$ConfigPath = Join-Path -Path $PrefixPath -ChildPath 'config.json'
$ClaudeBridgeEnabled = $false
if (Test-Path -LiteralPath $ConfigPath -PathType Leaf) {
    try {
        $cfg = Get-Content -LiteralPath $ConfigPath -Raw | ConvertFrom-Json
        Write-Pass "config.json valid JSON"
        if ($cfg.PSObject.Properties.Match('enable_claude_bridge').Count -gt 0) {
            $ClaudeBridgeEnabled = [bool]$cfg.enable_claude_bridge
        }
    } catch {
        Write-Fail "config.json is not valid JSON: $_"
    }
} else {
    Write-Fail "config.json missing"
}

# G5
$SkillMd = Join-Path -Path $PrefixPath -ChildPath 'skills\vs-code-copilot-foundry\SKILL.md'
if (Test-Path -LiteralPath $SkillMd -PathType Leaf) { Write-Pass "Skill family installed" }
else { Write-Fail "Skill family missing" }

# G6 — Python detection (works for python, python3, py)
$Python = $null
foreach ($cand in @('python', 'python3', 'py')) {
    $cmd = Get-Command -Name $cand -ErrorAction SilentlyContinue
    if ($cmd) { $Python = $cmd; break }
}
if ($Python) {
    $version = & $Python.Source --version 2>&1 | Select-Object -First 1
    Write-Pass "Python: $version"
} else { Write-Fail "Python not in PATH" }

# G7 — optional CLIs (warnings, not failures)
foreach ($cli in @('code', 'copilot', 'codex', 'gemini')) {
    if (-not (Get-Command -Name $cli -ErrorAction SilentlyContinue)) {
        Write-Info "${cli} not in PATH (optional)"; continue
    }
    $vStr = ''
    try { $vStr = (& $cli --version 2>&1 | Select-Object -First 1) -as [string] } catch { }
    if ($vStr -and $vStr.Length -gt 80) { $vStr = $vStr.Substring(0, 80) }
    if ($vStr) { Write-Pass "${cli}: $vStr" } else { Write-Pass "${cli}: found" }
}

# G8 — Claude bridge state
if (-not $ClaudeBridgeEnabled) {
    Write-Info 'Claude bridge: disabled (default)'
} elseif (Get-Command -Name 'claude' -ErrorAction SilentlyContinue) {
    $v = ''
    try { $v = & claude --version 2>&1 | Select-Object -First 1 } catch { }
    if ($v) { Write-Pass "claude: $v" } else { Write-Pass 'claude: found' }
} else {
    Write-Fail 'Claude bridge enabled in config but claude not in PATH'
}

# G9 — MCP protocol smoke test
Write-Host ''
Write-Host 'Running MCP protocol smoke test...'
if (-not (Test-Path -LiteralPath $Server -PathType Leaf)) {
    Write-Fail 'Cannot run smoke test: server file missing'
} elseif (-not $Python) {
    Write-Fail 'Cannot run smoke test: Python not in PATH'
} else {
    $requests = @(
        '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25"}}'
        '{"jsonrpc":"2.0","id":2,"method":"tools/list"}'
        '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"foundry_health","arguments":{}}}'
    ) -join "`n"

    $env:FOUNDRY_HOME = $PrefixPath
    try {
        # Pipe requests to python -u, capture stdout
        $output = $requests | & $Python.Source '-u' $Server 2>$null
        $lines = $output -split "`n" | Where-Object { $_.Trim() }
        if ($lines.Count -ge 3) {
            Write-Pass 'MCP smoke test: 3+ responses received'
            $errs = 0
            foreach ($line in $lines[0..2]) {
                try {
                    $resp = $line | ConvertFrom-Json
                    if ($resp.PSObject.Properties.Match('error').Count -gt 0) {
                        $errs++
                        Write-Info "  response error: $($resp.error.message)"
                    }
                } catch {
                    # Skip non-JSON lines (e.g. stderr leakage)
                }
            }
            if ($errs -eq 0) {
                Write-Pass 'MCP smoke: no error responses'
            } else {
                Write-Fail "MCP smoke had $errs error response(s)"
            }
        } else {
            Write-Fail "MCP smoke test: expected 3+ responses, got $($lines.Count)"
        }
    } catch {
        Write-Fail "MCP smoke test exception: $_"
    }
}

# G10 - personal-os server file present and parses (py_compile)
$PoServer = Join-Path -Path $PrefixPath -ChildPath 'personal-os\server\personal_os_server.py'
if (-not (Test-Path -LiteralPath $PoServer -PathType Leaf)) { Write-Fail "Personal-os server missing: $PoServer" }
elseif (-not $Python) { Write-Fail 'Cannot py_compile personal-os server: Python not in PATH' }
else {
    $null = & $Python.Source '-m' 'py_compile' $PoServer 2>$null
    if ($LASTEXITCODE -eq 0) { Write-Pass "Personal-os server present and parses: $PoServer" } else { Write-Fail "Personal-os server present but py_compile failed: $PoServer" }
}

# G11 - kit.db is valid SQLite IF present (PASS-IF-PRESENT-AND-VALID; absent is OK)
$KitDb = Join-Path -Path $PrefixPath -ChildPath 'personal-os\kit.db'
if (-not (Test-Path -LiteralPath $KitDb -PathType Leaf)) { Write-Pass 'kit.db absent (created lazily on first @kit call - not a failure)' }
elseif (-not $Python) { Write-Fail 'Cannot validate kit.db: Python not in PATH' }
else {
    $kitProbe = "import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute('PRAGMA schema_version'); c.close()"
    $null = & $Python.Source '-c' $kitProbe $KitDb 2>$null
    if ($LASTEXITCODE -eq 0) { Write-Pass "kit.db present and valid SQLite: $KitDb" } else { Write-Fail "kit.db present but not a valid SQLite database: $KitDb" }
}

# G12 - workspace mcp.json registers BOTH servers (opt-in; skip counts as PASS).
if (-not $WorkspacePath) {
    Write-Info 'G12 skipped (no -WorkspacePath given). Pass -WorkspacePath <path> to verify mcp.json.'
    Write-Pass 'Workspace mcp.json check: skipped (opt-in)'
} else {
    $WsMcp = Join-Path -Path $WorkspacePath -ChildPath '.vscode\mcp.json'
    if (-not (Test-Path -LiteralPath $WsMcp -PathType Leaf)) { Write-Fail "Workspace mcp.json missing: $WsMcp" }
    elseif (-not $Python) { Write-Fail 'Cannot validate mcp.json: Python not in PATH' }
    else {
        $mcpProbe = "import json,os,sys`np=sys.argv[1]`nwith open(p) as f: cfg=json.load(f)`nservers=cfg.get('servers',{})`nerr=[]`nfor n in ('foundry','personal-os'):`n    if n not in servers: err.append(f'missing server entry: {n}'); continue`n    s=servers[n]; cmd=s.get('command','')`n    ph='{{' in cmd and '}}' in cmd`n    if not (os.path.isabs(cmd) or ph): err.append(f'{n}.command not absolute: {cmd!r}')`n    args=s.get('args',[])`n    if len(args)<2: err.append(f'{n}.args has fewer than 2 elements'); continue`n    a1=args[1]; a1ph='{{' in a1 and '}}' in a1 and '_PATH' in a1`n    if not (a1.endswith('.py') or a1ph): err.append(f'{n}.args[1] not .py: {a1!r}')`nfor e in err: print(e)`nsys.exit(1 if err else 0)"
        $null = & $Python.Source '-c' $mcpProbe $WsMcp 2>$null
        if ($LASTEXITCODE -eq 0) { Write-Pass 'Workspace mcp.json registers both servers (foundry + personal-os) correctly' }
        else { Write-Fail "Workspace mcp.json failed two-server validation: $WsMcp" }
    }
}

# G13 - capabilities.json exists, parses, schema_version == 1 (v0.4 manifest)
$Caps = Join-Path -Path $PrefixPath -ChildPath 'capabilities.json'
if (-not (Test-Path -LiteralPath $Caps -PathType Leaf)) {
    Write-Fail "capabilities.json missing (install writes it; or run install --refresh-capabilities)"
} else {
    try {
        $m = Get-Content -LiteralPath $Caps -Raw | ConvertFrom-Json
        if ([int]$m.schema_version -eq 1) { Write-Pass 'capabilities.json present, valid JSON, schema_version 1' } else { Write-Fail "capabilities.json schema_version is $($m.schema_version), expected 1" }
    } catch { Write-Fail "capabilities.json is not valid JSON: $_" }
}

# G14 - no duplicate personas across Copilot roots (v0.5.1). `2x bob` = a persona
# in BOTH ~/.copilot/agents/ AND <ws>/.github/agents/ (bookkeeping root excluded).
if ($WorkspacePath) {
    $GlobalAgents = Join-Path -Path $env:USERPROFILE -ChildPath '.copilot\agents'
    $WsAgents = Join-Path -Path $WorkspacePath -ChildPath '.github\agents'
    $DupFound = 0
    foreach ($name in @('foundry','forge','bob','alf','pa','kit','challenger','analyst','proposer','steelman')) {
        if ((Test-Path -LiteralPath (Join-Path $GlobalAgents "$name.agent.md") -PathType Leaf) -and `
            (Test-Path -LiteralPath (Join-Path $WsAgents "$name.agent.md") -PathType Leaf)) {
            Write-Fail "Duplicate persona '$name' in BOTH global + workspace roots (Copilot shows it twice). Re-run install-foundry.py."; $DupFound++
        }
    }
    if ($DupFound -eq 0) { Write-Pass 'No duplicate personas across global + workspace Copilot roots' }
} else { Write-Info 'G14 dedup check skipped (pass -WorkspacePath to check global vs workspace persona dups)' }

# Summary
Write-Host ''
Write-Host '=========================================='
Write-Host "Verification summary: $Script:Pass pass / $Script:Fail fail"
Write-Host '=========================================='

if ($Script:Fail -gt 0) {
    Write-Host ''; Write-Host 'Verification FAILED. See errors above.' -ForegroundColor Red
    exit 1
}
Write-Host ''
Write-Host 'Verification PASSED. Foundry is ready.' -ForegroundColor Green
Write-Host ''
Write-Host 'Next steps: open a workspace (code <ws>), start Copilot Chat (Ctrl+Alt+I), type: @foundry health'
exit 0
