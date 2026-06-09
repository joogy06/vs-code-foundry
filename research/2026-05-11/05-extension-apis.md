# VS Code Extension APIs for Copilot Integration — Research Brief (May 2026)

**Date:** 2026-05-11
**Scope:** What it takes to build a VS Code extension that integrates with GitHub Copilot in 2026, with code skeletons.
**Bottom line:** Seven distinct integration paths exist; choosing the right one matters more than the code. For an external-CLI orchestrator like forge/bob/alf, the May 2026 shape is a hybrid: an **MCP server contributed by the extension** plus an optional chat participant for `@foundry` UX. Chat Participant + LM Tool used to be the answer; in 2026 it is *one of* the answers.

---

## 0. What changed in 2026 (TL;DR)

| Surface | 2024 status | May 2026 status | Notes |
|---|---|---|---|
| Chat Participant API | proposed/preview | **stable** | `vscode.chat.createChatParticipant` |
| Language Model API (`vscode.lm.selectChatModels` / `sendRequest`) | proposed | **stable** | Models include `gpt-4o`, `gpt-4o-mini`, `claude-3.5-sonnet`, `o1`, `o1-mini` (subject to Copilot subscription) |
| Language Model **Tool** API (`vscode.lm.registerTool`) | proposed | **stable** | The agent-mode tool surface |
| Language Model **Chat Provider** API (`vscode.lm.registerLanguageModelChatProvider`) | proposed | **finalized in 2026** (BYO-model/BYOK support, v1.117) | Extensions can ship their own models that show up in the picker |
| MCP Server contribution from an extension (`registerMcpServerDefinitionProvider`) | not available | **stable** | `mcpServerDefinitionProviders` contribution point; auto-launch on demand |
| Custom Agents (`.agent.md`) | not available | **stable** | YAML+Markdown profiles in `.github/agents/` or `.claude/agents/` |
| Agent Skills (`SKILL.md` + `chatSkills` contribution point) | not available | **stable** | Curated reusable instruction bundles, optional `context: fork` (experimental) |
| Agent Plugins (`plugin.json` bundles) | not available | **preview** (`chat.plugins.enabled`) | Bundles slash commands + skills + agents + hooks + MCP; cross-tool with Copilot CLI / Claude Code |

Microsoft has spent 2025–2026 turning Copilot from "one chat surface plus participants" into a **multi-tier extensibility ladder** — lowest rung is "drop in a markdown file"; highest rung is "ship an extension that contributes its own model + tools + MCP server + agent persona." [Sources: VS Code 1.117 / 1.118 / 1.119 release notes.]

---

## 1. The seven integration paths, ranked by power and effort

The official "AI extensibility" page lists five; 2026 added two more, giving:

1. **Inline Completions Provider** — replaces ghost-text. Out of scope for foundry.
2. **Chat Participant** — owns `@name` mention + full request/response lifecycle. Stable. `vscode.chat.createChatParticipant`.
3. **Language Model API** (consumer) — call Copilot's models from anywhere (commands, hovers, etc.). `vscode.lm.selectChatModels(...).sendRequest(...)`. Rate-limited, requires consent.
4. **Language Model Tool** — expose a typed function that Copilot agent mode can autonomously invoke. Global registry; picked by `modelDescription`. `vscode.lm.registerTool`.
5. **Language Model Chat Provider** — contribute a *new model* (local / third-party / proxied) to Copilot's model picker. Stable since v1.117. `vscode.lm.registerLanguageModelChatProvider`.
6. **MCP Server (contributed)** — extension owns the MCP server process; tools auto-surface in agent mode without `.vscode/mcp.json`. `vscode.lm.registerMcpServerDefinitionProvider`.
7. **Custom Agent / Skill / Plugin (file-based)** — `.agent.md` / `SKILL.md` / `plugin.json`. Ship via `chatSkills` contribution point or as an agent plugin (preview). Plugins bundle commands+skills+agents+hooks+MCP and are cross-compatible with Copilot CLI and Claude Code.

**Quick decision matrix:**

- Need users to type `@foo` and own the response? → **Chat Participant**.
- Need agent mode to autonomously call a function? → **Language Model Tool** (in-process, full VS Code API) **or** **MCP tool** (out-of-process, portable).
- Need to expose your own LLM (or a CLI-wrapped LLM) to Copilot? → **Language Model Chat Provider**.
- Have an existing CLI/agent stack you want VS Code agent mode to drive? → **MCP Server contributed by extension** (plus optional chat participant for branding/UX).
- Want to ship a persona/instructions bundle without writing code? → **Custom Agent** + **Skills**, optionally packaged as an **Agent Plugin**.

---

## 2. Chat Participants API — full surface

### 2.1 `package.json` contribution

