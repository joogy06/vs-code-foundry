# VS Code GitHub Copilot — Customization Layers (Modes, Agents, Participants, Prompts, Instructions)

**Research date:** 2026-05-11
**Research scope:** May 2026 state of customization in VS Code Copilot, GitHub Copilot CLI, GitHub Copilot Cloud Agent. Mapping target: forge / bob / alf / pa ecosystem in `~/.claude/`.

---

## TL;DR

1. **Chat modes were renamed to custom agents in early 2026.** `.chatmode.md` files now become `.agent.md` files (rename + move from `.github/chatmodes/` to `.github/agents/`). The functional contract is unchanged — same YAML frontmatter shape, expanded fields. Treat "chat mode" as a legacy synonym for "custom agent." [VERIFIED]
2. **There are six distinct, composable customization layers**, all loaded into a single chat session in a deterministic precedence stack:
   - **Custom instructions** — `.github/copilot-instructions.md` (always-on, workspace), `*.instructions.md` (glob-targeted via `applyTo`), `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`.
   - **Prompt files** — `.github/prompts/*.prompt.md`, invoked as `/promptname` slash commands.
   - **Custom agents** — `.github/agents/*.agent.md` (formerly chat modes); persistent personas with model + tool restrictions.
   - **Agent Skills** — `.github/skills/<name>/SKILL.md` directories conforming to the agentskills.io open standard. Same format as `~/.claude/skills/`. [VERIFIED]
   - **MCP servers** — `.vscode/mcp.json` (workspace) or user-level config.
   - **Hooks** — agent-scoped shell commands at lifecycle points (requires `chat.useCustomAgentHooks`). [PREVIEW]
3. **`.claude/agents/` and `.claude/skills/` are first-class directory locations in VS Code Copilot.** Microsoft / GitHub explicitly added detection for the Anthropic-style paths, including `~/.claude/CLAUDE.md` for user-level instructions. Our existing forge/bob/alf/pa skill ecosystem is **directly portable with zero file moves**, provided the SKILL.md files conform to the agentskills.io spec (lowercase `name`, ≤1024 char `description`). [VERIFIED]
4. **Chat participants (`@my-bot`) and custom agents are *different things*.** Participants are an Extension-API construct (TypeScript code, registered in `package.json`, ships in a `.vsix`), used when you need real code (custom UI, follow-up providers, response streaming). Custom agents are pure markdown configurations, no extension required. Use participants only if you genuinely need to run TypeScript inside VS Code; use custom agents for everything else. [VERIFIED]
5. **GitHub Copilot Coding Agent (cloud) reads the same `.agent.md` files**, plus `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.github/copilot-instructions.md`, `.github/instructions/**/*.instructions.md`. Cross-platform sharing of an agent definition is realistic — write it once, run it locally in VS Code, in the CLI, and in the cloud. [VERIFIED]
6. **Security model:** terminal commands, file edits outside workspace, MCP tool calls, and web-fetch all require explicit user approval by default. Auto-approval is configurable per-tool with regex/glob rules; enterprise has registry-based MCP allowlisting via `ChatToolsEligibleForAutoApproval` policy. Sandboxing for stdio MCP servers is available on macOS/Linux. [VERIFIED]
7. **Recommended forge/bob/alf/pa mapping** (full justification in §8): forge → custom agent + prompt file `/forge`, bob → custom agent with `agents: [verification-arbiter, ...]` subagents, alf → custom agent + scheduled GitHub Action, pa → MCP server (`pa-server`) plus thin custom agent.

---

## 1. Chat Modes — file format, location, invocation, what they control

**Status: superseded.** Chat modes still work as a legacy concept but have been **renamed to custom agents**. The official VS Code docs (`code.visualstudio.com/docs/copilot/chat/chat-modes`) now redirect users to `.../docs/copilot/customization/custom-agents`. [VERIFIED]

| Aspect | Legacy (chat mode) | Current (custom agent) |
|---|---|---|
| File extension | `.chatmode.md` | `.agent.md` |
| Workspace location | `.github/chatmodes/` | `.github/agents/` |
| User location | (profile dir) | `~/.copilot/agents/` (also `.claude/agents/`, `~/.claude/agents/`) |
| Invocation | Mode picker in chat input | Agent picker dropdown OR `/agents` OR direct selection |
| Frontmatter fields | `description`, `tools`, `model` | Same + `agents`, `handoffs`, `user-invocable`, `target`, `mcp-servers`, `hooks`, `argument-hint`, `disable-model-invocation` |

