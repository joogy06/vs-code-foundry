# MCP Integration in VS Code GitHub Copilot — Research Brief

**Research date:** 2026-05-11
**Scope:** How Model Context Protocol (MCP) servers integrate with VS Code GitHub Copilot agent mode, with side-by-side comparison to Claude Code.
**Verification level:** Primary docs (code.visualstudio.com, modelcontextprotocol.io, code.claude.com, docs.github.com) cross-checked with VS Code release notes 1.99 → 1.107 and the MCP spec 2025-11-25 changelog. Items not verifiable against primary sources are tagged `[UNVERIFIED]`.

---

## TL;DR

- **Config file:** `.vscode/mcp.json` (workspace, source-controllable) or per-user via `MCP: Open User Configuration`. Top-level key is `servers` (NOT `mcpServers` like Claude/Cursor).
- **Transports:** `stdio`, `http` (Streamable HTTP, recommended), `sse` (deprecated, kept for compatibility).
- **Surfaced primitives:** Tools (auto-callable in agent mode + `#`-mention), Resources (`MCP: Browse Resources`, `Add Context > MCP Resource`, `#`-reference), Prompts (slash commands `/mcp.servername.promptname`), MCP Apps (interactive UI in chat — VS Code 1.96/1.97 timeframe, stable in early 2026).
- **MCP spec supported:** **2025-11-25** as of VS Code 1.107 (Nov 2025); includes Tasks, URL-mode elicitation, OIDC discovery, icons, OAuth Client ID Metadata Documents.
- **Hard tool ceiling:** **128 tools per chat request**. Above that, "virtual tools" auto-group MCP servers (controlled by `github.copilot.chat.virtualTools.threshold`, default 128).
- **Auth:** OAuth 2.1 with Dynamic Client Registration (DCR), built-in for GitHub & Microsoft Entra; env vars + `${input:variableName}` prompts for stdio servers; per-session/workspace/global trust.
- **Discovery:** GitHub MCP Registry (`@mcp` in Extensions view), one-click install via `vscode:mcp/install?<json>` deeplink, `code --add-mcp` CLI, plus extension-contributed servers via `mcpServerDefinitionProviders`.
- **Critical difference vs. Claude Code:** Top-level JSON key (`servers` vs `mcpServers`), config file path (`.vscode/mcp.json` vs `.mcp.json`), and surfacing model (auto in agent mode vs. defer-by-default with optional `alwaysLoad`).

---

## 1. Configuration

### 1.1 File locations and scopes

| Scope | Path | Source-controlled? | Set via |
|---|---|---|---|
| Workspace | `.vscode/mcp.json` | Yes (commit to repo) | Right-click in Extensions view > "Install in Workspace", or hand-edit |
| User | Profile-specific path (managed by VS Code; not a fixed file you edit) | No | Command Palette > `MCP: Open User Configuration`, or `code --add-mcp '<json>'` |
| Auto-discovered | `~/.cursor/mcp.json`, Claude Desktop config, etc. | n/a | Setting `chat.mcp.discovery.enabled` ([UNVERIFIED] — referenced in third-party blogs but not in current official docs page) |
| Extension-contributed | Programmatic via `vscode.lm.registerMcpServerDefinitionProvider` | Bundled in extension | Extension API |

The `settings.json` `mcp` key existed in earlier previews but the current canonical location for hand-edited user config is the file opened by `MCP: Open User Configuration`. VS Code surfaces IntelliSense + JSON schema validation for both locations.

### 1.2 Exact JSON schema

Top-level structure:

```jsonc
{
  "$schema": "https://json.schemastore.org/mcp.json",  // [UNVERIFIED] — schema URL, IntelliSense works regardless
  "inputs": [
    {
      "type": "promptString",
      "id": "github-pat",
      "description": "GitHub personal access token",
      "password": true
    }
  ],
  "servers": {
    "<server-id>": { /* server config — see below */ }
  }
}
```

#### Stdio server fields

