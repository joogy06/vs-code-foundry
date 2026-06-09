# Model Configuration & Switching

> **Superseded by the v0.5 roster (2026-06-08).** Model selection is no longer a
> manual multi-layer edit. It is **dispatch-time + roster-driven**: a coordinator
> self-classifies task complexity, reads `foundry_capabilities.perspective_policy`
> (the perspective plan), and dispatches each `(stance, model, angle)` tuple via
> `runSubagent` with an explicit `model=`. To change which models the cascade
> uses, edit ONE config block — `model_roster` in `~/.vs-code-foundry/config.json`
> — not five persona files or three hardcoded server lines. This document is now a
> thin pointer.

## Where model selection actually lives (v0.5)

| Concern | Source of truth |
|---|---|
| The lead/master model (cost-tier ceiling) | `model_roster.lead_default` in `config.json` — defaults to `Claude Opus 4.8 (anthropic)` |
| The cheaper-model palette by vendor | `model_roster.vendors.{anthropic,openai,google}` arrays |
| Which stances fan out at each complexity | `model_roster.fanout_policy.{trivial,simple,medium,complex}` |
| The fan-out caps | `model_roster.fanout_policy.<band>.max_parallel` + `model_roster.caps.max_rounds` |
| The baked default (server-unreachable floor) | the `## Perspective dispatch` section in each coordinator persona |
| The per-stance fallback chain (when no explicit model is supplied) | the `model:` array in each worker persona (`challenger`/`analyst`/`proposer`/`steelman`) — **cross-vendor**, ≥2 distinct vendor families |

The roster default lives in [`foundry-server/roster.py`](../foundry-server/roster.py)
(`DEFAULT_ROSTER`). `read_roster(home)` deep-merges your `config.json`
`model_roster` block over that default — a **partial** edit (e.g. just
`lead_default`, or just one vendor array) is preserved; corrupt/missing config
degrades to the baked default without raising. A reinstall **preserves** your
hand-edited `model_roster` (the installer deep-merges defaults under it).

## Switching models = one config edit

```jsonc
// ~/.vs-code-foundry/config.json
{
  "model_roster": {
    "schema_version": 1,
    "lead_default": "Claude Opus 4.8 (anthropic)",
    "vendors": {
      "anthropic": ["Claude Opus 4.8 (copilot)", "Claude Sonnet 4.6 (copilot)"],
      "openai":    ["GPT-5.5 (copilot)", "GPT-5 mini (copilot)"],
      "google":    ["Gemini 3.5 Flash (copilot)", "Gemini 3 Pro (copilot)"]
    }
  }
}
```

Model strings are **R9 display names** (`'Claude Opus 4.8 (copilot)'`), never IDs
(`claude-opus-4-8`). The `(copilot)` suffix is the in-session subagent catalog
form; the lead default carries the `(anthropic)` ceiling form. No code edit, no
test run — the next `foundry_capabilities` call projects the new plan.

## Diversity honesty — tier-qualified, never over-claimed

Diversity is **tier-specific**:

- **Tier 2** (an external AI CLI — codex/gemini/agy — is live): the server runs a
  CLI subprocess, so model identity is server-controlled → `resolved: "verified"`.
- **Tier 0** (in-session `runSubagent` only): the explicit-model param is a
  *request*, not a guarantee (a cost-tier ceiling may resolve it down the
  fallback chain) → `resolved: "unknown"`. The coordinator **caps confidence**
  and makes **no cross-model corroboration claim** on this rung.

### served_by reliability (retained note)

Workers append a `served_by=` self-report so the coordinator can record what it
believes answered. **Self-reported model identity is unreliable** (especially for
Gemini — see the `served_by` probing note in the global `CLAUDE.md`). The
coordinator treats `served_by=` as a *hint*, never as proof of cross-model
diversity. There is deliberately **no served_by collision-detection** (it would be
theater on a signal that is silent precisely where the fallback happens). If you
need ground truth on a CLI reviewer, check the CLI's `--version` / session info.

## See also

- [`docs/plans/2026-06-08-dynamic-perspective-dispatch-design.md`](plans/2026-06-08-dynamic-perspective-dispatch-design.md) — the v0.5 design (roster + sibling policy + honest synthesis)
- [`foundry-server/roster.py`](../foundry-server/roster.py) — `DEFAULT_ROSTER`, `read_roster`, `resolve_perspectives`
- [`skills/vs-code-copilot-foundry/references/capability-tiers.md`](../skills/vs-code-copilot-foundry/references/capability-tiers.md) — capability tiers + the perspective-dispatch degradation ladder
- [`AGENTS.md`](../AGENTS.md) §R9 (display-name format), §R14 (roster = names + policy only, no secrets)
- The `## Perspective dispatch` section in each coordinator persona (`agents/{foundry,forge,bob,alf}.agent.md`)