**Migration:** "If you have existing `.chatmode.md` files, rename them to `.agent.md` to convert them to the new custom agent format and place them in the appropriate location to continue using them." (VS Code custom-agents docs, quoted verbatim.)

**Built-in agent picker still has three modes:** Ask, Edit (in some surfaces called Local Agent), Agent. Plus a fourth, **Plan**, which auto-hands off to an implementation agent when the plan is approved. (`code.visualstudio.com/docs/copilot/agents/overview`)

What the agent (formerly mode) controls:
- **Persistent persona** (the markdown body is prepended to every user prompt while the agent is selected)
- **Tool allowlist** (`tools` array; supports `<server>/*` for MCP server-wide grant)
- **Model selection** (`model` string or array; tries each in order)
- **Subagent allowlist** (`agents` array, `*` for all, `[]` to forbid)
- **Visibility in dropdown** (`user-invocable`)
- **Target environment** (`target: vscode | github-copilot`; omit for both)

---

## 2. Chat Participants — Extension API construct

**GA status:** Chat Participant API was finalized in 2025 and is GA in 2026. [VERIFIED via `code.visualstudio.com/api/extension-guides/ai/chat`]

**What it is:** A TypeScript construct registered by a VS Code extension. The extension declares the participant in `package.json`:

```json
{
  "contributes": {
    "chatParticipants": [{
      "id": "chat-sample.my-participant",
      "name": "my-participant",
      "fullName": "My Participant",
      "description": "What can I teach you?",
      "isSticky": true,
      "commands": [
        { "name": "teach", "description": "Pick a CS concept and explain it" }
      ],
      "disambiguation": [{
        "category": "tutoring",
        "description": "User wants informal CS learning",
        "examples": ["Teach me C++ pointers", "Explain linked lists"]
      }]
    }]
  }
}
```

And implements a request handler in TypeScript:

```typescript
const handler: vscode.ChatRequestHandler = async (request, context, stream, token) => {
  // request.prompt, request.command, request.model, request.location
  const response = await request.model.sendRequest([
    vscode.LanguageModelChatMessage.User(systemPrompt),
    ...history,
    vscode.LanguageModelChatMessage.User(request.prompt)
  ], {}, token);
  for await (const fragment of response.text) stream.markdown(fragment);
  return { metadata: { command: request.command } };
};

const cat = vscode.chat.createChatParticipant('chat-sample.my-participant', handler);
cat.iconPath = vscode.Uri.joinPath(context.extensionUri, 'icon.png');
cat.followupProvider = { provideFollowups(result, ctx, tok) { /* ... */ } };
```

### Differences from custom agents

| Capability | Custom Agent (`.agent.md`) | Chat Participant (extension) |
|---|---|---|
| Distribution | Markdown file in repo / user dir | `.vsix` package, marketplace install |
| Invocation | Agent dropdown picker | `@participant-name` mention |
| Programmable response stream | No | Yes (`stream.markdown`, `stream.button`, `stream.filetree`, `stream.anchor`, `stream.reference`) |
| Custom UI (buttons, file trees) | No | Yes |
| Followup-question provider | No | Yes (`followupProvider`) |
| Custom slash commands inside the participant | No (the participant *is* a slash command of sorts) | Yes (`commands` in `package.json`) |
| Disambiguation routing (LLM picks participant from examples) | No | Yes |
| Activation cost | Free (just a file) | Requires extension lifecycle (activate / publish / sign) |
| Tool invocation | Declarative `tools` list | Programmatic via `vscode.lm.invokeTool()` |
| MCP integration | Declarative `mcp-servers` | Programmatic MCP client calls |

**Rule of thumb:** if the persona is purely prompt-engineering + tool/MCP wiring, use a custom agent. If you need real code (custom UI rendering, file-tree pickers, stateful follow-ups, disambiguation by example), build a participant.

---

## 3. "Custom agents" beyond chat participants

There are **three distinct concepts** all called "custom agent" in 2026 — they share the `.agent.md` file format but operate in different runtimes:

### 3a. VS Code custom agents
- **Source:** `.github/agents/*.agent.md` (workspace) or `~/.copilot/agents/*.agent.md` (user) or `.claude/agents/`, `~/.claude/agents/`
- **Runs in:** VS Code Copilot Chat panel
- **Doc:** `code.visualstudio.com/docs/copilot/customization/custom-agents`

