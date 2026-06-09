# VS Code GitHub Copilot — Multi-Model Support (May 2026)

> Research brief — Agent 4 (multi-model). Cutoff: 2026-05-11.
> Goal: equivalent of the local Claude + Codex + Gemini triple-model design loop, but inside ONE VS Code Copilot Chat session.
> Methodology: GitHub Docs + github.blog Changelog + code.visualstudio.com (LM API) + community discussions. Cross-checked across at least two sources where claims disagreed. `[UNVERIFIED]` flags single-source or speculative claims.

---

## TL;DR — what's actually achievable in May 2026

| Goal | Achievable today? | How |
|------|-------------------|-----|
| Pick Opus 4.7 for design, GPT-5.4 for review, Gemini 3.1 Pro for analysis IN ONE chat session | YES (with caveats) | Model picker dropdown OR `/model` slash mid-conversation OR per-message regenerate |
| Programmatically request a specific model from a chat participant | YES | `vscode.lm.selectChatModels({vendor, family, id})` — call **inside** a user-initiated handler |
| Agent loop spawns sub-task on a different model without polluting main thread | YES | Subagents (`runSubagent` tool) — context-isolated, model overridable per sub-call, max nesting 5 |
| All three models in parallel from one prompt | YES (CLI) / PARTIAL (VS Code) | `/fleet` in Copilot CLI dispatches parallel agents; VS Code subagents default sequential |
| Use your own Anthropic / OpenAI / Gemini API key (BYOK) instead of GitHub-hosted models | YES (Business+Enterprise only) | VS Code 1.117 (Apr 22, 2026) ships BYOK in chat; Copilot CLI got it Apr 7, 2026 |
| Cross-model orchestration "for free" on Copilot Pro ($10/mo) | NO | Opus removed from Pro tier Apr 20, 2026; Pro+ ($39/mo) needed for Opus 4.7; BYOK is Business/Enterprise only |

**Bottom line.** The three-CLI orchestration pattern from your local setup (Claude Code + Codex CLI + Gemini CLI) maps to two viable patterns in Copilot world:
1. **Pro+/Business in VS Code:** model picker + custom agents with `model:` fallback list + subagent delegation. One chat thread, three providers.
2. **Business/Enterprise + BYOK:** plug your own Anthropic/OpenAI/Google keys into Copilot, bypass GitHub quotas, route by task. Fully equivalent to your local CLI stack.

Pro tier alone ($10/mo) is now too restricted (no Opus, no BYOK) to replicate the pattern.

---

## 1. Model availability table (May 2026)