| Field | Required | Type | Notes |
|---|---|---|---|
| `type` | optional | `"stdio"` | Inferred when `command` is set |
| `command` | yes | string | Executable name or absolute path |
| `args` | no | string[] | CLI args |
| `env` | no | object | Env-var map; values can use `${input:...}` |
| `envFile` | no | string | Path to `.env` file |
| `cwd` | no | string | Working dir |
| `sandboxEnabled` | no | boolean | Restrict file/network access |
| `sandbox` | no | object | `{ filesystem: { allowWrite, denyRead }, network: { allowedDomains } }` |
| `dev` | no | object | `{ watch: "src/**/*.ts", debug: { type: "node" \| "debugpy" } }` |
| `gallery` | no | string | Used by GitHub MCP Registry installs |

#### HTTP / SSE server fields

| Field | Required | Type | Notes |
|---|---|---|---|
| `type` | yes | `"http"` or `"sse"` | `http` = Streamable HTTP (recommended); `sse` is the deprecated 2024-11-05 transport |
| `url` | yes | string | Full server URL (e.g., `https://api.example.com/mcp`) |
| `headers` | no | object | Custom HTTP headers; values can use `${input:...}` |

#### Real example — a hybrid config

```json
{
  "inputs": [
    { "type": "promptString", "id": "openai-key", "description": "OpenAI API key", "password": true }
  ],
  "servers": {
    "github": {
      "type": "http",
      "url": "https://api.githubcopilot.com/mcp"
    },
    "playwright": {
      "command": "npx",
      "args": ["-y", "@microsoft/mcp-server-playwright"]
    },
    "memory": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-memory"]
    },
    "pa-server": {
      "type": "stdio",
      "command": "$HOME/.claude/skills/pa/server/pa_server.py",
      "env": { "PA_DB_PATH": "${workspaceFolder}/.pa.db" },
      "dev": { "watch": "**/*.py", "debug": { "type": "debugpy" } }
    },
    "openai-tools": {
      "type": "stdio",
      "command": "uvx",
      "args": ["openai-mcp-server"],
      "env": { "OPENAI_API_KEY": "${input:openai-key}" }
    }
  }
}
```

### 1.3 Variable substitution