### 3b. GitHub Copilot Coding Agent (cloud) custom agents
- **Source:** `.github/agents/CUSTOM-AGENT-NAME.agent.md` (repo) or `agents/CUSTOM-AGENT-NAME.agent.md` in a `.github-private` repo (org-wide)
- **Runs in:** GitHub.com cloud agent assigned to issues/PRs
- **Plans required:** Pro, Pro+, Business, Enterprise
- **Doc:** `docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/customize-cloud-agent/create-custom-agents`
- **Discovery:** "go back to the agents tab and refresh the page" after committing to default branch; agent appears in dropdown for issue/PR assignment

### 3c. GitHub Copilot CLI custom agents
- **Source:** `.github/agents/` (repo) or `~/.copilot/agents/` (user). User-level wins on name collision.
- **Runs in:** `copilot` CLI, both interactive and headless
- **Invocation:**
  - `/agent` slash command → picker
  - `copilot --agent security-auditor --prompt "..."` headless flag
  - Agent name = filename without `.agent.md` extension
- **Doc:** `docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/create-custom-agents-for-cli`

### 3d. Visual Studio (Windows IDE) custom agents
Confirms the cross-product agent ecosystem — same `.agent.md` format, requires Visual Studio 2026 v18.4+, supports user-level definitions in `%USERPROFILE%\.github\agents\` (configurable in Tools > Options > GitHub > Copilot). Built-in agents include `@debugger`, `@profiler`, `@test`, `@modernize`. (`learn.microsoft.com/.../copilot-specialized-agents`)

### Cross-platform `target` field

The `target` frontmatter field controls which runtime picks up the agent:
- `target: vscode` — VS Code only
- `target: github-copilot` — Cloud coding agent only
- omit — both

This is the lever for environment-specific agent variants.

### "Subagents" — yes, they're real

The `agents` frontmatter field on a custom agent declares which other agents it can hand off to. A handoff produces a button in chat:

```yaml
handoffs:
  - label: "Implement Plan"
    agent: implementer
    prompt: "Now implement the plan above"
    send: false  # don't auto-submit, let user review
    model: "Claude Opus 4.7 (anthropic)"