Source: [docs.github.com/en/copilot/reference/ai-models/supported-models](https://docs.github.com/en/copilot/reference/ai-models/supported-models) cross-checked against the [billing concepts page](https://docs.github.com/en/copilot/concepts/billing/copilot-requests) and [model multipliers for annual plans](https://docs.github.com/en/copilot/reference/copilot-billing/model-multipliers-for-annual-plans).

### Anthropic Claude

| Model | Exact ID in picker | Status | Plans (May 2026) | Premium multiplier (current / Jun 1, 2026) | Added / changed |
|---|---|---|---|---|---|
| Claude Haiku 4.5 | `claude-haiku-4-5` | GA | All (Free 1x; paid 0.33x) | 0.33x / 0.33x | GA Oct 2025 (Anthropic) |
| Claude Sonnet 4.5 | `claude-sonnet-4-5` | GA | Pro, Pro+, Business, Enterprise | 1x / 6x | Carried forward from 2025 |
| Claude Sonnet 4.6 | `claude-sonnet-4-6` | GA | Pro, Pro+, Business, Enterprise | 1x / 9x | GA Feb 17, 2026 |
| Claude Opus 4.5 | `claude-opus-4-5` | GA | Business, Enterprise (removed from Pro+ Apr 20, 2026) | 3x / 15x | Removed from Pro Apr 20 |
| Claude Opus 4.6 | `claude-opus-4-6` | GA | Business, Enterprise (removed from Pro+ Apr 20, 2026) | 3x / 27x | GA Feb 5, 2026 |
| Claude Opus 4.6 (fast mode) | `claude-opus-4-6-fast` | Public preview | Enterprise only `[UNVERIFIED]` | not listed | preview only |
| **Claude Opus 4.7** | `claude-opus-4-7` | GA | **Pro+, Business, Enterprise** | **15x** / 27x (was 7.5x promo until Apr 30) | **GA Apr 16, 2026** |

Deprecated April-May 2026: Claude Sonnet 4 (May 7, 2026); Claude Opus 4.1 still listed as Azure-API-only `[UNVERIFIED]`.

### OpenAI GPT

| Model | Exact ID in picker | Status | Plans | Premium multiplier (current / Jun 1) | Added / changed |
|---|---|---|---|---|---|
| GPT-4.1 | `gpt-4.1` | GA (deprecation announced May 7, 2026) | All paid (Free 1x) | 0x / 1x | Deprecating |
| GPT-5 mini | `gpt-5-mini` | GA | All (Free 1x) | 0x / 0.33x | Auto-eligible |
| GPT-5.2 | `gpt-5-2` | GA → deprecating Jun 1, 2026 → replaced by GPT-5.5 | Pro, Pro+, Business, Enterprise | 1x / 3x | Deprecating |
| GPT-5.2-Codex | `gpt-5-2-codex` | GA → deprecating Jun 1, 2026 (stays in Code Review) → replaced by GPT-5.3-Codex | Pro+, Business, Enterprise | 1x / 3x | Deprecating |
| GPT-5.3-Codex | `gpt-5-3-codex` | GA | Pro+, Business, Enterprise | 1x / 3x | GA Feb 9, 2026 |
| **GPT-5.4** | `gpt-5-4` | **GA** | **Pro, Pro+, Business, Enterprise** | **1x** / 6x | **GA Mar 5, 2026** |
| GPT-5.4 mini | `gpt-5-4-mini` | GA | Pro, Pro+, Business, Enterprise | 0.33x / 0.33x | GA Mar 17, 2026 |
| GPT-5.4 nano | `gpt-5-4-nano` | GA (Agent mode only) | Pro+, Business, Enterprise | 0.25x / not listed | Agent-only |
| **GPT-5.5** | `gpt-5-5` | **GA** | **Pro+, Business, Enterprise** | **7.5x** (promo) / TBD | **GA Apr 24, 2026** |

No model named "GPT-5 Pro" exists in Copilot. The closest are GPT-5.5 (frontier reasoning) and GPT-5.3-Codex (agentic coding). `[UNVERIFIED]` whether OpenAI o-series is shipped in Copilot at all in 2026 — docs do not list it.

### Google Gemini

| Model | Exact ID | Status | Plans | Premium multiplier (current / Jun 1) | Added / changed |
|---|---|---|---|---|---|
| Gemini 2.5 Pro | `gemini-2-5-pro` | GA | Student, Pro, Pro+, Business, Enterprise | 1x / 1x | GA mid-2025 |
| Gemini 3 Flash | `gemini-3-flash` | Public preview | Pro, Pro+, Business, Enterprise | 0.33x / 0.33x | Preview Dec 17, 2025; GA in VS/JetBrains/Xcode/Eclipse Jan 6, 2026 |
| Gemini 3 Pro | `gemini-3-pro` | **DEPRECATED Mar 26, 2026** | — | — | Removed |
| **Gemini 3.1 Pro** | `gemini-3-1-pro` | **Public preview** | **Pro, Pro+, Business, Enterprise** | **1x** / 6x | **Preview Feb 19, 2026** |

### Other vendors

| Model | Exact ID | Status | Plans | Multiplier | Notes |
|---|---|---|---|---|---|
| Grok Code Fast 1 (xAI) | `grok-code-fast-1` | GA → deprecating May 8, 2026 `[UNVERIFIED]` | Free 1x; paid 0.25x | 0.25x | Free-tier promo |
| Raptor mini | `raptor-mini` | Public preview (fine-tuned GPT-5 mini) | TBD | TBD | GitHub-tuned |
| Goldeneye | `goldeneye` | Public preview (fine-tuned GPT-5.1-Codex) | TBD | TBD | GitHub-tuned |

Not in Copilot as of May 2026 (per docs): xAI Grok 4, DeepSeek V3/R1, Mistral Codestral, Meta Llama 4. These are accessible **only via BYOK** through OpenRouter or direct keys.

### Sanity-check disagreements found

- The supported-models doc and the multiplier doc disagree on **Opus 4.7 multiplier**: supported-models says it has stayed at 15x since the Apr 30 promo expiration, while the multiplier-for-annual-plans page projects 27x effective Jun 1, 2026. Treat: **15x today, 27x soon**.
- Multiple community threads ([#194470](https://github.com/orgs/community/discussions/194470), [#192814](https://github.com/orgs/community/discussions/192814)) report users saw Opus 4.7 as 7.5x for the first two weeks of GA and 15x after — confirming the promo arc.
- The "Opus 4.6 fast mode" preview is not consistently documented; treat as Enterprise-only experimental `[UNVERIFIED]`.

---

## 2. How users switch models mid-conversation

### In VS Code chat (the panel)

1. Open Copilot Chat (Ctrl+Alt+I or chat icon).
2. At the bottom of the chat input, click the **CURRENT-MODEL** dropdown.
3. Pick the model. Selection **persists** across subsequent messages until manually changed.
4. To regenerate a specific past response with a **different** model: click the retry/sync icon under that response — picks up the currently-selected model and **maintains full conversation context**. Per [GitHub Docs change-the-chat-model](https://docs.github.com/en/copilot/how-tos/use-ai-models/change-the-chat-model): "the new response will use your selected model and maintain the full context of the conversation."

There is **no per-message override syntax** like `@opus do X` baked into the picker. The pattern is: switch picker → send message → switch picker again for next message. Conversation history is preserved across model switches.

### Auto mode

Picking **Auto** in the dropdown delegates routing to GitHub. Auto currently routes between Sonnet 4, GPT-5, GPT-5 mini, Sonnet 4.5, Haiku 4.5, GPT-5.1-Codex-Max, GPT-4.1 — varies by plan and policies. GA in VS Code [as of Dec 10, 2025](https://github.blog/changelog/2025-12-10-auto-model-selection-is-generally-available-in-github-copilot-in-visual-studio-code/). Switching from Auto to a manual model **requires starting a new chat session** (per [docs](https://docs.github.com/en/copilot/how-tos/use-ai-models/change-the-chat-model)).

### In Copilot CLI

```bash
# At launch
copilot --model claude-opus-4-7

# Mid-session
/model              # opens picker
```

Per [Copilot CLI v1.0.14 changelog](https://github.com/github/copilot-cli/blob/main/changelog.md): "Model picker selection correctly overrides the `--model` flag for current sessions." Per v1.0.44 (May 8, 2026): "Effort level applies correctly when switching models via the /model picker."

---

## 3. Programmatic model selection from an extension / chat participant

Source of truth: [code.visualstudio.com/api/extension-guides/ai/language-model](https://code.visualstudio.com/api/extension-guides/ai/language-model). Note: the docs are slow to update — examples still cite `gpt-4o`, `claude-3.5-sonnet`. The API surface accepts arbitrary `family` strings, so newer model families work, but you must **discover** them at runtime via `selectChatModels({vendor: 'copilot'})` and inspect what comes back.

### Core API

```typescript
vscode.lm.selectChatModels(criteria: {
  vendor?: string;   // e.g. 'copilot'
  id?: string;       // exact model ID
  family?: string;   // e.g. 'claude-opus-4-7', 'gpt-5-4', 'gemini-3-1-pro'
  version?: string;
}): Promise<LanguageModelChat[]>
```

**Critical constraint** (still enforced in 2026): `selectChatModels` must be called from a user-initiated handler (a command, a chat request handler) — calling at activation time or in a background poll throws.

### Sample: route by task to three different models

```typescript
import * as vscode from 'vscode';

async function routeByTask(taskKind: 'design' | 'review' | 'analyze',
                           prompt: string,
                           token: vscode.CancellationToken) {
  // Map task → preferred family with fallback chain
  const familyChains: Record<string, string[]> = {
    design:  ['claude-opus-4-7', 'claude-opus-4-6', 'gpt-5-5'],
    review:  ['gpt-5-4', 'gpt-5-3-codex', 'claude-sonnet-4-6'],
    analyze: ['gemini-3-1-pro', 'gemini-2-5-pro', 'claude-opus-4-7'],
  };

  let model: vscode.LanguageModelChat | undefined;
  for (const family of familyChains[taskKind]) {
    const [m] = await vscode.lm.selectChatModels({ vendor: 'copilot', family });
    if (m) { model = m; break; }
  }
  if (!model) throw new Error('No suitable model available');

  const messages = [vscode.LanguageModelChatMessage.User(prompt)];
  const response = await model.sendRequest(messages, {}, token);

  let out = '';
  for await (const fragment of response.text) out += fragment;
  return { model: model.family, text: out };
}
```

### Sample: chat participant that respects user choice but escalates for one sub-step

```typescript
const handler: vscode.ChatRequestHandler = async (
  request, context, stream, token
) => {
  // 1. Default: use whatever user picked in the dropdown
  let primary = request.model;

  // 2. For the "design critique" sub-step, prefer Opus 4.7 if user chose anything else
  if (request.command === 'critique' && primary.family !== 'claude-opus-4-7') {
    const [opus] = await vscode.lm.selectChatModels({
      vendor: 'copilot', family: 'claude-opus-4-7'
    });
    if (opus) primary = opus;
  }

  const reply = await primary.sendRequest(
    [vscode.LanguageModelChatMessage.User(request.prompt)],
    {}, token
  );
  for await (const t of reply.text) stream.markdown(t);
};
```

### Sample: implement your OWN provider (e.g. surface a local model in the picker)

VS Code 1.117 finalized the **LanguageModelChatProvider** API. Extensions can register a provider that advertises N models and handles requests:

```jsonc
// package.json
"contributes": {
  "languageModelChatProviders": [{
    "vendor": "my-local",
    "displayName": "My Local Models",
    "managementCommand": "my-local.manage"
  }]
}
```

```typescript
// extension.ts
vscode.lm.registerLanguageModelChatProvider('my-local', {
  async provideLanguageModelChatInformation(opts, token) {
    return [
      { id: 'llama-4-maverick', name: 'Llama 4 Maverick', family: 'llama-4',
        version: '1.0.0', maxInputTokens: 1_000_000, maxOutputTokens: 8192,
        capabilities: { imageInput: true, toolCalling: true } }
    ];
  },
  async provideLanguageModelChatResponse(model, messages, opts, progress, token) {
    // call your endpoint, stream results into progress
    progress.report(new vscode.LanguageModelTextPart('hello from llama'));
  },
  async provideTokenCount(model, text, token) {
    return Math.ceil(text.toString().length / 4);
  }
});
```

This is the same plumbing BYOK uses internally. Extensions you publish via this API show up in the user's **Manage Models** picker.

---

## 4. Cross-model orchestration patterns (achievable today vs hypothetical)

### A) "Auto-pilot the best model per task" — ACHIEVABLE

Use a **custom agent** with a model fallback chain. From [code.visualstudio.com/docs/copilot/customization/custom-agents](https://code.visualstudio.com/docs/copilot/customization/custom-agents):

```yaml
---
name: Design Reviewer
description: Critique architecture decisions
tools: ['search/codebase', 'web/fetch', 'search/usages']
model: ['Claude Opus 4.7', 'GPT-5.5', 'Claude Opus 4.6']
handoffs:
  - label: Implement the changes
    agent: implementer
    prompt: "Address the design issues identified above"
    send: false
---
# Design Review Guidelines
...
```

VS Code tries each model in order. Per [Copilot CLI v1.0.24 changelog](https://github.com/github/copilot-cli/blob/main/changelog.md): "Custom agent model field now accepts display names and vendor suffixes from VS Code (e.g., 'Claude Sonnet 4.5', 'GPT-5.4')." So the YAML model name string is a stable cross-tool identifier.

Files live in `.github/agents/` (workspace) or `~/.copilot/agents/` (user) — same lookup used by Copilot CLI, so a single agent definition works in both VS Code and headless. `[UNVERIFIED]` claim that `.claude/agents/` is also auto-discovered comes from one secondary source ([Visual Studio Magazine, May 4, 2026](https://visualstudiomagazine.com/articles/2026/05/04/special-embrace-vs-code-adapts-to-claude-codes-ecosystem.aspx)) — useful but treat as preview.

### B) "Coordinator + specialized worker subagents" — ACHIEVABLE

VS Code shipped subagents in early 2026. From [code.visualstudio.com/docs/copilot/agents/subagents](https://code.visualstudio.com/docs/copilot/agents/subagents):

- Main agent uses the `runSubagent` tool to delegate.
- Subagent runs in **isolated context** — only the final result returns to parent. Sub-task tokens don't pollute the main thread.
- Model resolution order: (1) explicit param to `runSubagent`, (2) the subagent's own `model:` frontmatter, (3) inherits parent.
- **Hard constraint**: "The requested model cannot exceed the cost tier of the main model." So Opus-as-main can spawn GPT-5.4-as-sub; the reverse is rejected.
- Default = sequential. Set `chat.subagents.allowInvocationsFromSubagents = true` to nest (max depth 5).

Equivalent to your local `forge → bob → alf` pattern where bob spawns specialist agents for sub-questions.

Sample directly mirroring your "Claude design + GPT-5 challenger + Gemini analyst" pattern:

```yaml
# .github/agents/triple-design.agent.md
---
name: Triple-Model Design
description: Design + GPT challenger + Gemini analyst
tools: ['agent', 'search/codebase']
model: ['Claude Opus 4.7']
agents: ['gpt-challenger', 'gemini-analyst']
---
# Workflow
1. Produce a design proposal.
2. Invoke `gpt-challenger` subagent to attack it (Codex-style devil's advocate).
3. Invoke `gemini-analyst` subagent to map the design onto the codebase.
4. Synthesize and present the final design to the user.
```

```yaml
# .github/agents/gpt-challenger.agent.md
---
name: gpt-challenger
description: Adversarial review of design proposals
user-invocable: false
model: ['GPT-5.5', 'GPT-5.4']
tools: ['search/codebase']
---
# Role
You are a hostile reviewer. Find every flaw. No agreement.
```

```yaml
# .github/agents/gemini-analyst.agent.md
---
name: gemini-analyst
description: Whole-codebase impact analysis
user-invocable: false
model: ['Gemini 3.1 Pro', 'Gemini 2.5 Pro']
tools: ['search/codebase', 'search/usages']
---
# Role
Trace where the proposed change touches existing code. 1M context window — read everything.
```

This **is** the Claude+Codex+Gemini triple, expressed in the Copilot ecosystem.

### C) "All three in parallel from one prompt" — ACHIEVABLE in CLI, PARTIAL in VS Code

Copilot CLI has `/fleet` (per [github.blog post](https://github.blog/ai-and-ml/github-copilot/run-multiple-agents-at-once-with-fleet-in-copilot-cli/)):

```bash
copilot -p "/fleet design a new auth system with three independent reviews" --no-ask-user
```

Orchestrator decomposes, dispatches independent items as background sub-agents, polls, synthesizes. **Each fleet member can use a different model** — `model:` per agent definition.

Critical limitation from the same source: "Sub-agents share a filesystem with no file locking. If two agents write to the same file, the last one to finish wins — silently." Same gotcha as your local `bob` parallel team-spawning.

In VS Code chat, parallel subagent execution exists ([Visual Studio Magazine, Feb 9 2026](https://visualstudiomagazine.com/articles/2026/02/09/hands-on-with-new-multi-agent-orchestration-in-vs-code.aspx)) but is opt-in via prompt phrasing rather than a slash command. `[UNVERIFIED]` whether the same `/fleet` command exists in VS Code chat — docs do not show it.

### D) "Tiebreak voting across three models for a single decision" — HYPOTHETICAL

No native API for "send same prompt to N models, return all answers, vote." You'd build it from `selectChatModels` + `Promise.all` inside an extension or chat participant — code is straightforward (see Section 3) but no reference implementation ships from Microsoft/GitHub.

### E) "Same conversation, different model per turn, with side-loaded BYOK" — ACHIEVABLE (Business/Enterprise)

VS Code 1.117 BYOK lets you add Anthropic, Google, OpenAI, OpenRouter, Azure, Ollama, Foundry Local keys via **Manage Models**. Once added, the model appears in the picker alongside GitHub-hosted ones. Switching to a BYOK model:
- Bypasses GitHub Copilot premium request quota.
- Billed directly by the provider you keyed in.
- Limitation: BYOK applies only to chat (not inline code completions).
- Admin gate: org policy "Bring Your Own Language Model Key in VS Code" (default: enabled).

This **is** the cleanest path to your local CLI stack: same Anthropic/OpenAI/Gemini keys you already pay for, surfaced in one VS Code chat thread.

---

## 5. Copilot CLI for headless multi-model use (May 2026 latest)

- Latest stable: **v1.0.44** (May 8, 2026). Pre-release: v1.0.44-3 (May 8). Source: [github.com/github/copilot-cli/releases](https://github.com/github/copilot-cli/releases).
- Package: `@github/copilot` on npm. Install: `npm install -g @github/copilot`.
- Default model in CLI: **Claude Sonnet 4.5** (1x multiplier). GitHub reserves the right to change this.

### Flags / commands

| Capability | Command |
|---|---|
| Specify model at launch | `copilot --model claude-opus-4-7` |
| Switch mid-session | `/model` (interactive picker) |
| Auto routing | `--model auto` or `/model` → select Auto. GA in CLI Apr 17, 2026 |
| Run parallel agents | `/fleet "<objective>"` |
| Headless one-shot | `copilot -p "<prompt>" --no-ask-user` |
| BYOK | Set provider env vars (e.g. `ANTHROPIC_API_KEY`) before launch; `copilot help providers` for setup |

### BYOK in CLI (April 7, 2026 release)

Supported providers: Azure OpenAI, Anthropic, OpenAI, any OpenAI-compatible endpoint.
Local: Ollama, vLLM, Foundry Local.
Requirements: model must support tool calling, streaming, and ≥128k context window.
Auth: GitHub login optional when using BYOK; signing in unlocks `/delegate`, GitHub Code Search, GitHub MCP server.
Air-gapped: `COPILOT_OFFLINE=true`.

### Headless triple-model recipe

```bash
# Design pass — Opus 4.7
copilot -p "Design auth system spec" --model claude-opus-4-7 --no-ask-user > design.md

# Adversarial review — GPT-5.5
copilot -p "Critique this design as a hostile reviewer: $(cat design.md)" \
  --model gpt-5-5 --no-ask-user > critique.md

# Codebase impact — Gemini 3.1 Pro (1M context)
copilot -p "Map the design onto the existing codebase: $(cat design.md)" \
  --model gemini-3-1-pro --no-ask-user > impact.md
```

This is the headless equivalent of your local `forge → codex → gemini` pattern, all under one CLI. Important nuance: CLI version 1.0.40 fixed a bug where subagents inherited parent reasoning-effort settings — make sure you're on ≥1.0.40 for clean multi-model subagent runs.

---

## 6. Quotas / pricing per model in 2026

### Plan tiers (May 2026)

| Plan | Cost | Premium request quota | Cross-model story |
|---|---|---|---|
| Free | $0 | 50/month | Haiku 4.5, GPT-4.1, GPT-5 mini, Grok Code Fast 1, Gemini 2.5 Pro. No Opus. No BYOK. |
| Pro | $10/mo | 300/month | + Sonnet 4.5/4.6, GPT-5.4, Gemini 3 Flash. **No Opus** (removed Apr 20, 2026). No GPT-5.5. No BYOK. |
| Pro+ | $39/mo | 1,500/month | + Opus 4.7, GPT-5.5, Gemini 3.1 Pro. New signups paused per Apr 20 announcement. **>5x the Pro limit.** No BYOK. |
| Business | $19/user/mo | 300/user/month | All Opus, all GPT, all Gemini. **BYOK enabled** (admin policy). Required for cross-org governance. |
| Enterprise | $39/user/mo | 1,000/user/month | Everything. BYOK + custom models. SAML, audit, OpenTelemetry traces (1.118). |

Additional premium requests: $0.04/request on all paid tiers.

### Premium request multiplier table — current (May 2026) → June 1, 2026

| Model | Now | Jun 1 |
|---|---|---|
| Haiku 4.5 | 0.33x | 0.33x |
| Sonnet 4.5 | 1x | **6x** |
| Sonnet 4.6 | 1x | **9x** |
| Opus 4.5 | 3x | **15x** |
| Opus 4.6 | 3x | **27x** |
| Opus 4.7 | 15x | **27x** |
| GPT-4.1 | 0x | **1x** (newly priced) |
| GPT-5 mini | 0x | **0.33x** (newly priced) |
| GPT-5.2 | 1x | (deprecated) |
| GPT-5.3-Codex | 1x | 3x |
| GPT-5.4 | 1x | **6x** |
| GPT-5.4 mini | 0.33x | 0.33x |
| GPT-5.5 | 7.5x | TBD |
| Gemini 2.5 Pro | 1x | 1x |
| Gemini 3 Flash | 0.33x | 0.33x |
| Gemini 3.1 Pro | 1x | **6x** |
| Grok Code Fast 1 | 0.25x (paid); 1x (Free) | TBD |

**Big change:** June 1, 2026, GitHub moves from request-based to **usage-based billing** for new subscribers. PRUs become **GitHub AI Credits** (1 credit = $0.01 USD). Tokens priced per published API rates per model. Annual subscribers staying on request-based see the multiplier hikes above.

For a Pro+ user wanting your three-model loop (Opus 4.7 design → GPT-5.4 review → Gemini 3.1 Pro analysis): one round = 15 + 1 + 1 = **17 premium requests**. With 1,500/month quota that's ~88 design cycles before paying overage. Post-Jun 1: 27 + 6 + 6 = 39 PR per cycle → ~38 cycles. Equivalent local CLI cost using your own keys via BYOK: same Anthropic + OpenAI + Google API costs you'd already pay outside Copilot.

---

## 7. 2026 model-availability changes (chronological)

| Date | Event | Source |
|---|---|---|
| Feb 5, 2026 | Claude Opus 4.6 GA | [github.blog](https://github.blog/changelog/2026-02-05-claude-opus-4-6-is-now-generally-available-for-github-copilot/) |
| Feb 9, 2026 | GPT-5.3-Codex GA | [github.blog](https://github.blog/changelog/2026-02-09-gpt-5-3-codex-is-now-generally-available-for-github-copilot/) |
| Feb 17, 2026 | Claude Sonnet 4.6 GA | docs/community |
| Feb 19, 2026 | Gemini 3.1 Pro public preview | [github.blog](https://github.blog/changelog/2026-02-19-gemini-3-1-pro-is-now-in-public-preview-in-github-copilot/) |
| Mar 5, 2026 | GPT-5.4 GA | [github.blog](https://github.blog/changelog/2026-03-05-gpt-5-4-is-generally-available-in-github-copilot/) |
| Mar 12, 2026 | Student plan: Opus/Sonnet no longer self-selectable | [discussion #189268](https://github.com/orgs/community/discussions/189268) |
| Mar 17, 2026 | GPT-5.4 mini GA | [github.blog](https://github.blog/changelog/2026-03-17-gpt-5-4-mini-is-now-generally-available-for-github-copilot/) |
| Mar 26, 2026 | Gemini 3 Pro **deprecated** | [github.blog](https://github.blog/changelog/2026-03-26-gemini-3-pro-deprecated/) |
| Apr 7, 2026 | Copilot CLI: BYOK + local models | [github.blog](https://github.blog/changelog/2026-04-07-copilot-cli-now-supports-byok-and-local-models/) |
| Apr 16, 2026 | **Claude Opus 4.7 GA** (7.5x promo until Apr 30) | [github.blog](https://github.blog/changelog/2026-04-16-claude-opus-4-7-is-generally-available/) |
| Apr 17, 2026 | Copilot CLI auto model selection | [github.blog](https://github.blog/changelog/2026-04-17-github-copilot-cli-now-supports-copilot-auto-model-selection/) |
| Apr 20, 2026 | Pro tier: Opus models removed; Pro+ keeps Opus 4.7 only; Pro/Pro+ signups paused | [github.blog](https://github.blog/changelog/2026-04-20-changes-to-github-copilot-plans-for-individuals/) |
| Apr 22, 2026 | **VS Code 1.117 BYOK GA** (Business + Enterprise) | [github.blog](https://github.blog/changelog/2026-04-22-bring-your-own-language-model-key-in-vs-code-now-available/) |
| Apr 24, 2026 | **GPT-5.5 GA** (7.5x promo) | [github.blog](https://github.blog/changelog/2026-04-24-gpt-5-5-is-generally-available-for-github-copilot/) |
| Apr 30, 2026 | Opus 4.7 promo ended → 15x | [community thread](https://github.com/orgs/community/discussions/194470) |
| May 1, 2026 | GPT-5.2 / GPT-5.2-Codex deprecation announced (eff. Jun 1) | [github.blog](https://github.blog/changelog/2026-05-01-upcoming-deprecation-of-gpt-5-2-and-gpt-5-2-codex/) |
| May 6, 2026 | VS Code 1.118: remote control of CLI sessions, OpenTelemetry traces for chat agents | [github.blog](https://github.blog/changelog/2026-05-06-github-copilot-in-visual-studio-code-april-releases/) |
| May 7, 2026 | GPT-4.1 + Claude Sonnet 4 deprecation | [Copilot CLI v1.0.41 changelog](https://github.com/github/copilot-cli/blob/main/changelog.md) `[UNVERIFIED]` |
| May 8, 2026 | Grok Code Fast 1 deprecation `[UNVERIFIED]`; Copilot CLI v1.0.44 | github.blog / GitHub Releases |
| **Jun 1, 2026** (upcoming) | **Usage-based billing replaces PRU** for new subs; multiplier hikes for annual subs; GPT-5.2 family removed | [The GitHub Blog](https://github.blog/news-insights/company-news/github-copilot-is-moving-to-usage-based-billing/) |

### Regional restrictions

`[UNVERIFIED]` — no comprehensive doc found on regional model restrictions in 2026. Docs reference "Hosting of models for GitHub Copilot" but specifics not enumerated. Check the [hosting page](https://docs.github.com/en/copilot/reference/ai-models/model-hosting) at consumption time.

---

## 8. Recommendation: how to get the local-CLI triple-model loop inside VS Code

Three viable architectures, in order of fidelity to your existing pattern:

### Path 1 — BYOK (highest fidelity; Business/Enterprise)
Plug your existing Anthropic + OpenAI + Google API keys into VS Code 1.117+ via **Manage Models**. They appear in the picker alongside GitHub-hosted models, billed by the provider, no Copilot quota consumed. Equivalent to your local CLI stack — same models, same keys, same billing — just inside one VS Code chat thread.

### Path 2 — Pro+ + Custom Agents (no BYOK; $39/mo)
Build a `triple-design` custom agent (Section 4B example) that orchestrates Opus 4.7 main + GPT-5.5 challenger subagent + Gemini 3.1 Pro analyst subagent. ~17 PR per cycle now, ~39 PR after Jun 1. Pro+ includes 1,500 PR/month → ~38 cycles/month minimum.

### Path 3 — Copilot CLI headless (any plan with Opus access)
Three sequential `copilot -p` calls with `--model` switching (Section 5 recipe). Equivalent to scripting the local triple. Works in CI, scripts, or shell aliases. Bonus: `/fleet` for true parallel orchestration.

For your specific `forge → codex challenger → gemini analyst` pattern, Path 2 (custom agents with explicit model routing) maps most directly: agent files become a portable, version-controlled artifact that both VS Code and Copilot CLI honor.

---

## Sources

- [Supported AI models in GitHub Copilot — GitHub Docs](https://docs.github.com/en/copilot/reference/ai-models/supported-models)
- [Plans for GitHub Copilot](https://docs.github.com/en/copilot/get-started/plans)
- [Hosting of models for GitHub Copilot](https://docs.github.com/en/copilot/reference/ai-models/model-hosting)
- [Changing the AI model for GitHub Copilot Chat](https://docs.github.com/en/copilot/how-tos/use-ai-models/change-the-chat-model)
- [Changing the AI model for inline suggestions](https://docs.github.com/en/copilot/how-tos/use-ai-models/change-the-completion-model)
- [Models and pricing for GitHub Copilot](https://docs.github.com/en/copilot/reference/copilot-billing/models-and-pricing)
- [Model multipliers for annual plans](https://docs.github.com/en/copilot/reference/copilot-billing/model-multipliers-for-annual-plans)
- [Premium requests concept](https://docs.github.com/en/copilot/concepts/billing/copilot-requests)
- [About Copilot CLI](https://docs.github.com/en/copilot/concepts/agents/about-copilot-cli)
- [AI language models in VS Code](https://code.visualstudio.com/docs/copilot/customization/language-models)
- [Language Model API guide](https://code.visualstudio.com/api/extension-guides/ai/language-model)
- [Language Model API tutorial](https://code.visualstudio.com/api/extension-guides/ai/language-model-tutorial)
- [Language Model Chat Provider API](https://code.visualstudio.com/api/extension-guides/ai/language-model-chat-provider)
- [Chat Participant API](https://code.visualstudio.com/api/extension-guides/ai/chat)
- [Custom agents in VS Code](https://code.visualstudio.com/docs/copilot/customization/custom-agents)
- [Subagents in VS Code](https://code.visualstudio.com/docs/copilot/agents/subagents)
- [Bring Your Own Key blog (Oct 22, 2025)](https://code.visualstudio.com/blogs/2025/10/22/bring-your-own-key)
- [Multi-Agent Development blog (Feb 5, 2026)](https://code.visualstudio.com/blogs/2026/02/05/multi-agent-development)
- [Claude Opus 4.7 GA — Apr 16, 2026](https://github.blog/changelog/2026-04-16-claude-opus-4-7-is-generally-available/)
- [GPT-5.5 GA — Apr 24, 2026](https://github.blog/changelog/2026-04-24-gpt-5-5-is-generally-available-for-github-copilot/)
- [GPT-5.4 GA — Mar 5, 2026](https://github.blog/changelog/2026-03-05-gpt-5-4-is-generally-available-in-github-copilot/)
- [GPT-5.4 mini GA — Mar 17, 2026](https://github.blog/changelog/2026-03-17-gpt-5-4-mini-is-now-generally-available-for-github-copilot/)
- [GPT-5.3-Codex GA — Feb 9, 2026](https://github.blog/changelog/2026-02-09-gpt-5-3-codex-is-now-generally-available-for-github-copilot/)
- [GPT-5.2/Codex deprecation — May 1, 2026](https://github.blog/changelog/2026-05-01-upcoming-deprecation-of-gpt-5-2-and-gpt-5-2-codex/)
- [Claude Opus 4.6 GA — Feb 5, 2026](https://github.blog/changelog/2026-02-05-claude-opus-4-6-is-now-generally-available-for-github-copilot/)
- [Gemini 3 Flash preview — Dec 17, 2025](https://github.blog/changelog/2025-12-17-gemini-3-flash-is-now-in-public-preview-for-github-copilot/)
- [Gemini 3 Flash JetBrains/Xcode/Eclipse — Jan 6, 2026](https://github.blog/changelog/2026-01-06-gemini-3-flash-is-now-available-in-visual-studio-jetbrains-ides-xcode-and-eclipse/)
- [Gemini 3.1 Pro preview — Feb 19, 2026](https://github.blog/changelog/2026-02-19-gemini-3-1-pro-is-now-in-public-preview-in-github-copilot/)
- [Gemini 3 Pro deprecated — Mar 26, 2026](https://github.blog/changelog/2026-03-26-gemini-3-pro-deprecated/)
- [BYOK in VS Code GA — Apr 22, 2026](https://github.blog/changelog/2026-04-22-bring-your-own-language-model-key-in-vs-code-now-available/)
- [Copilot CLI BYOK — Apr 7, 2026](https://github.blog/changelog/2026-04-07-copilot-cli-now-supports-byok-and-local-models/)
- [Copilot CLI auto model selection — Apr 17, 2026](https://github.blog/changelog/2026-04-17-github-copilot-cli-now-supports-copilot-auto-model-selection/)
- [Copilot CLI enhanced agents — Jan 14, 2026](https://github.blog/changelog/2026-01-14-github-copilot-cli-enhanced-agents-context-management-and-new-ways-to-install/)
- [Auto model selection GA in VS Code — Dec 10, 2025](https://github.blog/changelog/2025-12-10-auto-model-selection-is-generally-available-in-github-copilot-in-visual-studio-code/)
- [Changes to GitHub Copilot Individual Plans — Apr 20, 2026](https://github.blog/changelog/2026-04-20-changes-to-github-copilot-plans-for-individuals/)
- [Run multiple agents with /fleet in Copilot CLI](https://github.blog/ai-and-ml/github-copilot/run-multiple-agents-at-once-with-fleet-in-copilot-cli/)
- [VS Code Copilot April releases summary — May 6, 2026](https://github.blog/changelog/2026-05-06-github-copilot-in-visual-studio-code-april-releases/)
- [GitHub Copilot moving to usage-based billing](https://github.blog/news-insights/company-news/github-copilot-is-moving-to-usage-based-billing/)
- [Copilot CLI repo](https://github.com/github/copilot-cli)
- [Copilot CLI changelog.md](https://github.com/github/copilot-cli/blob/main/changelog.md)
- [Copilot CLI releases](https://github.com/github/copilot-cli/releases)
- [VS Code 1.117 release notes coverage (Visual Studio Magazine, Apr 23, 2026)](https://visualstudiomagazine.com/articles/2026/04/23/visual-studio-code-1-117-expands-copilot-controls-for-business-and-enterprise-user.aspx)
- [VS Code 1.118 release coverage (Neowin)](https://www.neowin.net/news/microsoft-updates-vs-code-to-1118-and-adds-remote-control-for-copilot-cli/)
- [Multi-agent orchestration hands-on (Visual Studio Magazine, Feb 9, 2026)](https://visualstudiomagazine.com/articles/2026/02/09/hands-on-with-new-multi-agent-orchestration-in-vs-code.aspx)
- [Special embrace: VS Code adapts to Claude Code's ecosystem (May 4, 2026)](https://visualstudiomagazine.com/articles/2026/05/04/special-embrace-vs-code-adapts-to-claude-codes-ecosystem.aspx)
- [VS Code Multi-Agent Guide: Claude + Codex + Copilot (morphllm)](https://www.morphllm.com/vscode-multi-agent)
- [Opus 4.7 multiplier discussion #194470](https://github.com/orgs/community/discussions/194470)
- [Opus 4.7 pricing thread #192814](https://github.com/orgs/community/discussions/192814)
- [Auto model selection discussion #173188](https://github.com/orgs/community/discussions/173188)
- [Best practices for orchestrating multiple agents/skills #192232](https://github.com/orgs/community/discussions/192232)