`${input:<id>}` references entries in the `inputs` array (prompted on first use, cached in VS Code's secret storage). Standard VS Code variables are also resolved: `${workspaceFolder}`, `${userHome}`, `${env:VAR_NAME}`, `${cwd}`, etc.

### 1.4 CLI / deeplink installation

```bash
# Add to user profile via CLI:
code --add-mcp '{"name":"my-server","command":"uvx","args":["mcp-server-fetch"]}'

# Deeplink (one-click install button on a webpage):
vscode:mcp/install?<URL-encoded-JSON-config>
# Example payload: {"name":"test","type":"http","url":"https://my-domain/mcps/test"}
```

A consent prompt is always shown before the server is installed. Tools at `vscodemcp.com` and `merill/vscode-mcp-install-link-creator` generate these buttons.

### 1.5 Extension-contributed servers (programmatic)

Extensions declare in `package.json`:

```json
{
  "contributes": {
    "mcpServerDefinitionProviders": [
      { "id": "exampleProvider", "label": "Example MCP Server Provider" }
    ]
  }
}
```

…then register at runtime with `vscode.lm.registerMcpServerDefinitionProvider`. Returns `McpStdioServerDefinition` or `McpHttpServerDefinition`. `resolveMcpServerDefinition` is the hook for OAuth/credential setup.

---

## 2. Transports

### 2.1 Supported transports (current as of MCP spec 2025-11-25)

| Transport | Status | When VS Code uses it |
|---|---|---|
| `stdio` | Stable since spec inception (Nov 2024) | `command` field set; subprocess over stdin/stdout |
| `streamable-http` (called `http` in mcp.json) | **Recommended for remote** since spec 2025-03-26 | `type: "http"` with `url` |
| `sse` | **Deprecated** (replaced by Streamable HTTP) | Legacy `type: "sse"` configs still load |
| WebSocket | **Not supported** by the MCP spec or VS Code | n/a |

The MCP 2025-11-25 spec mandates two standard transports — stdio and Streamable HTTP — and recommends servers support stdio whenever possible. The Streamable HTTP transport replaces the older two-endpoint HTTP+SSE model with a single endpoint that uses HTTP POST for client-to-server and optional SSE for server-to-client streaming.

### 2.2 Recommended choices for `pa-server` migration

For a local-only Python server with SQLite — keep **stdio**. No reason to introduce HTTP. If you ever need to expose forge/bob/alf to remote VS Code instances or Claude.ai web sessions, then HTTP with OAuth becomes the right pattern.

---

## 3. Surfacing — how MCP capabilities reach the user

### 3.1 Tools (the dominant surface)

- **Auto-callable in agent mode.** When the user is in agent mode (`Ctrl+Alt+I` / `⌃⌘I`, mode dropdown set to "Agent"), the LLM autonomously picks tools from the enabled set based on the prompt.
- **Manual reference via `#`-mention.** `#toolName` forces the model to consider a specific tool.
- **Tools dropdown / Configure Tools UI.** Enable/disable per chat session, workspace, or globally. Built-in tools, MCP tools, and extension tools all appear here.
- **Confirmation flow.** Every non-readonly tool invocation requires user approval (Allow Once / Allow Session / Allow Workspace / Always Allow). MCP tools can declare `readOnlyHint: true` to skip the confirmation; built-in read-only tools skip by default.
- **Tool sets.** User-defined groupings (added in VS Code 1.101) referenced as `#mySetName`.

### 3.2 Resources

- Browsed via Command Palette: `MCP: Browse Resources`.
- Attached to a chat as context: chat input > **Add Context** > **MCP Resources**.
- Referenced inline: `#<resource-uri>` works since VS Code 1.101.
- Resources returned by tool calls can be saved to the workspace (Save button or drag onto Explorer).
- Resource templates with parameters render as Quick Picks for parameter input.

### 3.3 Prompts

- Invoked as slash commands in chat: `/mcp.<server-name>.<prompt-name>`.
- Prompt argument completions appear inline if the server provides them.
- Added in VS Code 1.101.

### 3.4 MCP Apps (UI components)

Released in VS Code Insiders on 2026-01-26 with stable rollout the following week. MCP servers can return interactive UI via tool result `_meta.ui.resourceUri` — forms, drag-and-drop lists, flame graphs, pickers — rendered inline in the chat panel. This is the first major IDE to ship official MCP Apps support.

### 3.5 Sampling

Implemented (VS Code Insiders, marked experimental in stable as of 1.101). Lets MCP servers make LLM requests using the user's configured Copilot model — server doesn't need its own API key. User confirms the first sampling request per server. Logged in the chat output channel.

### 3.6 Elicitation

Implemented as of VS Code 1.107 with the 2025-11-25 spec features: enum schemas (single-select / multi-select), URL-mode elicitation, default values for primitives. Surfaced as native VS Code Quick Picks / input dialogs.

---

## 4. Authentication

### 4.1 OAuth 2.1 (preferred for HTTP servers)

- **Dynamic Client Registration (DCR)** auto-detected; CodeLens shows "Auth" link above the server entry in `mcp.json`.
- **OpenID Connect Discovery 1.0** supported as of MCP spec 2025-11-25.
- **Protected Resource Metadata (RFC 9728)** discovery via `/.well-known/oauth-protected-resource` endpoint; `WWW-Authenticate` header is now an optional fallback.
- **Client ID Metadata Documents (CIMD)** — recommended client registration mechanism added in 2025-11-25.
- **Built-in providers:** GitHub and Microsoft Entra get first-class auth UIs (no manual OAuth dance).
- **Redirect URLs** required: `http://127.0.0.1:33418` and `https://vscode.dev/redirect`.
- **Trust management:** Accounts menu > **Manage Trusted MCP Servers**.
- **Incremental scope consent** via `WWW-Authenticate` header (added in 2025-11-25).

### 4.2 Stdio servers — env vars + input prompts

```jsonc
{
  "inputs": [
    { "type": "promptString", "id": "api-key", "description": "API key", "password": true }
  ],
  "servers": {
    "myserver": {
      "command": "myserver",
      "env": { "API_KEY": "${input:api-key}" }
    }
  }
}
```

Secrets never land in the JSON file. They're stored in VS Code's secret storage (OS keychain).

### 4.3 What's NOT supported / known gaps

- **Bearer token via `headers` in `mcp.json`** works for HTTP servers but the `github/copilot-cli` issue #3100 noted that early implementations tried OAuth discovery first and didn't always fall back to header auth cleanly. Patched in later versions, but worth testing.
- **mTLS** [UNVERIFIED] — no first-class UI; you'd need to wrap the server.
- **SAML** [UNVERIFIED] — not part of MCP spec; would need an OIDC bridge.

---

## 5. Limits and quotas

| Limit | Value | Notes |
|---|---|---|
| **Tools per chat request** | **128** (hard cap) | Enforced at request time. Above 128 → either disable tools manually or rely on virtual tools auto-grouping. |
| Virtual tools threshold | 128 (default) | `github.copilot.chat.virtualTools.threshold` setting; introduced in VS Code 1.103 (July 2025). When exceeded, MCP servers are auto-grouped into "directories" the model can expand on demand. |
| Tool output / payload size | No hard limit documented | Claude Code has a soft 10,000-token warning (`MAX_MCP_OUTPUT_TOKENS`); VS Code has none in the docs reviewed. [UNVERIFIED] |
| Parallel tool calls | Supported via the model's tool_use parallelism | Each call still requires individual user confirmation unless allowlisted. |
| Streaming output | Supported via Streamable HTTP SSE responses | Tool results can stream incrementally. |
| Latency expectations | Not specified | Built-in tools generally < 1 s; remote MCP latency depends on server. The 2025-11-25 Tasks primitive is the official answer for long-running calls. |
| Initial connect timeout | Configurable via server settings | [UNVERIFIED] — Claude Code's default is 5 s; VS Code value not surfaced in docs reviewed. |

---

## 6. Side-by-side: Claude Code MCP vs. VS Code Copilot MCP

| Dimension | **VS Code GitHub Copilot** | **Claude Code (CLI + VS Code extension)** |
|---|---|---|
| Config file (workspace) | `.vscode/mcp.json` | `.mcp.json` (project root) |
| Config file (user) | Managed via `MCP: Open User Configuration` | `~/.claude.json` (or `~/.claude/settings.json` for shared settings) |
| Top-level JSON key | `servers` | `mcpServers` |
| Inline `inputs` array | Yes — first-class secret prompts | No equivalent; uses env vars + OS keychain |
| Variable substitution | `${input:id}`, `${workspaceFolder}`, `${env:NAME}` | `${VAR}` env interpolation, `${CLAUDE_PLUGIN_ROOT}` |
| Stdio transport | `command + args + env` | Same |
| HTTP transport | `type: "http"`, `url`, `headers` | `type: "http"` (also accepts `streamable-http` alias), `url`, `headers` |
| SSE transport | `type: "sse"` (deprecated) | `type: "sse"` (deprecated) |
| Add server (CLI) | `code --add-mcp '<json>'` | `claude mcp add [--transport stdio\|http\|sse] [--scope local\|project\|user] [--env K=V] [--header H] <name> [-- <command>]` |
| Add server (UI) | Right-click in Extensions view; deeplink `vscode:mcp/install?...`; GitHub MCP Registry | `/mcp` panel in chat (manage existing); CLI for adds |
| Tool surfacing default | All enabled tools shown to model up to 128 | Deferred by default (tool-search beta); use `alwaysLoad: true` to force-load |
| Auto tool-grouping above limit | Virtual tools (1.103+) | Tool search (Sonnet 4+ / Opus 4+ only) |
| Tool ceiling | 128 hard | No fixed cap; deferral is the strategy |
| Resources | `MCP: Browse Resources`, `#<uri>` reference, drag-to-Explorer save | Surfaced as part of MCP context |
| Prompts | `/mcp.<server>.<prompt>` slash command | `/mcp__<server>__<prompt>` (double underscore) |
| Sampling | Supported (experimental in 1.101+, stable in 1.107) | Not directly surfaced [UNVERIFIED] |
| Elicitation | URL mode + enum + defaults (1.107, 2025-11-25 spec) | Channels mechanism for push messages; elicitation [UNVERIFIED] |
| MCP Apps (UI components) | Yes — first IDE to ship (Jan 2026) | No [UNVERIFIED] |
| OAuth flow | Built-in DCR, GitHub/Entra first-class, CIMD support | OAuth via `/mcp` panel; PAT via `--header "Authorization: Bearer ..."` |
| MCP spec version | **2025-11-25** (since VS Code 1.107) | 2025-11-25 (latest Claude Code releases) |
| Scopes | Workspace (`.vscode/mcp.json`) vs. User profile | Three explicit scopes: `local` (private to you in this project), `project` (`.mcp.json`, shared via git), `user` (across all your projects) |
| Managed/enterprise control | Settings policies + extension allowlists [UNVERIFIED — exact mechanism varies] | `managed-mcp.json` (system path, exclusive control) OR `allowedMcpServers` / `deniedMcpServers` policy lists |
| Auto-discovery of other tools' configs | `chat.mcp.discovery.enabled` setting (Claude Desktop, Cursor) [UNVERIFIED — third-party doc] | Plugin-bundled `.mcp.json`; otherwise manual |
| Reconnect behavior | [UNVERIFIED — not documented in official source reviewed] | HTTP/SSE: 5 attempts, exponential backoff from 1 s; stdio: not auto-reconnected |
| Dynamic tool list updates | Supported | Supported via MCP `list_changed` notifications |
| Built-in IDE MCP server | n/a (Copilot uses native APIs) | Yes — `ide` server runs in-process when extension is active; exposes `mcp__ide__getDiagnostics` and `mcp__ide__executeCode` (Jupyter) |

### 6.1 Practical implication for `pa-server` exposed to both

Because the JSON shapes diverge only at the top-level key (`servers` vs `mcpServers`), a single `.mcp.json` cannot serve both Claude Code and VS Code Copilot. You have two clean options:

1. **Maintain two config files** — `.mcp.json` for Claude (committed) and `.vscode/mcp.json` for VS Code (also committed). Same server entries, different wrappers. Recommended for shared repos.
2. **Wrap with a generator script** — define server configs once in YAML, generate both JSON files on `make` / pre-commit. Slightly more work, single source of truth.

The server binary itself is identical for both clients — JSON-RPC over stdio is universal. Your existing `pa-server` (`~1300 LOC`, SQLite + FTS5, 18 tools) doesn't need any changes to run under VS Code Copilot.

### 6.2 Practical implication for forge / bob / alf

- **Tool count.** If forge/bob/alf together expose ~20-40 tools through one MCP server, you're well below the 128 limit. No worry.
- **Long-running orchestration.** A bob spawn can take 30+ minutes. Stdio request/response is fine for short tools but for long-running calls, you should adopt the **MCP 2025-11-25 Tasks primitive** — return a task handle immediately, let the client poll. VS Code 1.107 supports this natively.
- **Streaming progress.** Use Streamable HTTP (or stdio with progress notifications) to stream bob's status back to the chat. The model can summarize progress; the user sees something happening.
- **Sampling.** If your orchestration agents need LLM calls, prefer MCP sampling — the client (Copilot) handles auth and billing, your server just declares what it needs. Reduces credential sprawl.

---

## 7. Discovery and sharing

### 7.1 GitHub MCP Registry

- Curated list browsable as `@mcp` query in the Extensions view (Ctrl+Shift+X).
- One-click "Install" populates either `.vscode/mcp.json` (workspace) or user profile.
- Currently in **public preview**.
- Includes the Awesome Copilot MCP Server which itself is a meta-search over the awesome-copilot repo of customizations.

### 7.2 Other discovery surfaces

| Channel | Notes |
|---|---|
| `vscode:mcp/install?<json>` deeplink | One-click button on any webpage; consent prompt always shown |
| `code --add-mcp '<json>'` CLI | Scriptable user-profile install |
| Extensions contributing MCP servers | Via `mcpServerDefinitionProviders` in `package.json` + `vscode.lm.registerMcpServerDefinitionProvider` API |
| Auto-discovery of existing configs | `chat.mcp.discovery.enabled` for Claude Desktop / Cursor configs [UNVERIFIED — referenced in third-party docs but absent from current official VS Code MCP page] |
| Awesome Copilot MCP Server | Search Copilot customizations from chat; Docker-required |

### 7.3 Anthropic MCP Registry

Separate registry at `https://api.anthropic.com/mcp-registry/v0/servers`. Used by the Claude Code docs to render the "available servers" table. Not consumed by VS Code Copilot directly — Copilot uses the GitHub MCP Registry. If you want one server discoverable in both ecosystems, list it in both registries.

---

## 8. Version timeline (verified from VS Code release notes)

| Date | VS Code version | MCP milestone |
|---|---|---|
| 2025-03 | **1.99** | Agent mode + initial MCP server support (tools only) shipped to Stable |
| 2025-05 | **1.101** | Prompts (`/mcp.<server>.<prompt>`), Resources (`#<uri>`, save to workspace), Tool sets, Dev mode (`watch` + `debug`), Sampling (experimental), MCP auth spec 2025-3-26 + draft |
| 2025-07 | **1.103** | Virtual tools (auto-grouping above 128-tool threshold), Chat checkpoints |
| 2025-11 | **1.107** | Full **MCP 2025-11-25 spec support**: Tasks (long-running tool calls), URL-mode elicitation, OIDC discovery, OAuth Client ID Metadata Documents, icons metadata, WWW-Authenticate scope consent |
| 2026-01 | Insiders, then 1.108/1.109 timeframe | **MCP Apps** (interactive UI in chat) — first major IDE to ship |
| 2026-04/05 | Current (May 2026) | Continued refinement; multi-agent orchestration features in 1.107+ build on MCP foundation |

---

## 9. Recommended setup for the `pa-server` exposed to VS Code Copilot

```jsonc
// .vscode/mcp.json — committed to repo
{
  "inputs": [
    {
      "type": "promptString",
      "id": "pa-db-key",
      "description": "PA database encryption key (optional)",
      "password": true
    }
  ],
  "servers": {
    "pa-server": {
      "type": "stdio",
      "command": "$HOME/.claude/skills/pa/server/pa_server.py",
      "args": [],
      "env": {
        "PA_DB_PATH": "${workspaceFolder}/.pa.db",
        "PA_LOG_LEVEL": "INFO"
      },
      "dev": {
        "watch": "$HOME/.claude/skills/pa/server/**/*.py",
        "debug": { "type": "debugpy" }
      }
    }
  }
}
```

For a forge/bob/alf orchestration MCP server (proposed):

```jsonc
{
  "servers": {
    "forge-orchestrator": {
      "type": "stdio",
      "command": "$HOME/.claude/skills/forge/server/forge_mcp.py",
      "env": { "FORGE_HOME": "${userHome}/.claude/skills/forge" }
    }
  }
}
```

Things to bake in from day one:

1. **Mark read-only tools** with `readOnlyHint: true` in the tool annotations — avoids per-call confirmations for `forge_query_designs`, `bob_status`, etc.
2. **Long-running tools must return a Task handle** (MCP 2025-11-25 Tasks primitive) — bob spawns, alf reviews, multi-team brainstorms all qualify.
3. **Stream progress** via the Streamable HTTP transport (or stdio progress notifications) — users in agent mode want to see something happening when bob runs for 20 minutes.
4. **Use sampling** for any LLM call your orchestrator needs — let Copilot handle auth and billing. Avoids OPENAI_API_KEY-style env-var sprawl.
5. **Tool count budget** — keep total exposed surface area under ~80-100 tools across all your MCP servers combined, leaving headroom under the 128 ceiling for the user's other servers (GitHub, Playwright, etc.) without triggering virtual-tool grouping.
6. **Maintain dual configs** — `.mcp.json` for Claude Code + `.vscode/mcp.json` for VS Code Copilot. Single source of truth in YAML if you want to script generation.

---

## 10. Open questions / items needing verification before implementation

- `[UNVERIFIED]` Exact path of VS Code's per-user `mcp.json` on Linux (it's managed via the `MCP: Open User Configuration` command rather than documented as a fixed path).
- `[UNVERIFIED]` Whether `chat.mcp.discovery.enabled` is the current setting name in the latest stable VS Code (multiple third-party docs reference it; not in the official MCP servers page reviewed).
- `[UNVERIFIED]` Initial connect timeout for stdio MCP servers in VS Code (Claude Code's is 5 s; VS Code value not surfaced).
- `[UNVERIFIED]` Whether VS Code surfaces MCP `list_changed` notifications the same way Claude Code does (Claude Code does refresh; VS Code likely does too but not explicitly confirmed in docs reviewed).
- `[UNVERIFIED]` Maximum tool output payload size in VS Code (Claude Code warns at 10K tokens, configurable via `MAX_MCP_OUTPUT_TOKENS`; VS Code equivalent not documented).
- `[UNVERIFIED]` Enterprise / managed MCP policy mechanism in VS Code Copilot (Claude Code has explicit `managed-mcp.json` + allowlists; VS Code's equivalent likely lives in settings policy + extension allowlists but the exact schema wasn't verified).

---

## Sources

### Primary documentation
- [Add and manage MCP servers in VS Code](https://code.visualstudio.com/docs/copilot/customization/mcp-servers)
- [MCP configuration reference (VS Code)](https://code.visualstudio.com/docs/copilot/reference/mcp-configuration)
- [MCP developer guide — VS Code Extension API](https://code.visualstudio.com/api/extension-guides/ai/mcp)
- [Use tools with agents (VS Code)](https://code.visualstudio.com/docs/copilot/agents/agent-tools)
- [Connect Claude Code to tools via MCP](https://code.claude.com/docs/en/mcp)
- [Use Claude Code in VS Code](https://code.claude.com/docs/en/vs-code)
- [Extending GitHub Copilot Chat with MCP servers](https://docs.github.com/copilot/customizing-copilot/using-model-context-protocol/extending-copilot-chat-with-mcp)
- [MCP Specification 2025-11-25 — Key Changes](https://modelcontextprotocol.io/specification/2025-11-25/changelog)
- [MCP Transports specification](https://modelcontextprotocol.io/specification/2025-03-26/basic/transports)
- [MCP Tasks primitive (2025-11-25)](https://modelcontextprotocol.io/specification/2025-11-25/basic/utilities/tasks)

### Release notes
- [VS Code 1.99 (March 2025) release notes](https://code.visualstudio.com/updates/v1_99)
- [VS Code 1.101 (May 2025) release notes](https://code.visualstudio.com/updates/v1_101)
- [VS Code 1.107 (November 2025) release notes](https://code.visualstudio.com/updates/v1_107)
- [Agent mode: available to all users and supports MCP](https://code.visualstudio.com/blogs/2025/04/07/agentMode)
- [Beyond the tools: adding MCP in VS Code (May 2025 blog)](https://code.visualstudio.com/blogs/2025/05/12/agent-mode-meets-mcp)
- [The Complete MCP Experience: Full Specification Support in VS Code (June 2025)](https://code.visualstudio.com/blogs/2025/06/12/full-mcp-spec-support)
- [Giving Agents a Visual Voice: MCP Apps Support in VS Code (Jan 2026)](https://code.visualstudio.com/blogs/2026/01/26/mcp-apps-support)

### Issues and analysis
- [VS Code Issue #290356: Hard tool limit (128) blocks agent mode](https://github.com/microsoft/vscode/issues/290356)
- [Visual Studio Magazine: VS Code 1.107 expands multi-agent orchestration](https://visualstudiomagazine.com/articles/2025/12/12/vs-code-1-107-november-2025-update-expands-multi-agent-orchestration-model-management.aspx)
- [WorkOS: MCP 2025-11-25 spec update](https://workos.com/blog/mcp-2025-11-25-spec-update)
- [Den Delimarsky: VS Code MCP install consent flow](https://den.dev/blog/vs-code-mcp-install-consent/)
- [DEV Community: Understanding MCP servers across Claude Desktop, VS Code, Cursor](https://dev.to/darkmavis1980/understanding-mcp-servers-across-different-platforms-claude-desktop-vs-vs-code-vs-cursor-4opk)
