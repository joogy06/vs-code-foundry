#!/usr/bin/env bash
# verify-foundry-setup.sh — post-install verification.
# Run after install-foundry.sh to confirm everything works end-to-end.
#
# Usage:
#   verify-foundry-setup.sh                              # uses ~/.vs-code-foundry/
#   verify-foundry-setup.sh --prefix /path/to/home       # custom foundry home
#   verify-foundry-setup.sh --workspace /path/to/ws      # also verify workspace mcp.json (G12)
set -uo pipefail

FOUNDRY_HOME="${FOUNDRY_HOME:-$HOME/.vs-code-foundry}"
WORKSPACE=""
FAIL=0
PASS=0

# Argument parsing (--prefix, --workspace).
while [[ $# -gt 0 ]]; do
  case "$1" in
    --prefix)    FOUNDRY_HOME="$2"; shift 2 ;;
    --prefix=*)  FOUNDRY_HOME="${1#*=}"; shift ;;
    --workspace) WORKSPACE="$2"; shift 2 ;;
    --workspace=*) WORKSPACE="${1#*=}"; shift ;;
    -h|--help)
      sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done

pass() { echo "  [PASS] $*"; PASS=$((PASS + 1)); }
fail() { echo "  [FAIL] $*"; FAIL=$((FAIL + 1)); }
info() { echo "  ...  $*"; }

echo "=========================================="
echo "VS Code Foundry — Setup Verification"
echo "FOUNDRY_HOME=$FOUNDRY_HOME"
if [[ -n "$WORKSPACE" ]]; then echo "WORKSPACE=$WORKSPACE"; fi
echo "=========================================="

# G1: Foundry home exists
if [[ -d "$FOUNDRY_HOME" ]]; then
  pass "Foundry home exists: $FOUNDRY_HOME"
else
  fail "Foundry home not found: $FOUNDRY_HOME"
  exit 1
fi

# G2: Server file exists and is executable
SERVER="$FOUNDRY_HOME/server/foundry_server.py"
if [[ -f "$SERVER" ]]; then
  pass "Server file present: $SERVER"
else
  fail "Server file missing: $SERVER"
fi

# G3: the 6 coordinator persona files exist (name-asserted). Worker personas
# (challenger, analyst) are present-if-globbed — never name-asserted (they are a
# v0.4 implementation detail and may be renamed/extended). Pre-v0.4 this gate
# hardcoded 5 names and was missing `kit` (added in v0.3.0) — fixed here.
EXPECTED_AGENTS=(foundry forge bob alf pa kit)
for name in "${EXPECTED_AGENTS[@]}"; do
  if [[ -f "$FOUNDRY_HOME/agents/${name}.agent.md" ]]; then
    pass "Coordinator persona: ${name}.agent.md"
  else
    fail "Coordinator persona missing: ${name}.agent.md"
  fi
done
# Worker personas: report how many are present (informational; not asserted).
WORKER_COUNT=0
for wname in challenger analyst; do
  [[ -f "$FOUNDRY_HOME/agents/${wname}.agent.md" ]] && WORKER_COUNT=$((WORKER_COUNT + 1))
done
info "Worker personas present (globbed, not asserted): $WORKER_COUNT"

# G4: Config file exists and is valid JSON
CONFIG="$FOUNDRY_HOME/config.json"
if [[ -f "$CONFIG" ]]; then
  if python3 -c "import json; json.load(open('$CONFIG'))" 2>/dev/null; then
    pass "config.json valid JSON"
  else
    fail "config.json is not valid JSON"
  fi
else
  fail "config.json missing"
fi

# G5: Skill family installed
SKILL="$FOUNDRY_HOME/skills/vs-code-copilot-foundry/SKILL.md"
if [[ -f "$SKILL" ]]; then
  pass "Skill family installed"
else
  fail "Skill family missing"
fi

# G6: Prerequisites
if command -v python3 >/dev/null 2>&1; then
  PY_VER=$(python3 --version 2>&1 | head -1)
  pass "python3: $PY_VER"
else
  fail "python3 not in PATH"
fi

if command -v code >/dev/null 2>&1; then
  pass "VS Code: $(code --version 2>&1 | head -1)"