```json
{
  "name": "vs-code-foundry",
  "publisher": "joogy06",
  "version": "0.1.0",
  "engines": { "vscode": "^1.119.0" },
  "categories": ["Chat", "AI", "Other"],
  "activationEvents": [
    "onChatParticipant:vs-code-foundry.foundry"
  ],
  "main": "./out/extension.js",
  "contributes": {
    "chatParticipants": [
      {
        "id": "vs-code-foundry.foundry",
        "name": "foundry",
        "fullName": "Foundry",
        "description": "Route to forge/bob/alf agents",
        "isSticky": true,
        "commands": [
          { "name": "design",  "description": "Run forge design pass" },
          { "name": "build",   "description": "Hand off to bob (executor)" },
          { "name": "review",  "description": "Run alf evolution review" }
        ],
        "disambiguation": [
          {
            "category": "design",
            "description": "User wants design exploration / brainstorm",
            "examples": ["design a new auth flow", "explore options for X"]
          }
        ]
      }
    ]
  }
}
```

Notes:
- `id` is global; convention is `<extension-id>.<participant-name>`.
- `name` is what users type after `@`. Lowercase is convention.
- `disambiguation` enables Copilot to **auto-route** prompts to your participant even without `@foo`. New since the Chat API stabilized.
- Activation event `onChatParticipant:<id>` is the canonical lazy-load trigger.

### 2.2 Handler skeleton (TypeScript, stable API)

```typescript
import * as vscode from 'vscode';

interface FoundryResult extends vscode.ChatResult {
  metadata: { command: string };
}

const handler: vscode.ChatRequestHandler = async (
  request: vscode.ChatRequest,
  context: vscode.ChatContext,
  stream: vscode.ChatResponseStream,
  token: vscode.CancellationToken
): Promise<FoundryResult> => {
  // request.command is the slash command if any; request.prompt is the text
  if (request.command === 'design') {
    stream.progress('Spawning forge…');
    // ... spawn child process, stream output to stream.markdown(...)
    return { metadata: { command: 'design' } };
  }

  // Default: pass through to Copilot model with a system prompt
  const [model] = await vscode.lm.selectChatModels({ vendor: 'copilot', family: 'gpt-4o' });
  if (!model) {
    stream.markdown('No Copilot model available. Sign in to GitHub Copilot.');
    return { metadata: { command: '' } };
  }

  const messages = [
    vscode.LanguageModelChatMessage.User(
      `You are the Foundry router. Help the user choose between forge (design), bob (build), or alf (review).\n\n${request.prompt}`
    )
  ];
  const resp = await model.sendRequest(messages, {}, token);
  for await (const chunk of resp.text) {
    stream.markdown(chunk);
  }
  return { metadata: { command: '' } };
};

export function activate(context: vscode.ExtensionContext) {
  const participant = vscode.chat.createChatParticipant('vs-code-foundry.foundry', handler);
  participant.iconPath = vscode.Uri.joinPath(context.extensionUri, 'icon.png');

  participant.followupProvider = {
    provideFollowups(result: FoundryResult) {
      if (result.metadata.command === 'design') {
        return [{ prompt: '/build', label: 'Hand off to bob' }];
      }
      return [];
    }
  };

  context.subscriptions.push(participant);
}
```

`stream` methods available (all stable): `markdown`, `button`, `filetree`, `anchor`, `reference`, `progress`, plus `push(part)` for typed parts. [Source: chat extension guide.]

### 2.3 Recommended helper: `@vscode/chat-extension-utils`

Microsoft ships `@vscode/chat-extension-utils` (npm) with `sendChatParticipantRequest(...)`. It hides the LLM tool-calling loop, prompt assembly, history-to-message conversion, and response streaming. Use it unless you need full manual control. [Source: github.com/microsoft/vscode-chat-extension-utils.]

```typescript
import * as chatUtils from '@vscode/chat-extension-utils';

const handler: vscode.ChatRequestHandler = async (request, ctx, stream, token) => {
  const { result } = chatUtils.sendChatParticipantRequest(
    request, ctx,
    {
      prompt: 'You are Foundry. Decide which agent (forge/bob/alf) to invoke and call the right tool.',
      tools: vscode.lm.tools.filter(t => t.tags.includes('foundry')),
      responseStreamOptions: { stream, references: true, responseText: true }
    },
    token
  );
  return await result;
};
```

---

## 3. Language Model API (`vscode.lm.*`) — calling Copilot models

### 3.1 Selecting and calling

