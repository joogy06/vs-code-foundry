# Multi-model orchestration

How to leverage Claude Opus 4.7, OpenAI GPT-5.4/5.5, and Google Gemini 3.1 Pro in **one** Copilot Chat session via VS Code Foundry.

> **Bottom line:** the Copilot model picker gives you the narrator. Foundry's persona `model:` chains give you fallback. `runSubagent` and the `foundry_codex` / `foundry_gemini` MCP tools give you cross-model sub-tasks. BYOK (on Business/Enterprise) gives you the highest fidelity — plug your own provider keys into Copilot directly.

## Tier 1 — the narrator (one model per chat turn)

Open Copilot Chat (Ctrl+Alt+I / ⌃⌘I). Bottom of the input has the model dropdown. Pick one:

- **Claude Opus 4.7** (Anthropic) — best for design + careful reasoning; 15× premium-request multiplier (was 7.5× promo until 2026-04-30). Requires Pro+, Business, or Enterprise.
- **GPT-5.5** (OpenAI) — frontier reasoning, GA 2026-04-24; 7.5× multiplier (promo). Pro+ / Business / Enterprise.
- **GPT-5.4** (OpenAI) — strong agentic coding, GA 2026-03-05; 1× multiplier today (6× starting 2026-06-01). All paid tiers.
- **GPT-5.3-Codex** — fine-tuned for code; current Codex-line successor as GPT-5.2-Codex deprecates 2026-06-01.
- **Gemini 3.1 Pro** (Google) — preview since 2026-02-19; 1M context. Pro / Pro+ / Business / Enterprise.
- **Claude Sonnet 4.6** — solid middle tier; 1×.
- **Claude Haiku 4.5** — cheap fast; 0.33×.

Switching models mid-conversation: pick a different model and send the next message. Conversation context is preserved. Regenerate a past response with the new model via the retry icon. There is **no** per-message `@opus do X` override syntax — switch the picker.

## Tier 2 — persona fallback chains

Each Foundry `*.agent.md` declares a `model:` array:

```yaml
---
name: foundry
model:
  - 'Claude Opus 4.7 (anthropic)'  # primary
  - 'GPT-5.5 (openai)'              # fallback
  - 'Claude Sonnet 4.6 (anthropic)' # last resort
---
```

When the user invokes `@foundry`, Copilot tries Opus 4.7 first. If unavailable (quota exceeded, regional restriction, plan tier), falls through. The user sees the actual model used in the message metadata.

**Format note**: Foundry uses display-name strings (`'Claude Opus 4.7 (anthropic)'`) rather than IDs (`'claude-opus-4-7'`) in persona frontmatter. Both forms work; display-names are more portable across Copilot platforms (VS Code, CLI, Visual Studio, JetBrains).

**Tier constraint on subagents**: A subagent's model cannot exceed the parent's cost tier. If `@foundry` runs on Opus 4.7 and calls `runSubagent('bob', model='Opus 4.7')`, that's fine. If `@foundry` is degraded to Sonnet 4.6 and tries to call bob on Opus 4.7, the call fails. Persona fallback chains help — the subagent declares its own chain and Copilot finds a compatible match.

**Max nesting depth**: 5. Foundry → forge → bob → alf → bob = depth 4, fine. Enable via `chat.subagents.allowInvocationsFromSubagents: true` (default `false` — without this, the second level errors).

## Tier 3 — `runSubagent` for per-task model

Within an agent body, you can spawn a subagent with a specific model:

```typescript
runSubagent('foundry-critic', {
  model: 'GPT-5.5 (openai)',
  prompt: 'Critique this design for security issues: <design body>',
})
```

The subagent inherits the **calling agent's tools** unless its own frontmatter restricts further. Returns text + structured result to the parent.

## Tier 4 — `foundry_codex` and `foundry_gemini` MCP tools

For deep cross-model work that needs a **full** external CLI session (web search, multi-step tool use, persistent context across an analysis):

```
@forge design a multi-region replication strategy

# forge body decides this is COMPLEX, calls these in parallel via MCP:
foundry_codex({
  prompt: 'Critique this design hypothesis for fault tolerance...',
  kind: 'adversarial-review',
})
foundry_gemini({
  prompt: 'Research real-world multi-region replication failures and their root causes',
  kind: 'research',
})
```

Both tools spawn the actual `codex` / `gemini` CLI as a subprocess. The subprocess has its own auth, tools, and reasoning. Foundry-server returns a Task handle; the calling agent polls `foundry_status(job_id)` for completion.

| Tool | What it spawns | Default model | Strengths |
|---|---|---|---|
| `foundry_codex` | `codex exec --ephemeral -s read-only` | GPT-5.4 (configured locally) | Adversarial review, multi-step research, web search via tool use |
| `foundry_gemini` | `gemini -m gemini-3.1-pro-preview -p` | Gemini 3.1 Pro | 1M context, Google Search grounding, multi-methodology brainstorming |