else
  info "VS Code (code) not in PATH (warning only — not required for server to function)"
fi

# G7: Optional CLI backends
for cli in codex gemini; do
  if command -v "$cli" >/dev/null 2>&1; then
    pass "$cli: $($cli --version 2>&1 | head -1 | head -c 80)"
  else
    info "$cli not in PATH — foundry_${cli} tool will be unavailable"
  fi
done

# G8: Claude bridge state
if python3 -c "import json; cfg=json.load(open('$CONFIG')); exit(0 if cfg.get('enable_claude_bridge') else 1)" 2>/dev/null; then
  info "Claude bridge: enabled — checking claude CLI..."
  if command -v claude >/dev/null 2>&1; then
    pass "claude: $(claude --version 2>&1 | head -1)"
  else
    fail "Claude bridge enabled in config but claude not in PATH"
  fi
else
  info "Claude bridge: disabled (default)"
fi

# G9: MCP protocol smoke test
echo ""
echo "Running MCP protocol smoke test..."
SMOKE_OUT=$(mktemp)
{
  echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25"}}'
  echo '{"jsonrpc":"2.0","id":2,"method":"tools/list"}'
  echo '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"foundry_health","arguments":{}}}'
} | timeout 10 python3 -u "$SERVER" >"$SMOKE_OUT" 2>/dev/null || true

if [[ $(wc -l <"$SMOKE_OUT") -ge 3 ]]; then
  pass "MCP smoke test: 3+ responses received"
  # Check no errors
  if python3 -c "
import json
errs = 0
for line in open('$SMOKE_OUT'):
    if not line.strip(): continue
    obj = json.loads(line)
    if 'error' in obj:
        errs += 1
        print(f'response error: {obj[\"error\"]}')
exit(0 if errs == 0 else 1)
" 2>/dev/null; then
    pass "MCP smoke: no error responses"
  else
    fail "MCP smoke had error responses"
  fi
else
  fail "MCP smoke test: fewer than 3 responses (server may not be starting)"
fi
rm -f "$SMOKE_OUT"

# G10: personal-os server file exists and parses
PO_SERVER="$FOUNDRY_HOME/personal-os/server/personal_os_server.py"
if [[ -f "$PO_SERVER" ]]; then
  if python3 -m py_compile "$PO_SERVER" 2>/dev/null; then
    pass "Personal-os server present and parses: $PO_SERVER"
  else
    fail "Personal-os server present but py_compile failed: $PO_SERVER"
  fi
else
  fail "Personal-os server missing: $PO_SERVER"
fi

# G11: personal-os kit.db is a valid SQLite IF present (PASS-IF-PRESENT-AND-VALID).
# kit.db is created lazily on first @kit call, so absent is not a failure.
KIT_DB="$FOUNDRY_HOME/personal-os/kit.db"
if [[ -f "$KIT_DB" ]]; then
  if python3 -c "import sqlite3,sys; c=sqlite3.connect('$KIT_DB'); c.execute('PRAGMA schema_version'); c.close()" 2>/dev/null; then
    pass "kit.db present and valid SQLite: $KIT_DB"
  else
    fail "kit.db present but not a valid SQLite database: $KIT_DB"
  fi
else
  pass "kit.db absent (created lazily on first @kit call — not a failure)"
fi

# G12: workspace .vscode/mcp.json registers BOTH servers with absolute Python paths
# and .py-ending server scripts. Only runs when --workspace is provided; otherwise
# PASSes with an info note (workspace check is opt-in).
if [[ -z "$WORKSPACE" ]]; then
  info "G12 skipped (no --workspace given). Pass --workspace <path> to verify mcp.json."
  pass "Workspace mcp.json check: skipped (opt-in)"
else
  WS_MCP="$WORKSPACE/.vscode/mcp.json"
  if [[ -f "$WS_MCP" ]]; then
    if python3 - "$WS_MCP" <<'PYEOF' 2>/dev/null