```typescript
import * as vscode from 'vscode';

async function ask(prompt: string, token: vscode.CancellationToken) {
  // selectChatModels MUST be called from a user-initiated action (consent gate)
  const [model] = await vscode.lm.selectChatModels({
    vendor: 'copilot',
    family: 'gpt-4o'    // optional. Other families seen in 2026: 'gpt-4o-mini', 'o1', 'o1-mini', 'claude-3.5-sonnet'
  });
  if (!model) throw new Error('No matching Copilot model');

  const messages = [
    vscode.LanguageModelChatMessage.User('You are concise.'),
    vscode.LanguageModelChatMessage.User(prompt),
  ];

  try {
    const resp = await model.sendRequest(messages, {
      // Optional: request specific tool mode if you also pass tools[]
      // toolMode: vscode.LanguageModelChatToolMode.Auto,
    }, token);

    let text = '';
    for await (const chunk of resp.text) text += chunk;
    return text;
  } catch (err) {
    if (err instanceof vscode.LanguageModelError) {
      // err.code: 'NoPermissions' | 'Blocked' | 'NotFound' | quota strings
      throw new Error(`LM error: ${err.code} — ${err.message}`);
    }
    throw err;
  }
}
```

Key facts (2026):
- `model.maxInputTokens` exposes the context window.
- Streaming is the only mode; iterate `resp.text` (text fragments) or `resp.stream` (typed parts including tool-calls).
- **Quotas / rate limits** are real and the API tells you to design for non-determinism. Do NOT use this API in CI tests. [Source: language-model guide.]
- Consent: first call to `selectChatModels` from your extension prompts the user. The model object you receive is per-extension and cached.

### 3.2 [UNVERIFIED] Model availability

The exact list of `family` values that resolve in 2026 depends on the user's Copilot subscription tier. Documented in 2026 docs: `gpt-4o`, `gpt-4o-mini`, `o1`, `o1-mini`, `claude-3.5-sonnet`. Free tier (announced Dec 2024 and still present) gives access to GPT-4o or Claude 3.5 Sonnet with 50 chat messages / month. Pro / Business / Enterprise unlock more. [Sources: language-model guide; GitHub Copilot Free announcement.]

### 3.3 Bring-Your-Own-Key (v1.117+)

Copilot Business/Enterprise users can plug their own provider key (OpenRouter, Ollama, OpenAI, Google, etc.) into the model picker. Your extension's `selectChatModels` call will see those models too. This is **user-side configuration**, not an extension API change. [Source: VS Code 1.117 release notes.]

---

## 4. Language Model Tool API — making your extension callable by agent mode

This is **the** path for "let Copilot agent mode autonomously call my function." Tools live in a global registry; the agent picks them based on `modelDescription`.

### 4.1 `package.json` contribution

```json
{
  "activationEvents": [
    "onLanguageModelTool:foundry_runForge"
  ],
  "contributes": {
    "languageModelTools": [
      {
        "name": "foundry_runForge",
        "displayName": "Run Forge",
        "toolReferenceName": "runForge",
        "modelDescription": "Run the forge design exploration on a user-supplied prompt. Returns a structured plan and design notes. Use this whenever the user wants to brainstorm, design, or explore options before implementation.",
        "userDescription": "Forge: design exploration",
        "canBeReferencedInPrompt": true,
        "icon": "$(beaker)",
        "tags": ["foundry", "design"],
        "when": "true",
        "inputSchema": {
          "type": "object",
          "properties": {
            "prompt":     { "type": "string", "description": "What the user wants to design" },
            "complexity": { "type": "string", "enum": ["simple","medium","complex"] }
          },
          "required": ["prompt"]
        }
      }
    ]
  }
}
```

Convention: `name` is `verb_noun` and globally unique; prefix with extension namespace to avoid collisions (e.g., `foundry_runForge`).

### 4.2 Tool implementation (TypeScript)

```typescript
import * as vscode from 'vscode';

interface RunForgeInput {
  prompt: string;
  complexity?: 'simple' | 'medium' | 'complex';
}

class RunForgeTool implements vscode.LanguageModelTool<RunForgeInput> {
  async prepareInvocation(
    options: vscode.LanguageModelToolInvocationPrepareOptions<RunForgeInput>,
    _token: vscode.CancellationToken
  ) {
    return {
      invocationMessage: `Running forge on "${options.input.prompt.slice(0, 60)}…"`,
      confirmationMessages: {
        title: 'Run Forge?',
        message: new vscode.MarkdownString(
          `Forge will spawn an external process and may write files in the workspace.`
        )
      }
    };
  }

  async invoke(
    options: vscode.LanguageModelToolInvocationOptions<RunForgeInput>,
    token: vscode.CancellationToken
  ): Promise<vscode.LanguageModelToolResult> {
    const { prompt, complexity = 'medium' } = options.input;

    // Spawn external CLI, capture stdout
    const result = await runForgeCli(prompt, complexity, token);

    return new vscode.LanguageModelToolResult([
      new vscode.LanguageModelTextPart(result.markdown)
    ]);
  }
}

export function activate(context: vscode.ExtensionContext) {
  context.subscriptions.push(
    vscode.lm.registerTool('foundry_runForge', new RunForgeTool())
  );
}
```