```

Settings that govern subagent recursion:
- `chat.subagents.allowInvocationsFromSubagents` — gate nested calls
- `disable-model-invocation: true` on the agent file — agent can only be invoked manually, never by a parent

This is how the "bob spawns subagents" pattern maps cleanly: bob is a custom agent with `agents: [verification-arbiter, design-drift-arbiter, visual-arbiter, ...]`.

---

## 4. `.github/copilot-instructions.md` and `AGENTS.md`

### 4a. `.github/copilot-instructions.md`
- **Path:** `.github/copilot-instructions.md` at repo root, single file per workspace
- **Format:** plain Markdown, no frontmatter
- **Scope:** always-on, workspace-wide
- **User-level equivalent:** `$HOME/.copilot/copilot-instructions.md`
- **Loaded into:** every chat request automatically (does not apply to inline code-completion suggestions)
- **Size limit:** [UNVERIFIED] — no official cap documented; in practice, treat ≤8 KB as the safe budget

### 4b. `*.instructions.md` (glob-targeted)
- **Path:** `.github/instructions/**/*.instructions.md` (workspace) or `~/.copilot/instructions/` (user)
- **Format:** Markdown with YAML frontmatter
- **Frontmatter:**
  ```yaml
  ---
  name: 'TypeScript style'
  description: 'Style rules for TS files'
  applyTo: '**/*.ts,**/*.tsx'
  ---
  ```
- **Selection:** files whose path matches the `applyTo` glob inject this block into context
- **`applyTo: '**'`** = behaves like `copilot-instructions.md`

### 4c. `AGENTS.md` — open standard
- **Spec maintainer:** Linux Foundation's Agentic AI Foundation (`agents.md/`). Cross-tool spec.
- **Path:** `AGENTS.md` at repo root + optionally nested `AGENTS.md` files in subprojects
- **Format:** standard Markdown, no required frontmatter
- **Hierarchy rule:** "Closest AGENTS.md to the file being edited wins. Nested files in subprojects override root-level instructions. Explicit user prompts override all documented guidelines."
- **Recommended sections** (per GitHub's "How to write a great AGENTS.md" blog, May 2026, analysis of 2,500+ repos):
  1. Project overview
  2. Build / test / dev commands
  3. Code style
  4. Testing instructions
  5. Security considerations
  6. Commit & PR guidelines
- **Tools that read it:** OpenAI Codex, Google Jules, Cursor, Aider, VS Code, GitHub Copilot Coding Agent, Devin, Windsurf, JetBrains Junie, Gemini CLI, Amp, RooCode, Kilo Code, Phoenix, Semgrep, Ona, UiPath, Augment Code (20+ tools listed at agents.md)

### 4d. `CLAUDE.md` and `GEMINI.md`
Per the GitHub Copilot Coding Agent changelog (2025-08-28), the cloud agent reads `CLAUDE.md` and `GEMINI.md` "alongside" the GitHub formats. VS Code reads `CLAUDE.md` natively (with `chat.useClaudeMdFile` setting), at paths `CLAUDE.md`, `.claude/CLAUDE.md`, `~/.claude/CLAUDE.md`, `CLAUDE.local.md`. **GEMINI.md is cloud-agent-only** — VS Code does not natively read it. [VERIFIED]

### 4e. Hierarchy / precedence

The official VS Code custom-instructions docs state the conflict-resolution order is:

1. **Personal instructions** (user-level files) — highest priority
2. **Repository instructions** (`.github/copilot-instructions.md` or `AGENTS.md` at root)
3. **Organization instructions** — lowest priority

When no conflicts exist, all applicable files are concatenated into the chat context. The "References" section of any chat response lists exactly which files were injected — this is the official debugging mechanism.

Independent community analysis (`alexop.dev/.../whats-new-vscode-copilot-january-2026/`, `rajc.work/.../understanding-vscode-copilot-chat-architecture/`) describes a six-layer stack — personal settings → copilot-instructions.md → *.instructions.md → AGENTS.md → Skill (if matched) → custom agent prompt — but **this layering is not formalized in primary docs** and should be treated as [UNVERIFIED inference] until VS Code publishes a "customization concepts" page covering it.

### 4f. Settings keys (workspace `.vscode/settings.json` or user)

| Setting | Purpose |
|---|---|
| `chat.useAgentsMdFile` | Enable `AGENTS.md` detection (workspace root) |
| `chat.useNestedAgentsMdFiles` | Enable nested `AGENTS.md` (experimental) |
| `chat.useClaudeMdFile` | Enable `CLAUDE.md` detection |
| `chat.instructionsFilesLocations` | Add custom paths for `*.instructions.md` |
| `chat.agentFilesLocations` | Add custom paths for `*.agent.md` |
| `chat.agentSkillsLocations` | Add custom paths for SKILL.md skills |
| `chat.promptFilesLocations` | Add custom paths for `*.prompt.md` |
| `chat.useCustomizationsInParentRepositories` | Walk up the dir tree to repo root (monorepo) |
| `chat.useCustomAgentHooks` | Enable agent-scoped hooks (preview) |
| `github.copilot.chat.organizationInstructions.enabled` | Discover org-level instructions |
| `github.copilot.chat.organizationCustomAgents.enabled` | Discover org-level custom agents |
| `github.copilot.chat.skillTool.enabled` | Enable forked-context skills (experimental) |

---

## 5. Prompt Files — `.github/prompts/<name>.prompt.md`

Prompt files are **slash-command-invokable reusable prompts**. They differ from custom agents in that they're one-shot (run, return result, dismissed) versus a custom agent which is a persistent persona for a multi-turn session.

### File format

- **Extension:** `.prompt.md`
- **Workspace location:** `.github/prompts/`
- **User location:** VS Code user data dir (configurable via `chat.promptFilesLocations`)
- **Markdown body:** the prompt itself
- **Optional YAML frontmatter:**

```yaml
---
description: "Generate unit tests for selected code"
name: gen-tests                    # slash command name; defaults to filename
argument-hint: "<framework name>"  # placeholder shown in chat input
agent: agent                       # ask | agent | plan | <custom-agent-name>
model: "Claude Opus 4.7 (anthropic)"
tools:
  - search/codebase
  - edit/applyPatch
  - "#tool:browser"
---

# Generate unit tests

