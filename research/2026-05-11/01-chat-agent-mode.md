# VS Code GitHub Copilot — Chat & Agent Mode Research Brief

**Date:** 2026-05-11
**Author:** Research subagent (internal-rnd)
**Scope:** Current (May 2026) state of GitHub Copilot in VS Code, with focus on chat, agent mode, custom agents, MCP, hooks, plugins, model picker, the standalone Copilot CLI, and gaps vs. Claude Code.
**Cadence note:** VS Code switched to **weekly stable releases** in 2026; v1.116–v1.119 all shipped between mid-April and 6 May 2026. The most recent stable at time of writing is **v1.119 (released 2026-05-06)**.

---

## TL;DR

1. **Agent mode is GA and architecturally close to Claude Code.** Three personas (`Agent`, `Plan`, `Ask`), three permission tiers (`Default Approvals`, `Bypass Approvals`, `Autopilot`). The agent edits files, runs terminal commands, installs deps, drives an integrated browser, invokes MCP/built-in tools — all surfaced as inline diffs with Keep/Undo and per-turn checkpoints.
2. **Claude Code's full surface area has Copilot equivalents:** custom agents (`.agent.md` + YAML frontmatter), agent skills (`SKILL.md` in `.github/skills/`, `.claude/skills/`, or `.agents/skills/`), 8 hook lifecycle events matching Claude 1:1, MCP servers (`.vscode/mcp.json` with sandboxing), and agent plugins (`plugin.json` bundles via marketplaces). VS Code 1.110+ explicitly reads `.claude/settings.json`, `.claude/skills/`, `CLAUDE.md`, and Claude-style marketplaces — most existing Claude Code customisations work as-is.
3. **Subagents are real but capped.** `chat.subagents.allowInvocationsFromSubagents` (default `false`) gates nesting up to depth 5; `agents:` frontmatter controls callees; `runSubagent` is the primitive; CLI-only `/fleet` is the one-line parallel orchestrator.
4. **Model picker is rich:** ~20 models across OpenAI (GPT-4.1 → GPT-5.5, **nano excluded from agent mode**), Anthropic (Haiku 4.5, Sonnet 4.5/4.6, Opus 4.5/4.6/4.7), Google (Gemini 2.5/3/3.1), xAI Grok, plus BYOK to Ollama/OpenRouter/Foundry. Subagent model can't exceed parent's cost tier.
5. **Biggest gaps vs. Claude Code are operational, not capability-based:** no direct equivalent of Claude Code's `Task` tool with arbitrary depth and live in-conversation results; plugin marketplace is GitHub-centric; **per-token billing flips on 2026-06-01**, making token-efficient skill design materially more important.

---

## 1. Copilot Agent Mode — invocation, autonomy, capabilities