How Copilot decides to call: the agent receives the tool list (name + `modelDescription` + `inputSchema`) as part of the system prompt. The LLM emits a `LanguageModelToolCallPart`; VS Code calls `prepareInvocation` (showing the confirmation UI), then `invoke`. If the user opted for "auto-approve" (or your tool is on a known-safe allowlist), the confirmation step is skipped. [Source: tools guide.]

`canBeReferencedInPrompt: true` lets users force-call your tool with `#runForge` in chat.

---

## 5. MCP server contribution from an extension

This is the path that **avoids forcing users to edit `.vscode/mcp.json`**. Your extension declares an MCP server provider; VS Code launches the MCP process on demand, connects over stdio (or HTTP), and surfaces all of the server's tools to Copilot agent mode.

### 5.1 `package.json` contribution

```json
{
  "activationEvents": [
    "onStartupFinished"
  ],
  "contributes": {
    "mcpServerDefinitionProviders": [
      {
        "id": "foundry-mcp",
        "label": "Foundry MCP server"
      }
    ]
  }
}
```

### 5.2 Provider implementation

```typescript
import * as vscode from 'vscode';

export function activate(context: vscode.ExtensionContext) {
  const didChange = new vscode.EventEmitter<void>();

  context.subscriptions.push(
    vscode.lm.registerMcpServerDefinitionProvider('foundry-mcp', {
      onDidChangeMcpServerDefinitions: didChange.event,

      provideMcpServerDefinitions: async () => {
        // Could be one or many; could depend on workspace state
        return [
          new vscode.McpStdioServerDefinition({
            label: 'foundry-mcp',
            command: 'node',
            args: [context.asAbsolutePath('out/mcp/server.js')],
            cwd: vscode.Uri.file(vscode.workspace.workspaceFolders?.[0]?.uri.fsPath ?? process.cwd()),
            env: { FOUNDRY_HOME: process.env.FOUNDRY_HOME ?? '' },
            version: '0.1.0'
          })
        ];
      },

      resolveMcpServerDefinition: async (server) => {
        // Last chance to do auth / setup. Throw or return undefined to abort startup.
        return server;
      }
    })
  );
}
```

Two server kinds available: `McpStdioServerDefinition` (local subprocess, stdin/stdout JSON-RPC) and `McpHttpServerDefinition` (remote HTTP/SSE). Both stable. [Source: mcp developer guide.]

**Key contrast vs. user-managed `.vscode/mcp.json`:**
- Extension-contributed: zero user config, dynamic, auth-aware (`resolveMcpServerDefinition` can prompt for sign-in before launch), auto-discovered by Copilot agent mode.
- `.vscode/mcp.json`: user-controlled, static, requires the user to know about MCP, but works without an extension.

For foundry, ship the MCP server inside the extension package. Users get tools in agent mode the moment they install.

---

## 6. Custom Agents, Skills, and Agent Plugins (file-based extensions)

These are the **non-code** extension paths added in 2025–2026. Worth knowing because they may obviate writing a chat participant entirely.

### 6.1 Custom Agent (`.agent.md`)

A markdown file with YAML frontmatter that defines a persona Copilot can adopt. Detected from `.github/agents/` (workspace) or `.claude/agents/` (cross-tool compatibility) or `~/.copilot/agents/` (user profile).

```markdown
---
name: foundry-router
description: Routes design / build / review work to forge / bob / alf
model: [gpt-4o, claude-3.5-sonnet]
tools: [foundry_runForge, foundry_runBob, foundry_runAlf, "foundry-mcp/*"]
agents: ["*"]
target: vscode
user-invocable: true
---

You are the Foundry router. ...
```

Notable frontmatter (2026):
- `model`: array → fallback chain.
- `tools`: mix of built-in tool names, extension tool names, MCP tools (`<server>/*`), or skills.
- `agents`: subagent visibility.
- `target`: `vscode` or `github-copilot`.
- `user-invocable: false` to hide from the dropdown but still allow LLM-routed invocation.

### 6.2 Agent Skill (`SKILL.md` + `chatSkills` contribution point)

Curated capability bundle (instructions + scripts + resources). An extension can ship skills via:

```json
{
  "contributes": {
    "chatSkills": [
      { "name": "forge-design", "path": "./skills/forge-design/SKILL.md" }
    ]
  }
}
```

Skill folder structure:
```
skills/
  forge-design/
    SKILL.md            # frontmatter + instructions
    scripts/run.sh
    resources/templates.json
```

`SKILL.md` frontmatter (max 64 chars name, 1024 chars description, optional `argument-hint`, `user-invocable`, `disable-model-invocation`, `context: fork`).

`context: fork` (experimental in v1.118) runs the skill in a dedicated subagent context — only the final result returns to the parent. Useful when the skill does heavy multi-step tool calling.

### 6.3 Agent Plugin (`plugin.json`) — preview