Generate ${input:framework:Vitest} unit tests for ${selection}.
Cover happy-path, edge cases (null/empty), and one error path.
Save to a sibling `__tests__/` directory.
```

### Variable substitution

- `${input:varName}` — prompts user for input
- `${input:varName:placeholder}` — with default placeholder text
- `${selection}` — currently selected editor text
- Markdown links to relative files include those files as references

### Tool-precedence rule
"When tools appear in both custom agent and prompt file configurations, the prompt file's tools take precedence." (VS Code custom-agents docs)

### Invocation
1. Type `/promptname` in chat input — autocomplete shows description
2. Run **Chat: Run Prompt** from Command Palette
3. Click play icon while editing the `.prompt.md` file

### Generation: `/create-prompt`
Type `/create-prompt` in chat and describe the task. The agent asks clarifying questions, generates the file with appropriate frontmatter, and offers workspace vs user storage.

---

## 6. Composition — can all layers coexist in one session?

**Yes, by design.** A single chat turn can have *all* of the following injected into context simultaneously:

```
┌─────────────────────────────────────────────────────────────────┐
│  System prompt (Copilot's baseline + selected agent's persona)  │
├─────────────────────────────────────────────────────────────────┤
│  Custom instructions:                                           │
│    - .github/copilot-instructions.md  (always)                  │
│    - AGENTS.md  (if chat.useAgentsMdFile, walks up tree)        │
│    - CLAUDE.md  (if chat.useClaudeMdFile)                       │
│    - All matching *.instructions.md files (applyTo glob)        │
│    - User-level instructions  (~/.copilot/instructions/)        │
├─────────────────────────────────────────────────────────────────┤
│  Custom agent (if selected) — persona body + tool allowlist     │
├─────────────────────────────────────────────────────────────────┤
│  Agent Skills (loaded on-demand when description matches)       │
├─────────────────────────────────────────────────────────────────┤
│  MCP server tools (declared in mcp.json, filtered by agent's    │
│    `tools` allowlist)                                           │
├─────────────────────────────────────────────────────────────────┤
│  Prompt file body (if invoked via slash command)                │
├─────────────────────────────────────────────────────────────────┤
│  Conversation history + user prompt                             │
└─────────────────────────────────────────────────────────────────┘
```

**Verification:** the **References** section in every chat response lists every file actually injected. Use the **Chat Debug** view to see the raw assembled prompt, system prompt, tool payloads, and context. (`code.visualstudio.com/docs/copilot/chat/copilot-chat`)

**Key composition rules:**
- Instructions: all matching files concatenated
- Custom agent: only one selected at a time per chat
- Skills: only those whose description (≤1024 char) matches the user request are loaded; full SKILL.md body is loaded only when matched (progressive disclosure, agentskills.io spec)
- Prompt files: invocation replaces the user's typed prompt with the prompt body (variables substituted)
- MCP tools: filtered by the active agent's `tools` allowlist
- Org-level instructions/agents: loaded last, lowest precedence

**Collision rule (verified):** "When tools appear in both custom agent and prompt file configurations, the prompt file's tools take precedence."

---

## 7. Security boundaries — who can run what

| Action | Default behavior | Override mechanism |
|---|---|---|
| Run terminal command | Explicit user approval per command | `chat.tools.terminal.autoApprove` regex rules; all subcommands must match |
| Edit a file in workspace | Diff editor; user accepts or rejects | `chat.tools.edits.autoApprove` glob (e.g., `"**/.env": false` to block) |
| MCP tool invocation | Explicit user approval per call | Approve at session / workspace / user scope |
| Web fetch (`web/fetch`) | Two-step: trust the domain, then approve fetched content | `ChatToolsEligibleForAutoApproval` enterprise policy |
| Read file outside workspace | Blocked by workspace-trust boundary | None — workspace trust must be granted to entire folder |
| Run shell command in untrusted workspace | Agent disabled entirely | Grant workspace trust |
| Install MCP server | User must add to `mcp.json` and approve first run | Org policy: `Registry-only` with internal MCP registry URL forces allowlist |
| Local stdio MCP server access to FS / network | Sandboxed if `sandboxEnabled: true` | macOS/Linux only; Windows sandbox not yet supported [VERIFIED for current state] |

### Enterprise / org policies

- **MCP allowlisting:** GitHub Copilot Business / Enterprise admins set an internal MCP registry URL in their org's Copilot policy page. With "Registry-only" mode, devs cannot use MCP servers outside the registry. Released for VS Code Stable as **public preview** in November 2025; Insiders since September 2025.
- **`ChatToolsEligibleForAutoApproval`:** policy that forces manual approval for specific tools (e.g., `execute/runInTerminal`, `web/fetch`). Bypasses any user-side auto-approval rule.
- **Custom agents at org level:** `github.copilot.chat.organizationCustomAgents.enabled` setting; org agents stored in `.github-private` repo, distributed to all org members.

### Prompt-injection mitigations
1. Two-step web-fetch (trust domain → approve content)
2. Workspace-trust boundary on file reads
3. Diff-editor review on every edit
4. MCP tool approval per-call (or per-scope)
5. Sandboxing for stdio MCP servers (Linux/macOS)

There is **no built-in scanner** for prompt-injection content in fetched/read text — defense relies on the approval gates and the user's review.

---

## 8. Mapping forge / bob / alf / pa onto VS Code Copilot — concrete recipe

### 8a. Skill ecosystem (`~/.claude/skills/`)
**Direct lift, zero conversion.** VS Code's Agent Skills support is the agentskills.io open standard — the same standard our skills already follow. Required adjustments per skill:
- `name` field must be lowercase, hyphens only, ≤64 chars (most of ours already comply)
- `description` ≤1024 chars (our descriptions are usually well under)
- Optional: `argument-hint`, `user-invocable`, `disable-model-invocation`, `context: fork`

VS Code looks for skills in: `.github/skills/`, `.claude/skills/`, `.agents/skills/` (workspace) and `~/.copilot/skills/`, `~/.claude/skills/`, `~/.agents/skills/` (user). Adding `~/.claude/skills/` to the user search path is automatic — **no symlinking needed**.

### 8b. Custom agents

| Our entity | Map to | File |
|---|---|---|
| forge skill | Custom agent + `/forge` prompt file | `~/.claude/agents/forge.agent.md` + `.github/prompts/forge.prompt.md` |
| bob agent | Custom agent with `agents: [verification-arbiter, design-drift-arbiter, ...]` | `~/.claude/agents/bob.agent.md` |
| alf agent | Custom agent + scheduled GitHub Action runner using cloud agent | `~/.claude/agents/alf.agent.md` (`target: github-copilot` for sweep mode) |
| pa agent | Thin custom agent + `pa-server` MCP server | `~/.claude/agents/pa.agent.md` + `.vscode/mcp.json` entry for pa-server |

### 8c. Instructions
- Global Anthropic-style instructions: `~/.claude/CLAUDE.md` is read natively (set `chat.useClaudeMdFile: true`).
- Per-project AGENTS.md at repo root for cross-tool projects (Codex, Cursor, Copilot all read it).
- Migrate `~/.claude/skills/_meta/hard-rules-checklist.md` content into `.github/copilot-instructions.md` for VS Code workspaces, OR keep referenced via Markdown link from CLAUDE.md (referenced files are auto-included).

### 8d. MCP integration
The pa-server MCP server already exists (per memory). Wire it into VS Code:

```json
// .vscode/mcp.json
{
  "servers": {
    "pa-server": {
      "type": "stdio",
      "command": "python",
      "args": ["-m", "pa_server"],
      "sandboxEnabled": true,
      "sandboxAllowedPaths": ["${workspaceFolder}"],
      "sandboxAllowedNetworkDomains": ["*.atlassian.net", "*.confluence.com"]
    }
  }
}
```

Then in `~/.claude/agents/pa.agent.md`:
```yaml
---
name: pa
description: Personal assistant — task lifecycle, Jira/Confluence sync, conflict resolution
tools:
  - "pa-server/*"
  - search/codebase
  - readfile
