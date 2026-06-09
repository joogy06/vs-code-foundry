# Setup walk-through — VS Code Chat

Step-by-step setup of VS Code Foundry in a fresh project workspace.

> **Prerequisite**: foundry has been installed at the user level (`~/.vs-code-foundry/`). If not yet, run `bash installer/install-foundry.sh` from the foundry source first.

## Step 0 — verify foundry user-level install

```bash
ls ~/.vs-code-foundry/
# Expect:
#   server/foundry_server.py
#   agents/{foundry,forge,bob,alf,pa}.agent.md
#   skills/vs-code-copilot-foundry/
#   config.json
```

Run the verifier:

```bash
bash ~/vs-code-foundry-src/installer/verify-foundry-setup.sh
```

You should see 14 PASS / 0 FAIL. If any fail, fix before continuing.

## Step 1 — install Foundry into the workspace

From inside your project workspace:

```bash
cd /path/to/your/project
python3 ~/vs-code-foundry-src/installer/install-foundry.py --workspace . --skip-smoke
```

(Or `bash ~/vs-code-foundry-src/installer/install-foundry.sh --workspace .`)

The installer writes (creating directories as needed, backing up conflicts to `.foundry-backup/<timestamp>/`):

- `AGENTS.md` — project conventions template (only if not present)
- `.vscode/mcp.json` — foundry-server MCP entry (creates or merges)
- `.github/copilot-instructions.md` — Copilot-specific guidance (only if not present)
- `.github/agents/{foundry,forge,bob,alf,pa}.agent.md` — 5 persona files
- `.github/agents/README.md`

Commit so teammates get the same setup:

```bash
git add AGENTS.md .vscode/mcp.json .github/copilot-instructions.md .github/agents/
git commit -m "Set up VS Code Foundry workflow"
```

## Step 2 — open in VS Code

```bash
code .
```

Recommended VS Code settings — add to `.vscode/settings.json` (workspace-level):

```jsonc
{
  "chat.useAgentsMdFile": true,
  "chat.useCustomizationsInParentRepositories": true,
  "chat.subagents.allowInvocationsFromSubagents": true,
  "chat.mcp.autoStart": true,
  "chat.useClaudeMdFile": false,
  "chat.agentSkillsLocations": [
    "~/.vs-code-foundry/skills"
  ]
}
```

The first three are recommended; the last two are optional.

## Step 3 — open Copilot Chat

Keyboard: `Ctrl+Alt+I` (Win/Linux) or `⌃⌘I` (Mac).

At the bottom of the chat input:

- Pick **Claude Opus 4.7** in the model dropdown (if Pro+/Business/Enterprise). Otherwise pick the best Anthropic model your tier offers.
- Persona dropdown set to **Agent** (not Ask or Plan).

## Step 4 — verify Foundry is loaded

Type `@` in the chat input. Autocomplete should show `@foundry`, `@forge`, `@bob`, `@alf`, `@pa`.

If they don't:
- Commit and reload the workspace (Ctrl+Shift+P → "Developer: Reload Window").
- Check the chat **References** pane after any turn — confirms which files VS Code injected.
- Open the **Chat Debug Panel** (Ctrl+Shift+P → "Developer: Open Agent Debug Panel").

## Step 5 — first interaction

```
@foundry health
```

Expect:

```
foundry-server v0.1.0
Protocol: MCP 2025-11-25
Backends:
  codex   v0.130.0  OK
  gemini  v0.41.2   OK
  claude  (disabled)
Active jobs: 0
Skills loaded: 1 (vs-code-copilot-foundry)
```

## Step 6 — try a real task

SIMPLE task — confirms routing:

```
@foundry add a console.log to src/index.ts that prints "hello foundry"
```

Foundry classifies as SIMPLE → reads file → applies patch → shows diff → asks to apply.

MEDIUM task — confirms full cascade:

```
@foundry add input validation to all POST routes in src/routes/
```

Foundry:
1. Classifies as MEDIUM.
2. Hands off to `@forge` via `runSubagent`.
3. Forge calls `foundry_codex` + `foundry_gemini` in parallel (Task handles appear in chat).
4. Forge produces design doc at `docs/plans/<date>-input-validation-design.md`.
5. Offers **Hand off to @bob** button.
6. Click — bob executes WP by WP.

## Common first-run issues

| Symptom | Fix |
|---|---|
| `@foundry` not in autocomplete | Reload window |
| `@foundry health` reports "MCP not connected" | Check Output → "MCP" channel. Verify `python3` in PATH. Verify `~/.vs-code-foundry/server/foundry_server.py` exists. |
| `foundry_codex` "codex CLI not available" | Install Codex CLI 0.118+, re-run `foundry_health` |
| `foundry_gemini` "gemini CLI not available" | Install Gemini CLI 0.36+, run `gemini auth login` |
| Custom agents not loading | Set `chat.useCustomizationsInParentRepositories: true`, reload |
| `runSubagent` errors | Set `chat.subagents.allowInvocationsFromSubagents: true`, reload |
| Chat blocks on long tools | VS Code < 1.107; update VS Code |
| `foundry_claude` not available even after config edit | Restart MCP server: Ctrl+Shift+P → "MCP: Restart Servers" |

## Optional — Copilot CLI

```bash
cd /path/to/workspace
copilot --agent foundry -p "health" --allow-all-tools
```

See [`setup-copilot-cli.md`](setup-copilot-cli.md).

## Updating Foundry

```bash
cd ~/vs-code-foundry-src
git pull
bash installer/install-foundry.sh --yes
```

Refreshes `~/.vs-code-foundry/{server,agents,skills}/`. Workspace `.github/agents/` NOT auto-updated — re-run installer with `--workspace` if needed.

## See also

- [`setup-copilot-cli.md`](setup-copilot-cli.md) — Foundry from the terminal
- [`multi-model.md`](multi-model.md) — picking models per phase
- [`byok-setup.md`](byok-setup.md) — bringing your own keys
- [`troubleshooting.md`](troubleshooting.md) — deeper diagnostics