### Invocation
- **Open Chat view:** ⌃⌘I (macOS) / Ctrl+Alt+I (Win/Linux). Switch to agent persona via the agent picker dropdown (`⇧⌘I` / Ctrl+Shift+I switches to agents).
- **Quick Chat:** ⇧⌥⌘L / Ctrl+Shift+Alt+L.
- **Inline Chat:** ⌘I / Ctrl+I.
- **Model picker:** ⌥⌘. / Ctrl+Alt+.
  ([Cheat sheet](https://code.visualstudio.com/docs/copilot/reference/copilot-vscode-features))

### Built-in personas
Three personas ship by default ([agents overview](https://code.visualstudio.com/docs/copilot/agents/overview)):
- **Agent** — "autonomously plans and implements changes across files, runs terminal commands, and invokes tools."
- **Plan** — structures a step-by-step plan first; delegates research to a dedicated **Explore** subagent (read-only; configurable model via `chat.exploreAgent.defaultModel`).
- **Ask** — answers questions without modifying files (read-only).

### What it can do
- Multi-file edits with **inline diffs in the chat thread** (April 2026), Keep/Undo per edit, and **checkpoint rollback** at any prior turn.
- **Run terminal commands**, install deps, run build scripts; read from and write to existing foreground terminals (April 2026).
- **Drive the integrated browser** (`workbench.browser.enableChatTools`) via `openBrowserPage`, `navigatePage`, `readPage`, `screenshotPage`, `clickElement`, `hoverElement`, `dragElement`, `typeInPage`, `handleDialog`, `runPlaywrightCode` — pages run in private, in-memory sessions ([v1.110](https://code.visualstudio.com/updates/v1_110)).
- **Read images and binary files natively** (hex-dump fallback) — v1.112.

### Permission / approval flow
Three tiers, set per session via `chat.permissions.default` ([overview](https://code.visualstudio.com/docs/copilot/agents/overview)):
- **Default Approvals** — read-only/safe tools auto-approved; everything else prompts.
- **Bypass Approvals** — auto-approves all tool invocations.
- **Autopilot (Preview)** — auto-approves AND auto-responds to clarifying questions. Setting: `chat.autopilot.enabled`. Slash commands: `/autoApprove` / `/yolo` to enable, `/disableAutoApprove` / `/disableYolo` to disable.

Terminal sandboxing (`chat.tools.terminal.sandbox.enabled`, macOS/Linux) provides additional isolation: trusted-domain network whitelist via `allowTrustedDomains`. v1.119 added `chat.agent.sandbox.enabled` (org-managed) with `allowNetwork` mode plus `chat.agent.allowedNetworkDomains` / `chat.agent.deniedNetworkDomains` for the **agent** sandbox (separate from terminal sandbox).

The docs are explicit about the trade-off: "Global auto approve skips all tool confirmation prompts, letting the agent run tools and terminal commands without waiting for your approval. … Make sure you understand the security implications before enabling it and consider using terminal sandboxing for additional protection." ([v1.110](https://code.visualstudio.com/updates/v1_110))

### Steering, queuing, forking
- **Mid-conversation steering:** send a follow-up while a request is running to redirect.
- **Queueing:** queue additional requests during a long agent run.
- **Fork sessions:** `/fork` clones full history; hover any prior request and "Fork Conversation" branches from that checkpoint ([v1.110](https://code.visualstudio.com/updates/v1_110)).
- **Inline Chat → existing agent session:** inline chat now queues into an active agent session if files have already changed, preserving context.

### Session memory & context
- **Session Memory:** Plans persist across turns and are accessible during compaction.
- **Context compaction:** `/compact [optional instructions]` or context-window control's "Compact Conversation"; works for local, background, and Claude agent sessions.
- **Memory persistence:** `github.copilot.chat.tools.memory.enabled` keeps repo-level memory across runs.

### Auto-approval lists (v1.108)
Auto-approval extended to: `git ls-files`, safe git subcommands, `rg`, `sed`, `npm/pnpm/yarn` scripts. Per-session and per-workspace allow lists. Commands are kept out of shell history when shell integration is enabled (`chat.tools.terminal.preventShellHistory`).

---

## 2. Copilot Chat in VS Code today

### Chat surfaces
- **Chat view** (sidebar) — primary surface; shows messages, references, tool calls, diffs.
- **Quick Chat** — popup overlay.
- **Inline Chat** — inside the editor or terminal; affordances configurable (`inlineChat.affordance`: off/editor/gutter; `inlineChat.renderMode` for hover mode).
- **Edits view** — note: as of v1.110, **Edit mode is hidden by default** (`chat.editMode.hidden`) because Agent mode now covers everything Edit mode did. Ask mode is now backed by custom-agent definitions.

### Default slash commands ([cheat sheet](https://code.visualstudio.com/docs/copilot/reference/copilot-vscode-features))
- **Code helpers:** `/doc`, `/explain`, `/fix`, `/tests`, `/setupTests`, `/new`, `/newNotebook`, `/init`, `/plan`, `/search`, `/startDebugging`.
- **Session:** `/clear`, `/compact`, `/fork`, `/debug`, `/troubleshoot`.
- **Customisation config:** `/agents`, `/hooks`, `/instructions`, `/prompts`, `/skills`.
- **AI-drafted artifacts:** `/create-prompt`, `/create-instruction`, `/create-skill`, `/create-agent`, `/create-hook`.
- **Auto-approval:** `/yolo` or `/autoApprove`, `/disableYolo` / `/disableAutoApprove`.
- **Experimental (April 2026):** `/chronicle`, `/chronicle:standup`, `/chronicle:tips`, `/remote on|off`.
- **User-defined:** `/<skill>`, `/<prompt>`, `/<mcp-server>.<prompt>`.

### Chat participants (`@`)
- `@github` — GitHub repos/issues/PRs/skills.
- `@terminal` — questions about the integrated terminal/shell.
- `@vscode` — questions about VS Code features/settings/APIs.

### Chat variables / tools (`#`) — selected highlights
~40 built-in tools, grouped in the cheat sheet by family: **agent** (`#agent`, `#agent/runSubagent`, `#todos`), **browser** (9+ tools incl. Playwright), **edit** (`#edit/createFile`, `editFiles`, `editNotebook`, `createDirectory`), **execute** (`runInTerminal`, `getTerminalOutput`, `createAndRunTask`, `runNotebookCell`), **search** (`codebase`, `fileSearch`, `textSearch`, `usages`, `changes`, `listDirectory`), **read** (`readFile`, `terminalLastCommand`, `terminalSelection`, notebook output), **GitHub** (`#githubRepo`, `#githubTextSearch`), **vscode** (`installExtension`, `runCommand`, `VSCodeAPI`, `askQuestions`), **web** (`#web/fetch`), plus context primitives `#file`, `#selection`, `#codebase`, `#problems`.

---

## 3. Agentic chains: tools, MCP, shells, subagents

### MCP server support (mature)
- **Workspace config:** `.vscode/mcp.json`. **User config:** "MCP: Open User Configuration" command. **Dev container:** `customizations.vscode.mcp` block in `devcontainer.json`.
- **Schema:**
  ```json
  {
    "servers": {
      "name": {
        "type": "stdio" | "http",
        "command": "npx",
        "args": ["-y", "@scope/mcp-server"],
        "url": "https://api.example.com/mcp",      // http only
        "sandboxEnabled": true,
        "sandbox": {
          "filesystem": { "allowWrite": ["${workspaceFolder}"] },
          "network":    { "allowedDomains": ["api.example.com"] }
        },
        "env": { "...": "..." },
        "envFile": ".env"
      }
    },
    "inputs": [ /* prompted secrets */ ]
  }
  ```
- **Predefined variables:** `${workspaceFolder}`, `${userHome}`.
- **Sandboxing:** macOS/Linux only for stdio; auto-approves tool calls inside the sandbox.
- **First-run trust dialog;** `MCP: Reset Trust` to revoke.
- **2026 enhancements:**
  - **MCP Apps** — interactive UI components rendered in chat (forms, lists, visualizations).
  - **Auto-discovery** — `chat.mcp.discovery.enabled` reads Claude Desktop and other apps' configs.
  - **Auto-start** — `chat.mcp.autoStart` (Experimental) restarts servers on config change.
  - **Elicitation UI** — MCP servers requesting info now use the Ask Questions carousel.
  - **Enable/disable toggle** without uninstalling, global and per-workspace.
  - **MCP server child processes fully terminated** when sessions end (CLI v1.0.43 security patch).

### Subagents (`runSubagent`, `/fleet`) — [docs](https://code.visualstudio.com/docs/copilot/agents/subagents)
Each subagent runs in its own context window; only the final result returns to the parent. Default depth = 1; set `chat.subagents.allowInvocationsFromSubagents = true` to nest **up to depth 5**. Model priority: explicit `runSubagent` param → agent frontmatter `model` → main model. **Subagent model "cannot exceed the cost tier of the main model."** Custom agents restrict callees via `agents:` frontmatter (`*` = all, `[]` = none, explicit list incl. self for recursion). **CLI-only `/fleet`** decomposes a request and dispatches concurrent agents in one step — VS Code agent mode requires a hand-written coordinator that calls `runSubagent` itself.

### External tools / agents
- **MCP servers** are the canonical extension point.
- **Plugins** (see §6) can bundle MCP, hooks, agents, skills, slash commands together.
- **Hooks** can run arbitrary shell commands at lifecycle events (also §6).
- **`/troubleshoot`** skill analyzes agent debug logs in-conversation.
- **Agent Debug Panel (Preview)** — Command Palette: "Developer: Open Agent Debug Panel" — real-time view of chat events, customization loading, system prompts, tool calls. Settings: `github.copilot.chat.agentDebugLog.enabled`, `github.copilot.chat.agentDebugLog.fileLogging.enabled`. Debug logs persist locally across sessions and can be exported/imported (50 MB warning threshold).

---

## 4. Model picker — supported models (May 2026)

From [supported-models docs](https://docs.github.com/en/copilot/reference/ai-models/supported-models):

- **OpenAI:** GPT-4.1, GPT-5 mini, GPT-5.2, GPT-5.2-Codex, GPT-5.3-Codex, GPT-5.4, GPT-5.4 mini, **GPT-5.4 nano (excluded from agent mode)**, GPT-5.5.
- **Anthropic:** Claude Haiku 4.5, Sonnet 4.5/4.6, Opus 4.5/4.6, **Opus 4.6 fast (preview)**, Opus 4.7.
- **Google:** Gemini 2.5 Pro, **Gemini 3 Flash (preview)**, **Gemini 3.1 Pro (preview)**.
- **Other:** xAI Grok Code Fast 1; Raptor mini and Goldeneye (fine-tuned GPT-5 family, preview).

**Platform availability:** VS Code Chat exposes all of the above plus an "Auto" router. Copilot CLI ships a narrower set (GPT-5 mini, GPT-5.3-Codex, GPT-5.4, GPT-5.4 mini, Haiku 4.5, **Sonnet 4.6 default**, Gemini 2.5 Pro). GitHub.com Cloud Agent prioritises GPT-5.3-Codex, GPT-5.4, Sonnet 4.6.

**Model picker UX (v1.110)** — "Auto" pinned top, featured/recent (≤4), collapsible "Other models" with search filter, rich hover, unavailable models greyed-out. **v1.119** adds `github.copilot.chat.agent.modelDetails.enabled` (default on) so CLI and Claude-agent responses surface the resolved model name and multiplier ("Auto" → e.g. "Claude Sonnet 4.6").

**BYOK (April 2026):** extended to Free/Pro/Business/Enterprise. Supported providers: OpenRouter, Microsoft Foundry, Google, Anthropic, OpenAI, Ollama, "and others." Admin group policies govern agent domain access.

**Billing change:** **2026-06-01** Copilot moves from request-based to **usage-based per-token billing**. Internal infra is in place since v1.119; user-visible dashboard pending.

---

## 5. Standalone Copilot CLI (`copilot` binary)

### Latest version
**`@github/copilot` v1.0.44** (published 2026-05-08). 273 total releases.
([npm](https://www.npmjs.com/package/@github/copilot) — page was 403 for our fetcher but version verified via the [GitHub releases](https://github.com/github/copilot-cli/releases) and search reflection.)

### General availability
GA announcement: **2026-02-25** — generally available for all Copilot subscribers. Default model: Claude Sonnet 4.5 (1× quota multiplier) initially; Sonnet 4.6 by latest CLI release.

### Install
```bash
# All platforms
npm install -g @github/copilot          # requires Node.js 22+

# Windows
winget install GitHub.Copilot

# macOS / Linux
brew install copilot-cli
curl -fsSL https://gh.io/copilot-install | bash
```
Prereleases via `@prerelease` (npm/Homebrew) or `GitHub.Copilot.Prerelease` (winget). On Windows, **PowerShell v6+** required.

### Authentication
- First launch → `/login` slash command (browser flow).
- Or env vars: `COPILOT_GITHUB_TOKEN`, `GH_TOKEN`, `GITHUB_TOKEN` (fine-grained PATs with "Copilot Requests" permission).

### Headless / programmatic mode (key for internal-rnd bridge)
```bash
# Headless single prompt
copilot -p "Summarize this week's commits" --allow-tool='shell(git)'

# Pipe input
./gen-script.sh | copilot

# Full automation
copilot --autopilot --max-autopilot-continues 20 -p "Fix all failing tests"

# Granular permissions
copilot --allow-all-tools \
        --deny-tool='shell(rm)' \
        --deny-tool='shell(git push)'

# ACP (Agent Client Protocol) for IDE/IDE-like integration
copilot --acp                         # stdio
copilot --acp --port 8080             # TCP

# Attach files in non-interactive mode
copilot -p "Review this design" --attachment ./design.png
```

### Custom providers (LiteLLM-style)
```bash
COPILOT_PROVIDER_BASE_URL=https://api.example.com/v1 \
COPILOT_PROVIDER_TYPE=openai \
COPILOT_PROVIDER_API_KEY=sk-... \
COPILOT_MODEL=gpt-5.4 \
copilot
```
Provider must support tool calling and streaming.

### Slash commands inside CLI
`/feedback`, `/model`, `/allow-all`, `/yolo`, `/autoApprove`, `/disableAutoApprove`, `/mcp`, `/compact`, `/context`, `/login`, `/user list`, `/user switch`, `/update`, `/agents`, `/hooks`, `/skills`, `/plan`, `/review`, `/security-review`, `/troubleshoot`, `/fleet`, `/remote on|off`, `/experimental`, `/init`, `/memory`, plus all custom skills.

### Plan / Autopilot toggles
- **Shift+Tab** rotates through Ask → Plan → Autopilot.
- Autopilot runs to completion without per-step confirmation.

### `/fleet` — parallel sub-agents
CLI-exclusive orchestrator. Example:
```
/fleet Add unit tests to src/auth.py, src/billing.py, and src/notifications.py
```
Splits work across N concurrent subagents on independent files.

### Recent CLI features (v1.0.40 → v1.0.44)
- **v1.0.41:** auto-installed shell completions (bash/zsh/fish); **experimental MCP Tasks** (non-blocking background agents); extensions load in `-p` mode; `--attachment` for files/images in non-interactive mode.
- **v1.0.43:** Auto mode uses **server-side model routing**; RCE security patch; **MCP child processes fully terminated** on session end.
- **v1.0.44:** Multi-skill mid-input slash commands; **`userPromptSubmitted` hooks can short-circuit the LLM**; faster `/user list|switch`; `prerelease` arg on `copilot update`.

### LSP, permissions, known limits
LSP config: `~/.copilot/lsp-config.json` or `.github/lsp.json`. Trusted-directory prompt on launch. Tool denial flags take precedence over allow flags. Org-level MCP-server policies are **not** currently enforced in CLI. Inline feedback can reject a tool call without halting the session.

---

## 6. 2026-specific extensibility — agents, skills, hooks, plugins, AGENTS.md

### Custom agents — `.agent.md`
([custom-agents docs](https://code.visualstudio.com/docs/copilot/customization/custom-agents))

**Locations (search order):**
- Workspace: `.github/agents/`, `.claude/agents/`
- User: `~/.copilot/agents/`

**Format:** Markdown body + YAML frontmatter. Required field: `description`. All other fields optional.

```yaml
---
name: feature-builder
description: Plans, implements, and reviews a feature end-to-end.
tools: ['agent', 'edit/*', 'execute/runInTerminal', 'mcp-server-name/*']
model: ['Claude Opus 4.7', 'Claude Sonnet 4.6']     # priority order
agents: ['Researcher', 'Implementer', 'Reviewer']    # restricts subagents
user-invocable: true
disable-model-invocation: false
argument-hint: "<feature-name>"
target: vscode                                       # or github-copilot
hooks:                                               # agent-scoped
  PostToolUse:
    - { type: command, command: "./scripts/format.sh", timeout: 30 }
handoffs:
  - label: "Hand off to Reviewer"
    agent: Reviewer
    prompt: "Review the changes I just made."
    send: true
---
You are the Feature Builder. Coordinate research → implementation → review.
Reference tools as #tool:web/fetch when you need them.
```

**Notes:**
- `infer` is **deprecated** — use `user-invocable` + `disable-model-invocation`.
- `.chatmode.md` files are **deprecated** — rename to `.agent.md`.
- "If a given tool is not available when using the custom agent, it is ignored" (no error).
- When a tool conflicts between agent and prompt file, **prompt file wins**.
- `/create-agent` uses AI to draft an agent from a description.
- `mcp-servers` field is **GitHub-Copilot-target only** (not VS Code).

### Agent skills — `SKILL.md`
([agent-skills docs](https://code.visualstudio.com/docs/copilot/customization/agent-skills))

**Locations (project / personal, all auto-discovered):**
- Project: `.github/skills/`, `.claude/skills/`, `.agents/skills/`
- Personal: `~/.copilot/skills/`, `~/.claude/skills/`, `~/.agents/skills/`
- Custom: `chat.agentSkillsLocations` setting.
- Monorepo: `chat.useCustomizationsInParentRepositories` walks up to parent repo root.

**Schema:**
```yaml
---
name: webapp-testing                # required, lowercase + hyphens, ≤64 chars
description: Use when testing a web app via Playwright.   # required, ≤1024 chars
argument-hint: "<URL or page name>"
user-invocable: true                # default true
disable-model-invocation: false     # default false
context: fork                       # experimental — runs in subagent context
---
Detailed instructions for the agent…
```

**Loading model (3-stage):** name+description → full body when relevant → referenced files only when cited.

**Constraints:**
- Directory name must match `name` exactly.
- Invalid characters → silent failure to load.
- Namespace prefixes (`myorg/skill-name`) cause loading failures in plugin-distributed skills.
- Setting: `github.copilot.chat.skillTool.enabled` (forked-context experimental).

**Open standard:** Agent Skills follows Anthropic's open spec — works in **GitHub Copilot, Claude Code, Cursor, Codex, Gemini CLI**.

### Hooks
([hooks docs](https://code.visualstudio.com/docs/copilot/customization/hooks))

**Eight lifecycle events** (matches Claude Code 1:1):
1. `SessionStart`
2. `UserPromptSubmit`
3. `PreToolUse`
4. `PostToolUse`
5. `PreCompact`
6. `SubagentStart`
7. `SubagentStop`
8. `Stop`

**File locations (precedence order):**
- Workspace: `.github/hooks/*.json`, `.claude/settings.json`, `.claude/settings.local.json`
- User: `~/.copilot/hooks`, `~/.claude/settings.json`
- Custom-agent scope: `hooks` field in `.agent.md` frontmatter
- Plugin: `hooks.json` or `hooks/hooks.json`

**Definition:**
```json
{
  "hooks": {
    "PreToolUse": [{
      "type": "command",
      "command": "./scripts/audit.sh",
      "windows": "powershell -File scripts\\audit.ps1",
      "linux": "./scripts/audit-linux.sh",
      "osx": "./scripts/audit-mac.sh",
      "cwd": "tools",
      "env": { "AUDIT_LEVEL": "strict" },
      "timeout": 30
    }]
  }
}
```

**Common stdin payload:** `timestamp`, `cwd`, `sessionId`, `hookEventName`, `transcript_path`. Plus per-event extras (`tool_name`, `tool_input`, `tool_response` for tool hooks; `prompt` for `UserPromptSubmit`; `agent_id`/`agent_type` for subagent hooks).

**Output control:**
- Exit `0` → success, parse JSON. Exit `2` → block + show to model. Other → non-blocking warning.
- JSON: `{ "continue": bool, "stopReason": "...", "systemMessage": "..." }`
- `PreToolUse` extras: `hookSpecificOutput.permissionDecision`: `"allow" | "deny" | "ask"`, with `permissionDecisionReason`, `updatedInput`, `additionalContext`.

**Settings:**
- `chat.hookFilesLocations` — map of paths → bool to add/disable.
- `chat.useCustomAgentHooks` — required to enable agent-scoped hooks.

**Limitations:**
- **Preview** — format may change.
- "Organizations might have disabled hooks usage via enterprise policies."
- Default timeout 30s.
- VS Code **ignores matcher syntax** from Claude Code configs (filter via your script instead).
- Tool input field naming differs (camelCase vs snake_case across tools).

### Agent plugins
([plugin docs](https://github.com/microsoft/vscode-docs/blob/main/docs/copilot/customization/agent-plugins.md))

**What:** prepackaged bundle of slash commands, agent skills, custom agents, hooks, MCP servers (and CLI also includes LSP configs).

**Manifest:** `plugin.json` at root.
- Required: `name` (kebab-case, ≤64 chars).
- Optional: `description`, `version`, `author`, `skills`, `agents`, `hooks`, `mcpServers`, `lspServers` (CLI).

**Default marketplaces:** `copilot-plugins`, `awesome-copilot`. Plus user-added Claude-style: `claude-code-plugins`, `claudeforge-marketplace`.

**Settings:**
- `chat.plugins.enabled`
- `chat.plugins.marketplaces` (kebab `owner/repo`, HTTPS, SSH, file URI)
- `chat.pluginLocations` (local path map)
- `extensions.autoUpdate` (auto-update plugins; npm/pypi require approval)

**Install:**
- Extensions view → search `@agentPlugins`
- "Chat: Install Plugin From Source" with Git URL
- CLI: `/plugin install <name>`

**Enterprise (CLI, public preview 2026-05-06):** admins distribute managed plugins org-wide.

### AGENTS.md spec
([changelog 2025-08-28](https://github.blog/changelog/2025-08-28-copilot-coding-agent-now-supports-agents-md-custom-instructions/), [agents.md spec site](https://agents.md/))

- **Open spec** (not Copilot-proprietary). README-for-agents.
- **Search behaviour:** single root `AGENTS.md` or nested per-folder. v1.112 added parent-repo discovery (`chat.useCustomizationsInParentRepositories`) for monorepos with the project beneath the `.git` root.
- **Recognised companion files (all loaded as customisation context):** `copilot-instructions.md`, `AGENTS.md`, `CLAUDE.md`, instruction files, prompt files, custom agents, skills, hooks.

### Cloud / custom agents at org scope
- `.github/agents/<name>.md` — repo level
- `/agents/<name>.md` in `.github-private` — org / enterprise level
- Custom agents work uniformly across **VS Code, JetBrains, Eclipse, Xcode, GitHub.com, Copilot CLI**.

### Third-party agents (Claude Agent SDK, OpenAI Codex)
([third-party-agents docs](https://code.visualstudio.com/docs/copilot/agents/third-party-agents))

**Claude Agent (since v1.109, Jan 2026):**
- Setting: `github.copilot.chat.claudeAgent.enabled` (org-managed).
- Powered by Anthropic's official **Claude Agent SDK**.
- Carries Claude-specific commands: `/agents`, `/hooks`, `/memory`, `/init`, `/pr-comments`, `/review`, `/security-review`.
- Permission modes: "Edit automatically", "Request approval", "Plan".

**OpenAI Codex (since v1.109):**
- Requires the OpenAI Codex extension. **Sign-in with Copilot Pro+**, Pro, Business, or Enterprise.
- Local sessions in editor; cloud sessions via Pro+ subscription.
- Appears automatically in Agent Sessions view once installed.

**ACP (Agent Client Protocol) — public preview 2026-01-28:** Copilot CLI implements ACP (`copilot --acp`), making the CLI usable by any ACP-compatible client (Zed, Aider, custom IDEs). This is the cross-vendor wire protocol.

### Other 2026 surfaces worth knowing about
- **VS Code Agents application (Insiders, v1.119):** standalone agent-first desktop app + web client at **insiders.vscode.dev/agents**. Currently supports Copilot CLI, Copilot Cloud, Claude agent. Setting: `sessions.developerJoy.enabled`.
- **OpenTelemetry tracing (v1.119):** `github.copilot.chat.otel.enabled` + `github.copilot.chat.otel.otlpEndpoint`. Emits GenAI-semantic-convention spans (`invoke_agent` → `chat`, `execute_tool`, `execute_hook` children) with token-usage breakdown including cache reads/creations.
- **Background todo agent (v1.119):** `github.copilot.chat.agent.backgroundTodoAgent.enabled` — small model maintains the todo list while main model focuses on work.
- **Agent-browser interaction (v1.119):** agents can ask for tab access on demand instead of being pre-granted.

---

## 7. Honest gap analysis — Copilot vs. Claude Code

### Where Copilot **CAN'T do** what Claude Code can
- **`Task`/`Agent` tool with arbitrary depth + in-conversation results** → closest is `runSubagent` + `agents` frontmatter + CLI-only `/fleet`. Default depth 1, capped at 5; subagent model cannot exceed parent cost tier; main agent decides delegation by default.
- **Free-form custom slash commands that just exec a script** (e.g. `/wrap-up`) → Copilot slash commands must be backed by a prompt, skill, or agent. Workaround: define as a skill or use a hook.
- **In-conversation streaming of arbitrary tool output without MCP** → all extension paths route through MCP servers, plugins, or built-in tools, adding boilerplate vs. Claude Code's in-process tools.
- **Low-overhead `--output-format stream-json` from CLI** → `copilot -p` is closest; `--acp` may suffice but not verified. **[UNVERIFIED]**.
- **User-defined project-memory schema** like `.claude/projects/<slug>/memory/MEMORY.md` → `github.copilot.chat.tools.memory.enabled` exists but the data model is fixed; use `AGENTS.md`/`CLAUDE.md` as a thin proxy.
- **`BashOutput`-style polling of a long-running background process** (Monitor pattern) → `#execute/runInTerminal` + `#execute/getTerminalOutput` exist but the polling/notification surface differs; hooks can fire on completion.
- **First-class deferred-tool resolution** (the `ToolSearch` pattern in this very prompt) → not present; closest is skill auto-load + on-demand MCP discovery.
- **Sandbox-aware "git-cli-bridge" RPC pattern** (push request to `ai-bridge-<user>` repo, GitHub Actions runs the CLI, pull response on orphan branch) → would need to be built on plugins + Actions; not provided.

Free-tier wash: both Claude Code and Copilot Free now exist for individuals.

### Where Copilot **does better than Claude Code today**
- **Native multi-model picker UX** — Auto routing + named selection across 20+ models, 4+ vendors, in one UI. Claude Code is Claude-only out of the box.
- **Marketplace + plugin distribution** — `@agentPlugins` Extensions tab, two default marketplaces, enterprise managed-plugins channel. Claude Code has no comparable discovery surface.
- **Integrated browser as a first-class agent tool** — 9+ browser tools incl. Playwright code execution + private in-memory sessions. Claude Code requires manual Puppeteer wiring.
- **OpenTelemetry traces out of the box** (v1.119) with cache-token breakdown. Claude Code needs custom hooks.
- **Cloud agent → PR workflow** — assign GitHub Issue to Copilot, get a PR back. No Claude Code equivalent.
- **`/fleet` one-line parallel decomposition** in CLI. In Claude Code you write the orchestrator yourself.
- **Inline diffs stream inside the chat thread** (April 2026) — Claude Code surfaces diffs in the editor.
- **Agent Debug Panel + log export/import** — first-class chat-session observability.
- **`/remote on` + GitHub Mobile** approval flow for long-running CLI sessions.
- **Insiders Agents application** — standalone agent-first desktop app + web client at `insiders.vscode.dev/agents`. Claude Code has no shell beyond the terminal.

### Strategic note for the bridge design

The deepest practical asymmetry is that **VS Code 1.110+ explicitly reads Claude Code customisations** (`.claude/settings.json`, `.claude/skills/`, `.claude/agents/`, `CLAUDE.md`, Claude-style plugin marketplaces) — so **most of the existing internal-rnd ecosystem can run unmodified**. The bridge work is mostly: (1) verify `.claude/skills/*/SKILL.md` satisfies Copilot's stricter rules (kebab-case, no namespace prefixes, ≤1024-char `description`, ≤64-char `name`); (2) rename `agents/*.md` → `*.agent.md` (`infer` field is silently ignored, it was deprecated anyway); (3) hooks JSON works, but Copilot **ignores matcher syntax** so move filters into the script body; (4) replace any `Task`/`Agent` calls with `runSubagent` (depth ≤5) or `/fleet` (CLI only); (5) package bob/alf/pa/wiki as `.agent.md` files AND optionally bundle into a `plugin.json` for marketplace distribution; (6) pin `model: ['Claude Opus 4.7', 'Claude Sonnet 4.6']` in agent frontmatter so quality matches the current Claude Code experience.

---

## Working examples

### A. Custom agent that mirrors a `bob`-style executor
File: `.github/agents/bob.agent.md`
```yaml
---
name: bob
description: Autonomous executor — implements features end-to-end after design freeze.
tools:
  - 'edit/*'
  - 'execute/runInTerminal'
  - 'search/*'
  - 'read/*'
  - 'agent'
  - 'runSubagent'
model: ['Claude Opus 4.7', 'Claude Sonnet 4.6']
agents: ['test-architect', 'verification-arbiter', 'integration-flow-testing']
user-invocable: true
disable-model-invocation: false
argument-hint: "<work-package-id>"
hooks:
  PreToolUse:
    - { type: command, command: "./scripts/audit-tool-call.sh", timeout: 10 }
  PostToolUse:
    - { type: command, command: "./scripts/log-tool-result.sh", timeout: 5 }
---
You are bob. Read .progress/contract-map.yaml. Implement the next NEXT_BUILDABLE
work package. Use runSubagent for test-architect and verification-arbiter at the
appropriate gates. Refuse to write outside the frozen contract scope.
```

### B. Hook that blocks dangerous shell commands
File: `.github/hooks/safety.json`
```json
{
  "hooks": {
    "PreToolUse": [{
      "type": "command",
      "command": "node ./scripts/block-dangerous.js",
      "timeout": 5
    }]
  }
}
```
`block-dangerous.js` reads JSON from stdin, inspects `tool_input.command`, and prints either:
```json
{ "hookSpecificOutput": { "permissionDecision": "deny", "permissionDecisionReason": "rm -rf detected" } }
```
or exits 0 to allow.

### C. MCP server in `.vscode/mcp.json` (sandboxed, Linux/macOS)
```json
{
  "servers": {
    "wiki": {
      "type": "stdio",
      "command": "python",
      "args": ["${workspaceFolder}/scripts/wiki_mcp.py"],
      "sandboxEnabled": true,
      "sandbox": {
        "filesystem": { "allowWrite": ["${workspaceFolder}/.wiki"] },
        "network": { "allowedDomains": [] }
      }
    },
    "github": {
      "type": "http",
      "url": "https://api.githubcopilot.com/mcp",
      "headers": { "Authorization": "Bearer ${input:gh_pat}" }
    }
  },
  "inputs": [
    { "id": "gh_pat", "type": "promptString", "password": true,
      "description": "GitHub fine-grained PAT" }
  ]
}
```

### D. Headless Copilot CLI from CI
```bash
copilot --autopilot \
        --max-autopilot-continues 30 \
        --allow-all-tools \
        --deny-tool='shell(rm)' \
        --deny-tool='shell(git push)' \
        --model 'Claude Sonnet 4.6' \
        -p "Run all tests, fix failures, commit on a new branch named copilot/auto-fix-${CI_BUILD_ID}"
```

### E. Plugin manifest skeleton (bundles bob + alf + skills)
```
my-team-plugin/
├── plugin.json          # required, kebab-case `name`
├── agents/              # *.agent.md files
├── skills/              # one folder per skill, each with SKILL.md
├── hooks/hooks.json
└── mcpServers/          # *.json files
```
Distribute by pushing to e.g. `joogy06/skill-factory-plugin`, then add `joogy06/skill-factory-plugin` to `chat.plugins.marketplaces`. ACP mode (`copilot --acp --port 8080`) lets any ACP client (Zed, custom IDE, custom bridge) drive sessions over stdio or TCP.

---

## Open questions / unknowns

1. **`copilot --acp` wire format** — docs describe "streaming updates"; could not pin down whether a Claude-Code-style `--output-format stream-json` equivalent is exposed. **[UNVERIFIED]** — needs hands-on test.
2. **`runSubagent` cost-tier semantics under Auto routing** — "cannot exceed cost tier of main model" but how Auto's tier is computed is undocumented. **[UNVERIFIED]**.
3. **Hook precedence when `.claude/settings.json` AND `.github/hooks/*.json` collide on the same event** — order documented; merge-vs-override behaviour not. **[UNVERIFIED]**.
4. **MCP Apps server-side schema** — components described, but the declaration schema not in fetched pages.
5. **Depth that `chat.useCustomizationsInParentRepositories` walks** above workspace root — not stated.
6. **Token-cost claim of background-todo-agent** (≤20 % savings) — not measured here.
7. **CLI v1.0.44 `userPromptSubmitted` short-circuit JSON shape** — feature mentioned, exact contract not documented in pages I fetched.
8. **Whether `mcp-servers` agent-frontmatter field works for VS Code target** — docs say "GitHub Copilot target only"; sanity-test required.
9. **Model multipliers for usage-based billing post-2026-06-01** — picker shows them, conversion table not yet public.
10. **Insiders Agents app mobile support** — search results imply it, the docs page does not. **[UNVERIFIED]**.
11. **Whether Claude Agent SDK exposed via `github.copilot.chat.claudeAgent.enabled` ships the same `Task` tool surface** as this codebase — implied but not enumerated.

---

## Sources

Primary docs (code.visualstudio.com):
- [Use agent mode in VS Code (`/docs/copilot/chat/chat-agent-mode`)](https://code.visualstudio.com/docs/copilot/chat/chat-agent-mode)
- [Using agents in Visual Studio Code (`/docs/copilot/agents/overview`)](https://code.visualstudio.com/docs/copilot/agents/overview)
- [Subagents in Visual Studio Code (`/docs/copilot/agents/subagents`)](https://code.visualstudio.com/docs/copilot/agents/subagents)
- [Third-party agents in Visual Studio Code (`/docs/copilot/agents/third-party-agents`)](https://code.visualstudio.com/docs/copilot/agents/third-party-agents)
- [Copilot CLI sessions in Visual Studio Code (`/docs/copilot/agents/copilot-cli`)](https://code.visualstudio.com/docs/copilot/agents/copilot-cli)
- [Use the VS Code Agents application Insiders (`/docs/copilot/agents-app`)](https://code.visualstudio.com/docs/copilot/agents-app)
- [Custom agents in VS Code (`/docs/copilot/customization/custom-agents`)](https://code.visualstudio.com/docs/copilot/customization/custom-agents)
- [Use Agent Skills in VS Code (`/docs/copilot/customization/agent-skills`)](https://code.visualstudio.com/docs/copilot/customization/agent-skills)
- [Agent hooks in Visual Studio Code Preview (`/docs/copilot/customization/hooks`)](https://code.visualstudio.com/docs/copilot/customization/hooks)
- [Add and manage MCP servers in VS Code (`/docs/copilot/customization/mcp-servers`)](https://code.visualstudio.com/docs/copilot/customization/mcp-servers)
- [GitHub Copilot in VS Code cheat sheet (`/docs/copilot/reference/copilot-vscode-features`)](https://code.visualstudio.com/docs/copilot/reference/copilot-vscode-features)
- [Multi-Agent Development blog (2026-02-05)](https://code.visualstudio.com/blogs/2026/02/05/multi-agent-development)
- [How VS Code Builds with AI (2026-03-13)](https://code.visualstudio.com/blogs/2026/03/13/how-VS-Code-Builds-with-AI)
- [VS Code 1.108 release notes (December 2025 / January 2026)](https://code.visualstudio.com/updates/v1_108)
- [VS Code 1.110 release notes (February 2026)](https://code.visualstudio.com/updates/v1_110)
- [VS Code 1.112 release notes (March 2026)](https://code.visualstudio.com/updates/v1_112)
- [VS Code 1.119 release notes (May 2026)](https://code.visualstudio.com/updates/v1_119)

GitHub-source docs (microsoft/vscode-docs):
- [agent-plugins.md (vscode-docs main)](https://github.com/microsoft/vscode-docs/blob/main/docs/copilot/customization/agent-plugins.md)
- [custom-agents.md (vscode-docs main)](https://github.com/microsoft/vscode-docs/blob/main/docs/copilot/customization/custom-agents.md)

GitHub Docs (docs.github.com):
- [Supported AI models in GitHub Copilot](https://docs.github.com/en/copilot/reference/ai-models/supported-models)
- [About GitHub Copilot CLI](https://docs.github.com/copilot/concepts/agents/about-copilot-cli)
- [Installing GitHub Copilot CLI](https://docs.github.com/copilot/how-tos/set-up/install-copilot-cli)
- [About custom agents (cloud)](https://docs.github.com/en/copilot/concepts/agents/cloud-agent/about-custom-agents)
- [About plugins for GitHub Copilot CLI](https://docs.github.com/en/copilot/concepts/agents/copilot-cli/about-cli-plugins)
- [Use chat in IDE](https://docs.github.com/en/copilot/how-tos/use-chat/use-chat-in-ide)

GitHub Changelog (github.blog):
- [GitHub Copilot CLI is now generally available (2026-02-25)](https://github.blog/changelog/2026-02-25-github-copilot-cli-is-now-generally-available/)
- [GitHub Copilot in VS Code v1.109 January Release (2026-02-04)](https://github.blog/changelog/2026-02-04-github-copilot-in-visual-studio-code-v1-109-january-release/)
- [GitHub Copilot in VS Code v1.110 February Release (2026-03-06)](https://github.blog/changelog/2026-03-06-github-copilot-in-visual-studio-code-v1-110-february-release/)
- [GitHub Copilot in VS Code, March Releases (2026-04-08)](https://github.blog/changelog/2026-04-08-github-copilot-in-visual-studio-code-march-releases/)
- [GitHub Copilot in VS Code, April Releases (2026-05-06)](https://github.blog/changelog/2026-05-06-github-copilot-in-visual-studio-code-april-releases/)
- [ACP support in Copilot CLI is now in public preview (2026-01-28)](https://github.blog/changelog/2026-01-28-acp-support-in-copilot-cli-is-now-in-public-preview/)
- [Copilot coding agent now supports AGENTS.md (2025-08-28)](https://github.blog/changelog/2025-08-28-copilot-coding-agent-now-supports-agents-md-custom-instructions/)
- [Manage agent skills with GitHub CLI (2026-04-16)](https://github.blog/changelog/2026-04-16-manage-agent-skills-with-github-cli/)
- [GitHub Copilot now supports Agent Skills (2025-12-18)](https://github.blog/changelog/2025-12-18-github-copilot-now-supports-agent-skills/)

GitHub repos (github.com):
- [github/copilot-cli releases](https://github.com/github/copilot-cli/releases)
- [github/copilot-cli README](https://github.com/github/copilot-cli)
- [github/awesome-copilot](https://github.com/github/awesome-copilot)

Third-party / community:
- [VS Code Weekly: 1.118.0 ships remote CLI control (htek.dev, 2026-04-29)](https://htek.dev/articles/vscode-weekly-2026-04-29)
- [GitHub Copilot CLI Practical Guide 2026 (smartscope.blog)](https://smartscope.blog/en/generative-ai/github-copilot/github-copilot-cli-practical-guide-2026/)
- [Claude Code in VS Code: Extension Setup + Hybrid Workflow (sagnikbhattacharya.com)](https://sagnikbhattacharya.com/blog/claude-code-vscode)

Spec sites:
- [agents.md (open AGENTS.md spec)](https://agents.md/)

npm package metadata (verified via search; npm.com page returned 403 to fetcher):
- `@github/copilot` v1.0.44 published 2026-05-08 ([npmjs.com/package/@github/copilot](https://www.npmjs.com/package/@github/copilot))