A bundle that combines slash commands, skills, custom agents, hooks, and MCP servers into one installable unit. **Cross-tool**: works with VS Code Copilot, Copilot CLI, and Claude Code. This is Microsoft's bet for the long-term cross-product format.

Manifest formats VS Code auto-detects:
1. `.plugin/plugin.json` (OpenPlugin)
2. `plugin.json` (root)
3. `.github/plugin/plugin.json`
4. `.claude-plugin/plugin.json` (Claude Code compat)

Enable with `chat.plugins.enabled` (preview gate). Distributed via plugin marketplaces (configurable via `chat.plugins.marketplaces`) or installed from a Git repo with `Chat: Install Plugin From Source`.

For foundry, the longer-term play may be a `.claude-plugin/plugin.json` so the same artifact installs into Claude Code (where bob/alf already run) AND VS Code agent mode. [UNVERIFIED — confirm bidirectional install once plugin GA lands.]

---

## 7. Publishing and distribution (Marketplace, May 2026)

### 7.1 Publisher account

- **Free.** Create at `marketplace.visualstudio.com` → Publish extensions → "Create publisher". Backed by Azure DevOps.
- Authentication for `vsce publish` is via a **Personal Access Token (PAT)** scoped `Marketplace (Manage)`.
- A publisher needs to have at least one extension live for ≥ 6 months before requesting domain verification.

### 7.2 Manifest essentials

Required fields beyond a normal npm `package.json`:
- `name` — unique per publisher.
- `publisher` — your publisher id.
- `engines.vscode` — minimum supported version.
- `categories` — at least one. Common Copilot-related: `Chat`, `AI`, `Other`, `Programming Languages`.
- `activationEvents` — must include `onChatParticipant:<id>` and/or `onLanguageModelTool:<name>` etc.
- `contributes` — your declarations.

Optional but recommended: `icon`, `repository`, `pricing` ("Free" or "Trial", needs `vsce ≥ 2.10.0`), `sponsor`, `keywords` (max 30).

Asset rules: SVG icons banned unless from trusted providers; README image URLs must be HTTPS.

### 7.3 Tooling

```bash
npm install -g @vscode/vsce
vsce package                      # produces foundry-0.1.0.vsix
vsce publish                      # uses PAT from VSCE_PAT env var or login
vsce publish --pre-release        # mark as pre-release; users opt in
```

### 7.4 Review timeline

- **No pre-publication editorial review.** Microsoft scans extensions post-publish for malware and removes flagged items.
- Abuse reports are typically reviewed within one business day.
- Domain verification (for the verified-publisher checkmark): ~5 business days.
- Functionally, your extension is live within minutes of `vsce publish` returning.

### 7.5 Sideload / private distribution

Three options, in order of formality:

1. **`.vsix` file** — `vsce package` produces a sideloadable file. Users install via "Install from VSIX…" or `code --install-extension foo.vsix`. No marketplace involvement.
2. **Private Marketplace** — Microsoft launched a private VS Code Marketplace (Nov 2025) for teams that want a curated, secure hub without going public. [Source: VS Code blog post on private marketplace.]
3. **Open VSX** — community Eclipse-hosted marketplace; commonly used by VSCodium and JetBrains Fleet users. Worth dual-publishing for reach.

Enterprise distribution patterns: shared file share + `code --install-extension`, MDM push, or self-hosted Open VSX instance.

---

## 8. Reference open-source extensions to study

| Extension | What to learn from it | URL |
|---|---|---|
| `microsoft/vscode-extension-samples` (chat-sample) | Canonical examples — `simple.ts`, `chatUtilsSample.ts`, `toolParticipant.ts` | https://github.com/microsoft/vscode-extension-samples/tree/main/chat-sample |
| `microsoft/vscode-extension-samples` (mcp-extension-sample) | Extension-contributed MCP server provider | https://github.com/microsoft/vscode-extension-samples/tree/main/mcp-extension-sample |
| `microsoft/vscode-extension-samples` (chat-model-provider-sample) | `registerLanguageModelChatProvider` end-to-end | https://github.com/microsoft/vscode-extension-samples/tree/main/chat-model-provider-sample |
| `microsoft/vscode-extension-samples` (chat-tutorial) | Walkthrough used by the official chat-tutorial doc | https://github.com/microsoft/vscode-extension-samples/tree/main/chat-tutorial |
| `microsoft/vscode-copilot-chat` | Microsoft's own Copilot Chat extension — open-sourced under MIT in 2026, 9.9k stars. Read for production-grade patterns: agent skills, chat participants, MCP integration, prompt-tsx usage | https://github.com/microsoft/vscode-copilot-chat |
| `microsoft/vscode-chat-extension-utils` | The official "do not write the tool-calling loop yourself" helper | https://github.com/microsoft/vscode-chat-extension-utils |
| `microsoft/vscode-prompt-tsx` | TSX-based prompt rendering with priority-based pruning for context windows | https://github.com/microsoft/vscode-prompt-tsx |
| `cline/cline` (saoudrizwan.claude-dev) | 5M+ install autonomous coding agent. Reads as `vscode.lm` consumer + sidebar UI + own tool registry. Good study for "I run my own agent loop, optionally backed by Copilot models" pattern | https://github.com/cline/cline |
| Continue.dev | Open-source chat + autocomplete extension; focus on `@codebase` retrieval and local-model BYOK | https://github.com/continuedev/continue |
| Roo Code | Cline fork with Architect/Act/Ask "Modes" — useful for studying multi-mode agent UX inside one extension | https://github.com/RooCodeInc/Roo-Code |