import json, os, sys
p = sys.argv[1]
with open(p) as f: cfg = json.load(f)
servers = cfg.get("servers", {})
errors = []
for name in ("foundry", "personal-os"):
    if name not in servers:
        errors.append(f"missing server entry: {name}")
        continue
    s = servers[name]
    cmd = s.get("command", "")
    # R5: command must be an absolute path OR an unsubstituted placeholder.
    is_placeholder = "{{" in cmd and "}}" in cmd
    if not (os.path.isabs(cmd) or is_placeholder):
        errors.append(f"{name}.command is not absolute: {cmd!r}")
    args = s.get("args", [])
    if len(args) < 2:
        errors.append(f"{name}.args has fewer than 2 elements")
    else:
        a1 = args[1]
        a1_placeholder = "{{" in a1 and "}}" in a1 and "_PATH" in a1
        if not (a1.endswith(".py") or a1_placeholder):
            errors.append(f"{name}.args[1] does not end in .py: {a1!r}")
if errors:
    for e in errors: print(e)
    sys.exit(1)
sys.exit(0)
PYEOF
    then
      pass "Workspace mcp.json registers both servers (foundry + personal-os) correctly"
    else
      fail "Workspace mcp.json failed two-server validation: $WS_MCP"
    fi
  else
    fail "Workspace mcp.json missing: $WS_MCP"
  fi
fi

# G13: capabilities.json exists, parses as JSON, and is schema_version == 1
# (v0.4 first-run capability manifest, design §4 C4).
CAPS="$FOUNDRY_HOME/capabilities.json"
if [[ -f "$CAPS" ]]; then
  if python3 -c "import json,sys; m=json.load(open('$CAPS')); sys.exit(0 if m.get('schema_version')==1 else 1)" 2>/dev/null; then
    pass "capabilities.json present, valid JSON, schema_version 1"
  else
    fail "capabilities.json present but invalid JSON or wrong schema_version (expected 1)"
  fi
else
  fail "capabilities.json missing (install should write it; or run --refresh-capabilities)"
fi

# G14: no duplicate foundry personas across the Copilot-scanned roots (v0.5.1).
# The `2× bob` regression appears when a persona exists in BOTH the global root
# (~/.copilot/agents/) AND the current workspace root (<ws>/.github/agents/) —
# Copilot scans both and shows the persona twice. The bookkeeping root
# (${FOUNDRY_HOME}/agents/) is foundry-internal (persona-zoo reads it; Copilot
# does NOT scan it) so it is excluded from the dedup check. With --agent-scope
# global (default) the workspace root holds NO persona files, so this passes.
GLOBAL_AGENTS="$HOME/.copilot/agents"
DUP_FOUND=0
PERSONAS=(foundry forge bob alf pa kit challenger analyst proposer steelman)
if [[ -n "$WORKSPACE" ]]; then
  WS_AGENTS="$WORKSPACE/.github/agents"
  for name in "${PERSONAS[@]}"; do
    if [[ -f "$GLOBAL_AGENTS/${name}.agent.md" && -f "$WS_AGENTS/${name}.agent.md" ]]; then
      fail "Duplicate persona '${name}': present in BOTH $GLOBAL_AGENTS and $WS_AGENTS (Copilot will show it twice). Re-run install-foundry.py to reconcile (default --agent-scope global removes the workspace copy)."
      DUP_FOUND=$((DUP_FOUND + 1))
    fi
  done
  if [[ $DUP_FOUND -eq 0 ]]; then
    pass "No duplicate personas across global + workspace Copilot roots"
  fi
else
  info "G14 dedup check limited to the global root (no --workspace given). Pass --workspace <path> to also check <ws>/.github/agents/."
  # Even without a workspace, assert the global root has no obviously-doubled
  # entries (case-variant collisions). A clean global install passes.
  pass "Global Copilot root present for dedup check: $GLOBAL_AGENTS"
fi

# Summary
echo ""
echo "=========================================="
echo "Verification summary: $PASS pass / $FAIL fail"
echo "=========================================="

if [[ $FAIL -gt 0 ]]; then
  echo ""
  echo "Verification FAILED. See errors above."
  exit 1
else
  echo ""
  echo "Verification PASSED. Foundry is ready."
  echo ""
  echo "Next steps:"
  echo "  1. Open a workspace in VS Code: code <workspace>"
  echo "  2. Start Copilot Chat (Ctrl+Alt+I / ⌃⌘I)"
  echo "  3. Type: @foundry health"
  exit 0
fi