Both honor the canonical Gemini host directive (`GOOGLE_CLOUD_PROJECT=` `GEMINI_API_KEY=` for the subprocess env) — foundry-server sets this automatically.

## Tier 5 — `foundry_claude` (opt-in)

If you have Claude Code installed and want to delegate to specific Claude agents (e.g., the canonical `bob` for contract-driven gates):

```bash
# enable
echo '{"enable_claude_bridge": true}' > ~/.vs-code-foundry/config.json  # or merge with existing
```

Then `foundry_claude` appears in the tool list. Usage:

```
foundry_claude({
  prompt: 'Execute the design at docs/plans/x.md using the contract-driven pipeline',
  agent: 'bob',
})
```

Spawns `claude -p --output-format json --agent bob` as a subprocess. Long-running (default 3600s timeout — bob runs can be 30+ min). Returns a Task handle.

**The Claude bridge is the only mechanism that touches `~/.claude/`** — and even then only via the `claude` CLI subprocess (it reads its own config). Foundry-server itself never accesses `~/.claude/` directly.

## Tier 6 — BYOK (Business / Enterprise)

VS Code 1.117 (2026-04-22) shipped BYOK GA for Business / Enterprise. You add your own Anthropic / OpenAI / Google / OpenRouter / Azure key to Copilot's model picker. The added models appear alongside Copilot-hosted ones; quota and billing are direct with the provider, bypassing Copilot's premium-request multipliers.

This is the **highest-fidelity** multi-model path. With BYOK, `vscode.lm.selectChatModels({ vendor: 'anthropic', family: 'claude-opus-4-7' })` returns your direct Anthropic Claude (not Copilot-routed). Foundry's `foundry_codex` / `foundry_gemini` tools then become optional rather than necessary — but they're still useful for full agent loops.

See [`byok-setup.md`](byok-setup.md) for the actual configuration steps.

## Recommended setups by Copilot tier

| Tier | Setup |
|---|---|
| **Pro** ($10/mo) | Opus 4.7 not available. Use foundry with persona chain `[Sonnet 4.6, GPT-5.4, Gemini 3.1 Pro]`. Cross-model heavy lifting via `foundry_codex` / `foundry_gemini` subprocesses (full external CLI sessions). |
| **Pro+** ($39/mo) | Recommended for solo developers. Persona chain `[Opus 4.7, GPT-5.5, Sonnet 4.6]`. Foundry-server + Codex CLI + Gemini CLI cover the rest. |
| **Business** ($19/user) | Same as Pro+ plus BYOK. Plug your own keys for highest fidelity. |
| **Enterprise** ($39/user) | All Business features + org-level MCP allowlists + managed agents. |

## Practical: changing the picker mid-conversation

Real workflow example for a `@foundry build an OAuth flow` task:

1. **Start**: pick **Claude Opus 4.7** in the picker. Type `@foundry build OAuth login for the API`.
2. **Classification + delegation**: foundry routes to `@forge` (auto via runSubagent). Forge runs on Opus 4.7 too.
3. **Forge calls Codex + Gemini in parallel** via MCP — these use GPT-5.4 and Gemini 3.1 Pro respectively, completely independent of the picker.
4. **Synthesis**: forge synthesizes on Opus 4.7. Presents the design. Asks "approve?"
5. **You switch picker to GPT-5.5** for the review pass — change model in dropdown, type "review section 4 again, focus on token rotation."
6. **You switch back to Opus 4.7** for the bob handoff and execution.

The narrator switches; the sub-task delegations don't care.

## Anti-patterns

| Don't | Why |
|---|---|
| Try to use `@opus` mention syntax | Doesn't exist. Use the picker. |
| Pin persona `model:` to ID strings like `'claude-opus-4-7'` only | Less portable. Use display names. |
| Spawn subagents at higher tier than parent | Cost-tier ceiling rejects. |
| Use `gemini` headlessly without the host directive | Foundry's `foundry_gemini` tool does it for you. From scripts outside foundry, ALWAYS prefix `GOOGLE_CLOUD_PROJECT= GEMINI_API_KEY=`. |
| Enable Claude bridge without claude in PATH | foundry_claude returns an error. Verify `which claude` first. |
| Treat per-request billing as stable | Multipliers change quarterly. |

## See also

- [`setup-vscode-chat.md`](setup-vscode-chat.md) — getting Foundry into a workspace
- [`byok-setup.md`](byok-setup.md) — Business/Enterprise BYOK configuration
- [`mcp-tools-spec.md`](mcp-tools-spec.md) — exact `foundry_codex` / `foundry_gemini` schemas
- [`troubleshooting.md`](troubleshooting.md) — debugging model selection failures