[UNVERIFIED] Recent install rankings (Visual Studio Magazine, Oct 2025) place Cline, BLACKBOXAI Agent, Continue, OpenAI Codex, Roo Code, and Qodo Gen as the top six agentic VS Code extensions. Numbers shift weekly.

---

## 9. Code skeleton — minimum viable `package.json` for a hybrid foundry extension

Combines Chat Participant (for `@foundry` UX) + Language Model Tools (for agent-mode invocation) + MCP server contribution (for the heavy orchestration tools):

```json
{
  "name": "vs-code-foundry",
  "displayName": "Foundry",
  "description": "VS Code front-end for the forge / bob / alf agent stack",
  "version": "0.1.0",
  "publisher": "joogy06",
  "license": "MIT",
  "engines": { "vscode": "^1.119.0" },
  "categories": ["Chat", "AI", "Other"],
  "main": "./out/extension.js",
  "activationEvents": [
    "onChatParticipant:vs-code-foundry.foundry",
    "onLanguageModelTool:foundry_runForge",
    "onLanguageModelTool:foundry_handoffBob",
    "onLanguageModelTool:foundry_reviewAlf",
    "onStartupFinished"
  ],
  "contributes": {
    "chatParticipants": [{
      "id": "vs-code-foundry.foundry",
      "name": "foundry",
      "fullName": "Foundry",
      "description": "Route to forge (design) / bob (build) / alf (review)",
      "isSticky": true,
      "commands": [
        { "name": "design", "description": "Run forge design pass" },
        { "name": "build",  "description": "Hand off to bob" },
        { "name": "review", "description": "Run alf review" }
      ]
    }],
    "languageModelTools": [
      {
        "name": "foundry_runForge",
        "displayName": "Forge: design",
        "toolReferenceName": "runForge",
        "modelDescription": "Run forge design exploration. Use for brainstorming, architecture decisions, multi-approach evaluation.",
        "userDescription": "Run the Forge design agent",
        "canBeReferencedInPrompt": true,
        "icon": "$(beaker)",
        "tags": ["foundry"],
        "inputSchema": {
          "type": "object",
          "properties": { "prompt": { "type": "string" } },
          "required": ["prompt"]
        }
      },
      {
        "name": "foundry_handoffBob",
        "displayName": "Bob: execute",
        "modelDescription": "Hand off a frozen design to bob for autonomous implementation. Bob writes files and runs tests.",
        "userDescription": "Hand off to the Bob executor",
        "tags": ["foundry"],
        "inputSchema": {
          "type": "object",
          "properties": { "designId": { "type": "string" } },
          "required": ["designId"]
        }
      },
      {
        "name": "foundry_reviewAlf",
        "displayName": "Alf: review",
        "modelDescription": "Run alf evolution review for staleness, drift, gaps in the current codebase or skill.",
        "userDescription": "Run the Alf reviewer",
        "tags": ["foundry"],
        "inputSchema": {
          "type": "object",
          "properties": { "scope": { "type": "string" } }
        }
      }
    ],
    "mcpServerDefinitionProviders": [
      { "id": "foundry-mcp", "label": "Foundry MCP server" }
    ],
    "configuration": {
      "title": "Foundry",
      "properties": {
        "foundry.cliPath":   { "type": "string", "default": "claude", "description": "Path to the Claude CLI" },
        "foundry.workspace": { "type": "string", "default": "${workspaceFolder}", "description": "Project root passed to agents" }
      }
    },
    "commands": [
      { "command": "foundry.openPanel", "title": "Foundry: Open" },
      { "command": "foundry.installMcp", "title": "Foundry: Reinstall MCP server" }
    ]
  },
  "scripts": {
    "build":   "tsc -p ./",
    "watch":   "tsc -watch -p ./",
    "package": "vsce package",
    "publish": "vsce publish"
  },
  "devDependencies": {
    "@types/node":   "^20.0.0",
    "@types/vscode": "^1.119.0",
    "@vscode/vsce":  "^3.0.0",
    "typescript":    "^5.6.0"
  },
  "dependencies": {
    "@vscode/chat-extension-utils": "^0.1.0",
    "@vscode/prompt-tsx":           "^0.4.0"
  }
}
```

---

## 10. 2026-specific extension API additions worth knowing