mcp-servers:
  - pa-server
model:
  - Claude Opus 4.7 (anthropic)
  - GPT-5.4 (openai)
target: vscode
---
```

### 8e. Cross-platform parity table

| Capability | VS Code | Visual Studio | JetBrains | Copilot CLI | Cloud Coding Agent |
|---|---|---|---|---|---|
| `*.agent.md` custom agents | yes | yes (18.4+) | partial (preview) | yes | yes |
| Agent Skills (SKILL.md) | yes | partial | partial | yes | yes |
| `*.prompt.md` slash commands | yes | yes (April 2026 update) | partial | yes | n/a |
| `AGENTS.md` instructions | yes | no | yes | yes | yes |
| `CLAUDE.md` instructions | yes (with setting) | no | no | no | yes |
| `GEMINI.md` instructions | no | no | no | no | yes |
| `.github/copilot-instructions.md` | yes | yes | yes | yes | yes |
| MCP servers | yes | yes | yes | yes | yes |

(Sources: VS Code customization docs, Microsoft Learn `copilot-specialized-agents`, GitHub Copilot CLI custom-agents docs, GitHub blog Aug-28-2025 + Apr-30-2026 changelogs.)

---

## 9. Examples

### 9a. Minimal `forge.agent.md` (VS Code)

```markdown
---
name: forge
description: Design + planning agent. Routes tasks through complexity tiers, spawns subagents.
model:
  - Claude Opus 4.7 (anthropic)
  - GPT-5.4 (openai)
