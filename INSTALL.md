# Installing VS Code Foundry

Step-by-step installation. The installer is interactive and conservative — every write is confirmed and backed up.

As of **v0.3.0** the installer ships **two MCP servers** by default: `foundry-server` (coding-altitude orchestration) and `personal-os-server` (universal-altitude KIT). Both register in the workspace `.vscode/mcp.json` with absolute Python paths (R5). Opt out with `--with-personal-os=false` to install foundry-server only.

## Prerequisites

Verify the required tools are installed:

```bash
code --version         # VS Code 1.107+
copilot --version      # Copilot CLI 1.0.44+ (recommended; optional for VS-Code-only use)
python3 --version      # 3.10+
```

Recommended for cross-model orchestration:

```bash
codex --version        # Codex CLI 0.118+
gemini --version       # Gemini CLI 0.36+
```

Optional (only if you want the Claude bridge):

```bash
claude --version       # Claude Code 2.1.x+
```

If any required tool is missing, install it before continuing — the installer will refuse to proceed.

## Step 1: Clone the source

```bash
git clone https://github.com/<owner>/vs-code-foundry ~/vs-code-foundry-src
cd ~/vs-code-foundry-src
```

(Or, if you're working from the R&D branch in internal-rnd: `cd /path/to/internal-rnd/vs-code-foundry`.)

## Step 2: Run the installer

Pick the entry point for your platform.

### Linux / macOS

```bash
bash installer/install-foundry.sh
```

### Windows (hardened / enterprise — DEFAULT)

```cmd
installer\install-foundry.cmd
```

`install-foundry.cmd` invokes `install-foundry.ps1` via PowerShell. **No ExecutionPolicy bypass** is used — the user's machine policy is respected. **No dot-sourcing.** **No `-Command`.** PowerShell is invoked with `-NoProfile -NonInteractive -File`. The `.cmd` prefers PowerShell 7+ (`pwsh.exe`) if installed; falls back to Windows PowerShell 5.1 (`powershell.exe`). Both PowerShell branches forward to `install-foundry.py` (Python 3.10+).

If your `git clone` placed the files locally (not extracted from a `.zip`), no Zone Identifier ADS is set and PowerShell ExecutionPolicy `RemoteSigned` (the Windows default for hardened workstations) will allow the run. If you downloaded a `.zip`, see [Zone Identifier troubleshooting](#zone-identifier-on-hardened-windows) below.

Non-interactive Windows install:

```cmd
installer\install-foundry.cmd -Yes
installer\install-foundry.cmd -PrefixPath C:\foundry-home -Yes
installer\install-foundry.cmd -WorkspacePath C:\dev\myproject -Yes
installer\install-foundry.cmd -EnableClaudeBridge -SkipSmoke -Yes
```

### Windows (PowerShell direct — optional, same effect as the .cmd)

```powershell
.\installer\install-foundry.ps1 -Yes
```

This requires your ExecutionPolicy already allows running the script (RemoteSigned for locally-cloned files; AllSigned + signed scripts otherwise). The `.cmd` wrapper exists so the user never invokes PowerShell with a policy-override flag.

### Common interactive flow (any platform)

The installer asks four questions:

### Q1: Foundry home directory

Default: `~/.vs-code-foundry/`

This is where foundry-server, the source-of-truth agent persona files, your local task store, and configuration live. Pick something else if your home is read-only or constrained:

- Linux/macOS standard: `~/.vs-code-foundry/`
- XDG-compliant: `${XDG_DATA_HOME:-~/.local/share}/vs-code-foundry/`
- System-wide (needs sudo): `/usr/local/share/vs-code-foundry/`
- Containers / CI: `--prefix /tmp/vs-code-foundry/`

### Q2: Install to current workspace?

If yes: the installer writes the following files into your current working directory (and backs up any existing files to `.foundry-backup/<timestamp>/`):

- `AGENTS.md` (if not already present — won't overwrite)
- `.vscode/mcp.json` (creates or merges; registers BOTH foundry-server and personal-os-server as of v0.3.0)
- `.github/copilot-instructions.md` (if not already present)
- `.github/agents/{foundry,forge,bob,alf,pa,kit}.agent.md` (6 files as of v0.3.0; `kit` added in the personal-os merge)

If no: the installer skips workspace install. You can run `bash ~/.vs-code-foundry/install-workspace.sh <workspace-path>` later for any project.

> **NOTE (v0.3.3+) — `--with-personal-os` + skipped workspace install**
>
> If you opt out of workspace install (`Install to current workspace? n`) while `--with-personal-os` is ON (the default), the installer still deploys the 6 personas to `~/.copilot/agents/` so VS Code Copilot Chat sees them globally — **but** the `@kit` tool surface (`kit_health`, `kit_status`, `kit_task_*`, `kit_outbox_*`, `kit_inbox_*`, etc.) only works when `personal-os-server` is registered in a workspace's `.vscode/mcp.json`. Until you wire a workspace, `@kit` will appear in `@`-autocomplete but its tools will fail with "unknown tool" errors. Re-run the installer later with `--workspace <path>` to wire any project. This is logged at install time as an explicit INFO line. See task #21 for context.

### v0.3.0 installer flags

| Flag | Default | What it does |
|---|---|---|
| `--with-personal-os` | **ON** | Installs `personal-os-server` alongside `foundry-server`. State subtree at `~/.vs-code-foundry/personal-os/`. Registers second entry in `.vscode/mcp.json`. Use `--with-personal-os=false` to skip. |
| `--migrate-legacy` | OFF | Opt-in migration of a pre-existing `~/.vs-code-personal-os/` state directory into the new `~/.vs-code-foundry/personal-os/` subtree. Without this flag, the installer **fails fast** if it detects a legacy location, with a clear message and 3 remediation options (migrate / set `PERSONAL_OS_HOME` to the legacy path / delete the legacy dir). |
| `--prefix <path>` | `~/.vs-code-foundry` | Foundry state root. Personal-os subtree lives at `<prefix>/personal-os/` unless `PERSONAL_OS_HOME` overrides. |
| `--agent-scope {global,workspace}` | **`global`** (v0.5.1) | Where persona agent files are deployed. `global` → `~/.copilot/agents/` (surfaces personas in **every** workspace) + the `~/.vs-code-foundry/agents/` bookkeeping root; **no** workspace agent files (avoids the `2× bob` duplication). `workspace` → also writes `<ws>/.github/agents/` for committed personas; **never** auto-deletes global. `--no-workspace-agents` is an alias for `global`. |

If the installer detects `~/.vs-code-personal-os/` from the pre-merge v0.1 personal-os release, it **stops** with explicit guidance — it never silently overwrites or merges legacy state. The user picks one of three options:

1. **Migrate** — re-run with `--migrate-legacy`. Installer moves the legacy state into `~/.vs-code-foundry/personal-os/` (idempotent; backs up to `.personal-os-backup/<ts>/`).
2. **Preserve** — set `PERSONAL_OS_HOME=$HOME/.vs-code-personal-os` in the shell profile; personal-os-server uses the legacy location indefinitely.
3. **Delete** — `rm -rf ~/.vs-code-personal-os/` if the v0.1 state is disposable, then re-run the installer.

### Agent scopes & dedup (v0.5.1)

Every install **reconciles** persona deployments so there is exactly one non-duplicated set per workspace. Personas live in `~/.copilot/agents/` (global, the default — Copilot surfaces them in every workspace) and foundry's internal `~/.vs-code-foundry/agents/` bookkeeping root. With the default `--agent-scope global`, a workspace install writes **no** `.github/agents/` persona files (it still writes `.vscode/mcp.json` + `.github/copilot-instructions.md`) — this is the fix for `2× bob` (and every coordinator doubled) seen when both `~/.copilot/agents/` and `<ws>/.github/agents/` held the same personas.

The cleanup is **provably safe**: it removes a persona file only if it can prove the file is an unmodified foundry-shipped persona (content SHA-256 match against a recorded manifest or a prior-release hash allowlist), in a foundry-managed directory, a plain regular file (never a symlink/junction), bearing the foundry sentinel, never under `~/.claude/`. Any mismatch/uncertainty → the file is **preserved** (and backed up to `.foundry-backup/<ts>/` before any delete). It deploys the new set **before** deleting old copies, so an interrupted run leaves duplicates, never missing personas. A re-run finishes any cleanup it couldn't (e.g. a file locked by an open VS Code) and reports "dedup incomplete". Use `--agent-scope workspace` to commit personas into a repo's `.github/agents/` — it never touches the global set.

### Q3: Enable optional Claude Code bridge?

Default: no.

If yes: the installer requires `claude` in PATH, and writes `"enable_claude_bridge": true` to `~/.vs-code-foundry/config.json`. Foundry's `foundry_claude` MCP tool becomes available — useful if you want to delegate a sub-task to a specific Claude Code agent.

If no: `foundry_claude` is hidden from the tool list. You can enable it later via:

```bash
~/.vs-code-foundry/bin/foundry-cli enable claude-bridge
```

### Q4: Run post-install smoke test?

Default: yes.

The smoke test:
1. Sends an `initialize` request to foundry-server over stdio
2. Sends `tools/list` and confirms 12-15 tools registered
3. Calls `foundry_health` and verifies all configured backends respond
4. Reports any [UNVERIFIED] capability fields (M3 from spec review)
5. (v0.3.0+ if `--with-personal-os`) Repeats steps 1-3 against `personal-os-server` and confirms 14 KIT tools registered
6. If workspace was installed: opens VS Code in that workspace and prints instructions for the first `@foundry` / `@kit` invocation

Total install time on a clean machine: 1-3 minutes.

## Personal-os subsystem layout (v0.3.0+)

When `--with-personal-os` is on (the default), the installer creates this tree:

```
~/.vs-code-foundry/                          (foundry home; PERSONAL_OS_HOME override-able)
├── server/foundry_server.py                 ← foundry-server (1081 LOC, 15 tools)
├── agents/                                  ← 6 personas (foundry, forge, bob, alf, pa, kit)
├── tasks.db                                 ← foundry's workspace task store
├── status/<ws>.json                         ← per-workspace agent transitions
├── config.json
└── personal-os/                             ← KIT subtree (v0.3.0+)
    ├── server/personal_os_server.py         ← personal-os-server (14 tools)
    ├── kit.db                               ← KIT SQLite WAL store
    ├── events.jsonl                         ← KIT append-only action log
    ├── state/
    │   ├── last-session.json                ← atomic checkpoint
    │   └── scratchpad/<sid>.md              ← per-session work notes
    ├── outbox/<target-ws>/*.json            ← queued cross-window prompts
    └── inbox/<source-ws>/*.json             ← escalations from foundry workspaces
```

The two state subtrees are strictly isolated (AGENTS.md R13): personal-os-server may *read* `~/.vs-code-foundry/tasks.db` (URI `mode=ro`) and `~/.vs-code-foundry/status/*.json`, but writes only inside `~/.vs-code-foundry/personal-os/`. Foundry-server never reads personal-os state in v0.3.0.

### Migrating from v0.1 personal-os (pre-merge)

If you previously installed `joogy06/vs-code-personal-os` (now archived), you have three migration paths — see the `--migrate-legacy` flag table in [Step 2](#v030-installer-flags) above. The pre-merge repo is archived as of 2026-05-18 with a README banner pointing here.

## Step 3: First use

Open your project in VS Code. Start Copilot Chat (Ctrl+Alt+I on Linux/Win, ⌃⌘I on Mac).

Recommended VS Code settings (not auto-set by the installer; you choose):

```jsonc
// .vscode/settings.json or user settings
{
  "chat.useAgentsMdFile": true,
  "chat.useCustomizationsInParentRepositories": true,
  "chat.subagents.allowInvocationsFromSubagents": true,
  "chat.mcp.autoStart": true
}
```

In the chat input, pick a model from the dropdown (Claude Opus 4.7 recommended for the narrator; Pro+ subscription required).

Type:

```
@foundry health
```

Expect a response like:

```
foundry-server v0.1.0
Protocol: MCP 2025-11-25
Backends:
  codex   v0.118.2  OK
  gemini  v0.36.0   OK
  claude  (disabled)
Active jobs: 0
Skills loaded: 0 (set chat.agentSkillsLocations to enable ~/.vs-code-foundry/skills/)
```

If you see this, you're set up. Try a real task:

```
@foundry build a small CLI tool that prints HELLO. Use Python.
```

Foundry will classify it as SIMPLE (single file, clear output) and either build it directly or delegate to `@bob` depending on context.

### Autonomy modes (VS Code 1.121+)

VS Code Copilot 1.121 added two settings that control whether `@bob` (and any other Claude-provider agent) pauses for per-edit / per-command permission prompts. By default, every file edit and terminal command prompts the user — which interrupts multi-WP execution flow.

| Setting | What it does | Recommendation |
|---|---|---|
| `github.copilot.chat.claudeAgent.allowAutoPermissions` | **Auto Mode** — Claude executes without permission prompts but with background safety checks still active. Edits, terminal commands, and file operations proceed automatically. | **Recommended on for `@bob`** in workspaces you trust (your own projects). Lets bob flow through multi-WP plans without per-step nag. |
| `github.copilot.chat.claudeAgent.allowDangerouslySkipPermissions` | Unrestricted execution — disables background safety checks entirely. | **Not recommended.** Only consider for sandboxed CI-style runs where the workspace is disposable. |

Both settings are user-scoped (live in user `settings.json`, not workspace).

Recommended addition to your user `settings.json` if you use `@bob` regularly:

```jsonc
{
  "github.copilot.chat.claudeAgent.allowAutoPermissions": true
}
```

Note: AGENTS.md R6 (no `--no-verify`, no force-push to `main`) is independent of these settings — bob's commit / git rules apply regardless of permission mode.

## Capability tiers (v0.4.0+)

On its **first run** the installer scans for the optional tools the cascade can use and records the result in `~/.vs-code-foundry/capabilities.json`. The cascade then routes its multi-model work to whatever the machine actually has — it never fails just because a CLI is missing. The scan runs **once** (at install, plus once on first server start if the manifest is absent); there is no TTL and no auto-rescan.

| Tier | Label | What the machine has | How the cascade challenges multi-model |
|---|---|---|---|
| **2** | `tier-2-external-clis` | VS Code + Copilot **and** external AI CLIs (`codex`, `gemini`/`agy`) | Parallel CLI lanes — `foundry_codex` (challenger) + `foundry_gemini` (analyst) |
| **1** | `tier-1-copilot-cli` | Copilot CLI present, no external AI CLIs | Treated **identically to Tier 0** in v0.4 (the Copilot-CLI dispatch path is deferred; the label is informational only) |
| **0** | `tier-0-native-copilot` | VS Code + Copilot only (typical locked-down enterprise box) | **Native VS Code subagents** — `runSubagent` fans out to the `@challenger` and `@analyst` worker personas, each pinning a different Copilot-catalog model (Anthropic + OpenAI + Google) |

**Tier 0 is a full-featured floor, not a degraded mode.** The Copilot catalog already spans three model families, so Tier 0 keeps genuine cross-model challenge — it degrades cross-*CLI* challenge to cross-*model-within-Copilot*, never to a single-model echo. Every machine, including the most locked-down prod box with nothing but VS Code + Copilot, gets the real design → build → review cascade.

The `capabilities.json` manifest is a **presence hint, not a routing authority** — it records "this binary was found on PATH", not "this CLI is logged in and reachable". The live `foundry_capabilities` MCP tool re-probes at call time, so an installed-but-logged-out CLI correctly falls to the floor.

**Refreshing after the machine changes** (you installed a CLI, logged in, or removed one):

```bash
python3 ~/.vs-code-foundry/server/refresh_capabilities.py
```

This re-probes, atomically rewrites the manifest, and prints the old → new tier delta. (Equivalently, re-run the installer with `--refresh-capabilities`, which is surgical — it touches only the manifest.)

**Fan-out cost note (prod admins):** as of **v0.5.0** the cascade sizes its perspective fan-out by task complexity (the `perspective_policy` plan): `trivial`→0 workers, `simple`→1, `medium`→2, `complex`→**up to 4** (`max_parallel`), each up to `max_rounds=2`. N parallel workers ≈ **N× Copilot premium-credit usage** for that round. The caps (`max_parallel`, `max_rounds`) are the cost control, and coordinators run **one plan per design decision, NOT per WP** — but the platform offers no runtime gate, so plan Copilot seat capacity for the worst case (a COMPLEX cascade = 4 workers × 2 rounds) if many users run COMPLEX work on Tier 0. To dial the fan-out down/up for your org, edit `model_roster.fanout_policy` in `~/.vs-code-foundry/config.json` (see [docs/models.md](docs/models.md)).

## Step 4: For complex tasks

```
@foundry build an authentication system with OAuth2, JWT, and rate limiting
```

This will get classified COMPLEX. `@foundry` will hand off to `@forge` for design exploration. Forge calls `foundry_codex` and `foundry_gemini` in parallel for challenger and analyst output. You'll see a design doc appear at `docs/plans/<date>-auth-design.md` in your workspace, plus a "Hand off to bob" button. Click it, and `@bob` takes over execution.

## Upgrading

When a new version of foundry ships:

```bash
cd ~/vs-code-foundry-src
git pull
bash installer/upgrade.sh
```

This:
1. Updates `~/.vs-code-foundry/server/` with the new server code (incl. `roster.py`).
2. Updates `~/.vs-code-foundry/agents/` with the latest persona files.
3. Asks per workspace whether to re-deploy `.github/agents/*.agent.md` (default: yes if no local edits detected).

**Config is preserved on reinstall (v0.5.0+).** A reinstall **deep-merges** the
fresh install defaults UNDER your existing `~/.vs-code-foundry/config.json` —
your hand-edited values win at the leaf level, and a hand-edited `model_roster`
block survives intact (only newly-introduced keys are filled in; `version` +
`installed_at` are always re-stamped to this install). Before v0.5.0 a reinstall
clobbered `config.json` unconditionally — that data-loss bug is fixed, so editing
`model_roster` to swap models is now durable across upgrades.

## Uninstalling

```bash
bash installer/uninstall-foundry.sh
```

Removes:
- `~/.vs-code-foundry/` (entirely)
- `.github/agents/{foundry,forge,bob,alf,pa}.agent.md` (in the workspace where you run it, if present)
- The `foundry` entry in `.vscode/mcp.json` (leaves other entries untouched)

Does NOT remove:
- `AGENTS.md` (might contain your project conventions you want to keep)
- `.github/copilot-instructions.md` (same)
- Anything under `~/.claude/`, `~/.codex/`, `~/.gemini/`, `~/.copilot/`

## Known interactions with other tools

### Claude Code agent name collision (`~/.claude/agents/`)

If you also have **Claude Code** installed, VS Code Copilot Chat will discover personas from **both** `~/.copilot/agents/` (foundry) **and** `~/.claude/agents/` (Claude Code) per the Microsoft Agent Skills spec. Three of foundry's persona names — `alf`, `bob`, `pa` — collide with the corresponding files in Claude Code's canonical agent directory:

```
~/.claude/agents/alf.md   ←→  ~/.copilot/agents/alf.agent.md   (foundry)
~/.claude/agents/bob.md   ←→  ~/.copilot/agents/bob.agent.md   (foundry)
~/.claude/agents/pa.md    ←→  ~/.copilot/agents/pa.agent.md    (foundry)
```

This surfaces as duplicate entries in Copilot Chat's `@`-autocomplete list — confusing, and the user can't tell which one will fire.

Three remediation options, pick one:

| Option | Command | Trade-off |
|---|---|---|
| **Move Claude agents aside** (recommended if you primarily use foundry) | `mv ~/.claude/agents ~/.claude/agents.disabled-for-copilot` | Claude Code still works (it reads from a runtime cache); Copilot Chat sees only foundry's 6 personas |
| **Delete the 3 colliding files** (recommended if you don't actively use Claude Code's bob/alf/pa) | `rm ~/.claude/agents/{alf,bob,pa}.md` | Permanent. Foundry's versions take over. |
| **Live with duplicates** | (do nothing) | Both sets appear in `@`-autocomplete. Pick carefully each invocation. |

Note: this is a **discovery-layer** collision in VS Code Copilot Chat, not a foundry-server behavior. AGENTS.md R2 governs what foundry-server itself reads (`~/.copilot/skills/` always; `~/.claude/skills/` only under dual-opt-in) and is unaffected by the broader Copilot ecosystem auto-discovering both directories. See task #20 for the issue history.

As of **v0.5.1** the installer detects this collision and prints a one-line warning at install time — a **metadata-only** `os.path.exists()` check on `~/.claude/agents/{bob,alf,pa}.md`. It performs **no content read, no write, and no delete** of anything under `~/.claude/` (R2); it only points you at the three options above. (This is distinct from foundry's own `2× bob` duplication — that was an internal global-vs-workspace double-deploy, fixed by the v0.5.1 reconcile engine + default `--agent-scope global`; the `~/.claude/` collision is a cross-tool fact foundry only warns about.)

### Terminal read/write by other Copilot agents (April 2026+)

The April 2026 Copilot release gave agents read/write access to any open terminal in the workspace. This is **orthogonal** to foundry-server's R2 boundary (which governs what foundry-server itself reads), but it changes the user's threat model: any other agent in the same workspace — including third-party MCP-registered agents — can now read terminals where foundry-server's subprocesses (`foundry_codex`, `foundry_gemini`, etc.) are running.

Recommendations:

- Treat any open VS Code terminal as visible to all registered Copilot agents — don't paste long-lived secrets into terminals during a chat session
- The `VSCODE_AGENT` environment variable is set by VS Code in agent-initiated terminals; if you write tooling that handles credentials, you can use it to detect agent context
- For sensitive workspaces, run foundry from a dedicated VS Code window that doesn't share Copilot Chat history with general-purpose work

See task #33 for follow-up.

## Troubleshooting

See [skills/vs-code-copilot-foundry/references/troubleshooting.md](skills/vs-code-copilot-foundry/references/troubleshooting.md) for common issues:

- `@foundry` not appearing in chat agent dropdown
- foundry-server not starting (Python errors, PATH issues)
- `foundry_codex` / `foundry_gemini` tools failing (credentials, sandbox mode)
- `tools.tasks` capability rejected by VS Code (fallback to top-level `tasks` shape — auto-handled but documented)

### Zone Identifier on hardened Windows

If `install-foundry.cmd` fails with an ExecutionPolicy error, the `.ps1` file likely has a Zone Identifier alternate data stream marking it as downloaded from the internet. PowerShell on hardened machines (especially `RemoteSigned` policy enforced by GPO) blocks unsigned scripts from the Internet zone.

The `.cmd` wrapper detects this case and prints a remediation message. Three workarounds, pick one:

1. **Recommended — clone with git:** `git clone https://github.com/joogy06/vs-code-foundry.git`. Git checkout produces local-zone files, no Zone Identifier set.
2. **Manual unblock (single file):** Right-click `install-foundry.ps1` in Explorer → Properties → check "Unblock".
3. **Bulk unblock (PowerShell):** `Get-ChildItem -Recurse <path-to-vs-code-foundry> | Unblock-File`. Run from PowerShell with default policy; `Unblock-File` is allowed under `RemoteSigned`.

After unblocking, re-run `install-foundry.cmd`.

### Verifying the install on Windows

```cmd
installer\verify-foundry-setup.cmd
```

Mirrors the Linux verifier — 13 G-checks as of v0.4.0 (Foundry home, server file, 6 **coordinator** personas [foundry/forge/bob/alf/pa/kit; worker personas present-if-globbed, never name-asserted], config.json, skill family, Python, optional CLIs, Claude bridge state, MCP protocol smoke, personal-os server file, personal-os state subtree, two-server mcp.json double-registration, **G13: capabilities.json manifest exists + parses + schema v1**). Same enterprise-hardened wrapper pattern.

## Next steps

- [Multi-model orchestration walkthrough](skills/vs-code-copilot-foundry/references/multi-model.md)
- [BYOK setup for Business/Enterprise](skills/vs-code-copilot-foundry/references/byok-setup.md)
- [MCP tools spec](skills/vs-code-copilot-foundry/references/mcp-tools-spec.md)
- [Authoring your own custom agents](skills/vs-code-copilot-foundry/references/custom-agents-spec.md)