From the 1.116 → 1.119 release notes:

- **v1.116 (Feb 2026)**: GitHub Copilot Chat is now a **built-in extension** in VS Code (no separate install). Practical implication: you can assume `vscode.lm` is wired up out of the box.
- **v1.117 (Mar 2026)**: BYOK / **Language Model Chat Provider API finalized**. Extensions can ship their own model that shows up in the Copilot model picker. Incremental chat rendering.
- **v1.118 (Apr 2026)**: Workspace-level `.mcp.json` support. **Skill context isolation** (`context: fork`). New "Chat Customizations Evaluations" extension (`ms-vscode.vscode-chat-customizations-evaluations`) that lints prompt files / agents / skills / instructions.
- **v1.119 (May 6, 2026)**: **Agent Skills GA** — `.github/skills/` and `.claude/skills/` auto-detected. **Agent Plugins (preview)** — `chat.plugins.enabled` to opt in. **OpenTelemetry GenAI traces** for agent sessions. Smarter prompt caching and deferred tool loading (lower token use). **TypeScript-only authoring** (no transpile step) for VS Code extensions.
- **Edit Mode** is deprecated since v1.110 and slated for full removal in v1.125. Don't build new things on it.

---

## 11. Scoping a "vs-code-foundry" extension — minimum viable shape

**Claim:** the smallest useful extension that proxies forge/bob/alf into VS Code Copilot is roughly **800–1,500 lines of TypeScript** plus a `package.json` and an icon. Most of the work is process orchestration, not VS Code surface area.

### 11.1 Recommended architecture

```
vs-code-foundry/
├── package.json                    # the manifest above
├── src/
│   ├── extension.ts                # activate(): register participant + tools + MCP provider
│   ├── chatParticipant.ts          # @foundry handler (uses chat-extension-utils)
│   ├── tools/
│   │   ├── runForge.ts             # vscode.LanguageModelTool implementations
│   │   ├── handoffBob.ts
│   │   └── reviewAlf.ts
│   ├── mcp/
│   │   ├── provider.ts             # registerMcpServerDefinitionProvider
│   │   └── server.ts               # the actual MCP server (Node, runs as subprocess)
│   ├── cli/
│   │   ├── claudeRunner.ts         # spawn `claude -p "..."`, stream stdout
│   │   └── env.ts                  # workspace + env discovery
│   └── ui/
│       └── statusBar.ts            # optional: status item for "Forge running…"
├── skills/                         # optional: ship a skill bundle
│   └── foundry-router/SKILL.md
├── .claude-plugin/plugin.json      # optional: cross-tool plugin manifest
├── icon.png
└── README.md
```

### 11.2 Effort breakdown ([UNVERIFIED] — engineering estimates)

| Surface | LOC | Days |
|---|---|---|
| `package.json` + icon + README | — | 0.5 |
| Chat participant + slash commands | ~150 | 1 |
| 3 LM tools (runForge, handoffBob, reviewAlf) | ~300 | 1.5 |
| MCP server provider + minimal MCP server | ~400 | 2 |
| CLI runner (spawn `claude`, stream output) | ~200 | 1 |
| Settings + status bar | ~100 | 0.5 |
| Tests + CI + vsce package | — | 1 |
| **Total** | **~1,200 LOC** | **~7.5 dev-days** |

### 11.3 Hard architectural choices

1. **Chat participant or not?** Yes if `@foundry` matters; no if you only want agent-mode tool invocation. The agent-only path is *more idiomatic for 2026*.
2. **MCP server lifecycle** — bundle inside the extension (better UX, larger package) vs. require separate install (smaller, more friction). Bundle.
3. **Process model for forge/bob/alf** — (A) spawn `claude -p "..."` per request: simple, stateless. (B) long-lived `claude` session per workspace via the agent SDK: richer, but you own session state. Start with (A).
4. **Authentication** — assume a `claude` install. `which claude` on activation; offer install if missing.
5. **Cross-tool reuse** — ship `.claude-plugin/plugin.json` so Claude Code users get the same tools. Plugin format is preview but stable enough to bet on.

### 11.4 What you do NOT need

- Language Model Chat Provider — not shipping a model.
- Inline completions — irrelevant to foundry.
- Webview UI — agent mode and chat are the UX. Skip in v0.1.
- A custom agent (`.agent.md`) — optional; ship a skill `foundry-router` instead, invoked as `/foundry-router`.

### 11.5 Recommended v0.1 cut

Ship just three things:
1. **One MCP server** (contributed via `mcpServerDefinitionProviders`) exposing `runForge`, `handoffBob`, `reviewAlf` tools. Users get them automatically in agent mode.
2. **One chat participant** `@foundry` for branding and explicit slash commands.
3. **One skill** `foundry-router` in `.github/skills/` describing when to use which agent.