tools:
  - search/codebase
  - readfile
  - editfiles
  - web/fetch
agents: [bob, verification-arbiter]
handoffs:
  - label: "Hand off to bob (implementation)"
    agent: bob
    prompt: "Implement the design above. Frozen contract map at .forge/contract-map.yaml."
    send: false
argument-hint: "<task description>"
target: vscode
---

# Forge

You are the canonical entry point for design + planning. Apply complexity routing
(TRIVIAL / SIMPLE / MEDIUM / COMPLEX) per ~/.claude/CLAUDE.md.

For COMPLEX tasks: run an adversarial brainstorm team via the
`adversarial-team-brainstorm` skill before producing a design doc.

Always end with a written contract-map and offer to hand off to bob.
```

### 9b. Minimal `forge.prompt.md`

```markdown
---
description: Quick-launch forge with a task description
agent: forge
argument-hint: "<task>"
---

Run forge on this task: ${input:task}

Apply complexity routing. If COMPLEX, spawn an adversarial brainstorm.
Use ${selection} as the change target if non-empty.
```

### 9c. Minimal `pa.agent.md` with MCP

(See §8d above.)

### 9d. AGENTS.md at repo root (universal)

```markdown
# Project: internal-rnd

R&D workspace for skill/agent creation. Publishes to ~/.claude/skills/ and
agent-foundry public repo.

## Build & test
- Lint skills: `bash ~/.claude/skills/_meta/scripts/lint-all.sh`
- Run unit tests: `pytest tests/`

## Code style
- Skills: SKILL.md with lowercase `name`, ≤1024 char `description`
- Python: black + ruff, line length 100
- No emojis in any committed file