That gets you on the marketplace with ~600 LOC of TypeScript and ~400 LOC of MCP server (Node, stdio). Total ~1,000 LOC, ~5 dev-days, $0 publisher cost.

---

## 12. Things I could not fully verify — flagged as [UNVERIFIED]

- The exact set of Copilot model `family` values that resolve in 2026 for each subscription tier. The docs name `gpt-4o`, `gpt-4o-mini`, `o1`, `o1-mini`, `claude-3.5-sonnet`, but availability varies by region, tenant policy, and whether the user is on Free/Pro/Business/Enterprise.
- Whether `.claude-plugin/plugin.json` installed via VS Code agent-plugin path automatically also lights up in Claude Code (the docs claim cross-compatibility, but I did not load both clients to confirm round-trip).
- Recent install counts for Cline/Continue/Roo (from a Visual Studio Magazine Oct 2025 article); these change quickly.
- The exact dev-day estimates in §11.2 — these are engineering guesses, not measured numbers.
- Whether `vscode.lm.tools` (the global collection) is truly stable in 2026 or still a `proposed` API — I saw it in code samples but did not see an explicit "finalized" callout.

---

## Sources

- [Language Model API | VS Code Extension API](https://code.visualstudio.com/api/extension-guides/ai/language-model)
- [Chat Participant API | VS Code Extension API](https://code.visualstudio.com/api/extension-guides/ai/chat)
- [Language Model Tool API | VS Code Extension API](https://code.visualstudio.com/api/extension-guides/ai/tools)
- [Language Model Chat Provider API | VS Code Extension API](https://code.visualstudio.com/api/extension-guides/ai/language-model-chat-provider)
- [MCP developer guide | VS Code Extension API](https://code.visualstudio.com/api/extension-guides/ai/mcp)
- [AI extensibility in VS Code | VS Code Extension API](https://code.visualstudio.com/docs/copilot/copilot-extensibility-overview)
- [Custom agents in VS Code](https://code.visualstudio.com/docs/copilot/customization/custom-agents)
- [Use Agent Skills in VS Code](https://code.visualstudio.com/docs/copilot/customization/agent-skills)
- [Agent plugins in VS Code (Preview)](https://code.visualstudio.com/docs/copilot/customization/agent-plugins)
- [Using agents in Visual Studio Code](https://code.visualstudio.com/docs/copilot/agents/overview)
- [VS Code 1.117 release notes](https://code.visualstudio.com/updates/v1_117)
- [VS Code 1.118 release notes](https://code.visualstudio.com/updates/v1_118)
- [VS Code 1.119 release notes (May 6, 2026)](https://code.visualstudio.com/updates/v1_119)
- [VS Code API reference](https://code.visualstudio.com/api/references/vscode-api)
- [Activation Events reference](https://code.visualstudio.com/api/references/activation-events)
- [Publishing Extensions](https://code.visualstudio.com/api/working-with-extensions/publishing-extension)
- [Private Marketplace announcement (Nov 2025)](https://code.visualstudio.com/blogs/2025/11/18/privatemarketplace)
- [microsoft/vscode-extension-samples](https://github.com/microsoft/vscode-extension-samples)
- [microsoft/vscode-extension-samples — chat-sample](https://github.com/microsoft/vscode-extension-samples/tree/main/chat-sample)
- [microsoft/vscode-copilot-chat (open-source Copilot Chat)](https://github.com/microsoft/vscode-copilot-chat)
- [microsoft/vscode-chat-extension-utils](https://github.com/microsoft/vscode-chat-extension-utils)
- [microsoft/vscode-prompt-tsx](https://github.com/microsoft/vscode-prompt-tsx)
- [@vscode/prompt-tsx on npm](https://www.npmjs.com/package/@vscode/prompt-tsx)
- [Cline (saoudrizwan.claude-dev) on Marketplace](https://marketplace.visualstudio.com/items?itemName=saoudrizwan.claude-dev)
- [Cline on GitHub](https://github.com/cline/cline)
- [Cline docs — VS Code LM API provider](https://docs.cline.bot/provider-config/vscode-language-model-api)
- [GitHub Changelog: Copilot in VS Code, April 2026 releases](https://github.blog/changelog/2026-05-06-github-copilot-in-visual-studio-code-april-releases/)
- [Visual Studio Magazine — Top Agentic AI Tools for VS Code by installs (Oct 2025)](https://visualstudiomagazine.com/articles/2025/10/07/top-agentic-ai-tools-for-vs-code-according-to-installs.aspx)
- [Visual Studio Magazine — VS Code Updates Boost AI Agents (Apr 2026)](https://visualstudiomagazine.com/articles/2026/04/16/vs-code-updates-boost-ai-agents-terminal-control-and-copilot-workflow.aspx)
- [Adding an MCP Server to a VS Code Extension — Ken Muse](https://www.kenmuse.com/blog/adding-mcp-server-to-vs-code-extension/)