## Boundaries
- Never add `Co-Authored-By: Claude` to commits (per ~/.claude/CLAUDE.md feedback)
- Never bypass git hooks (--no-verify forbidden)
- Always read PROJECT.md / history.md / tasks.md before starting work
```

---

## 10. Open questions / unverifiable

1. **`.github/copilot-instructions.md` size limit** — no official cap documented anywhere I found. [UNVERIFIED — empirically users report degradation past ~10 KB; treat ≤8 KB as safe.]
2. **Agent Skills `context: fork` semantics** — docs say "dedicated subagent execution (experimental)" but don't specify whether the forked context shares MCP server state, conversation history, or workspace trust. [UNVERIFIED]
3. **JetBrains custom-agent support** — listed as "partial / preview" in the 2026 ecosystem analyses; no canonical JetBrains doc found. [UNVERIFIED]
4. **GEMINI.md format inside the cloud agent** — confirmed as supported, but no spec page found showing required sections, frontmatter, or precedence vs CLAUDE.md when both present. [UNVERIFIED]
5. **Six-layer instruction precedence** described in community blogs (alexop.dev, rajc.work) is not formalized in primary VS Code docs. The primary docs only describe a 3-layer (personal > repo > org) ordering. [UNVERIFIED inference]
6. **`hooks` field in `.agent.md`** — exact lifecycle event names (pre-tool, post-tool, pre-edit, post-edit?) not enumerated in the docs I fetched. The setting `chat.useCustomAgentHooks` is preview. [PARTIALLY VERIFIED]
7. **Tool-name portability across platforms** — Microsoft Learn explicitly warns "Tool names vary across GitHub Copilot platforms. Verify tool names work in Visual Studio before deploying." A canonical name-mapping table between VS Code, Visual Studio, JetBrains, CLI does not exist publicly. [UNVERIFIED]
8. **AGENTS.md spec version number** — agents.md/ does not publish a version. [UNVERIFIED — appears to be v1 by convention]
9. **Cloud Coding Agent's exact `target: github-copilot` scope** — whether it includes both the github.com cloud agent and the GitHub.com chat surface (Copilot in PR/issue), or only the cloud coding agent. [UNVERIFIED]
10. **Whether VS Code chat participants can be invoked from within a custom agent's tool list** — unclear if a participant counts as a "tool" or only as a separate chat target. The docs describe them as orthogonal layers. [UNVERIFIED]

---

## 11. Sources

### Primary docs (verified, fetched)
- VS Code custom agents: <https://code.visualstudio.com/docs/copilot/customization/custom-agents>
- VS Code chat modes (legacy redirect): <https://code.visualstudio.com/docs/copilot/chat/chat-modes>
- VS Code custom instructions: <https://code.visualstudio.com/docs/copilot/customization/custom-instructions>
- VS Code prompt files: <https://code.visualstudio.com/docs/copilot/customization/prompt-files>
- VS Code Agent Skills: <https://code.visualstudio.com/docs/copilot/customization/agent-skills>
- VS Code customization overview: <https://code.visualstudio.com/docs/copilot/customization/overview>
- VS Code customization guide: <https://code.visualstudio.com/docs/copilot/guides/customize-copilot-guide>
- VS Code agents overview: <https://code.visualstudio.com/docs/copilot/agents/overview>
- VS Code chat overview: <https://code.visualstudio.com/docs/copilot/chat/copilot-chat>
- VS Code MCP servers: <https://code.visualstudio.com/docs/copilot/customization/mcp-servers>
- VS Code security: <https://code.visualstudio.com/docs/copilot/security>
- Chat Participant API guide: <https://code.visualstudio.com/api/extension-guides/ai/chat>
- Chat Participant tutorial: <https://code.visualstudio.com/api/extension-guides/ai/chat-tutorial>

### GitHub Docs
- Custom-instructions support matrix: <https://docs.github.com/en/copilot/reference/custom-instructions-support>
- Cloud agent custom agents: <https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/customize-cloud-agent/create-custom-agents>
- About custom agents: <https://docs.github.com/en/copilot/concepts/agents/cloud-agent/about-custom-agents>
- CLI custom agents: <https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/create-custom-agents-for-cli>

### Microsoft Learn (Visual Studio Windows IDE)
- Visual Studio custom agents: <https://learn.microsoft.com/en-us/visualstudio/ide/copilot-specialized-agents?view=visualstudio>

### Specs / open standards
- AGENTS.md spec: <https://agents.md/>
- agentskills.io specification: <https://agentskills.io/specification>
- agentskills.io GitHub repo: <https://github.com/agentskills/agentskills>

### Changelogs (primary)
- Coding Agent supports AGENTS.md (2025-08-28): <https://github.blog/changelog/2025-08-28-copilot-coding-agent-now-supports-agents-md-custom-instructions/>
- VS Code Copilot April 2026 release: <https://github.blog/changelog/2026-05-06-github-copilot-in-visual-studio-code-april-releases/>
- VS Code Copilot March 2026 release: <https://github.blog/changelog/2026-04-08-github-copilot-in-visual-studio-code-march-releases/>
- Internal MCP registry public preview (2025-11-18): <https://github.blog/changelog/2025-11-18-internal-mcp-registry-and-allowlist-controls-for-vs-code-stable-in-public-preview/>
- Internal MCP registry Insiders (2025-09-12): <https://github.blog/changelog/2025-09-12-internal-mcp-registry-and-allowlist-controls-for-vs-code-insiders/>
- Visual Studio April 2026 update: <https://github.blog/changelog/2026-04-30-github-copilot-in-visual-studio-april-update/>

### GitHub blog (analysis)
- How to write a great AGENTS.md (2,500+ repos analysis): <https://github.blog/ai-and-ml/github-copilot/how-to-write-a-great-agents-md-lessons-from-over-2500-repositories/>
- What's new with Copilot Coding Agent: <https://github.blog/ai-and-ml/github-copilot/whats-new-with-github-copilot-coding-agent/>

### Community / secondary (cross-checked)
- AwesomeCopilot chatmodes (legacy reference): <https://github.com/dfinke/awesome-copilot-chatmodes>
- AwesomeCopilot AGENTS.md examples: <https://github.com/github/awesome-copilot/blob/main/AGENTS.md>
- DeepWiki Chat Participants: <https://deepwiki.com/microsoft/vscode-copilot-chat/5.1-chat-participants-and-commands>
- Microsoft VS Code docs source: <https://github.com/microsoft/vscode-docs/blob/main/docs/copilot/customization/custom-agents.md>
- vscode-copilot-chat repo: <https://github.com/microsoft/vscode-copilot-chat>
