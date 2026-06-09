# Capability tiers — env-adaptive cascade (v0.4.0+)

How VS Code Foundry detects what a machine can do and re-routes its multi-model work so the cascade never fails just because a CLI is missing.

> **Bottom line:** foundry scans for optional tools **once** (first run), records the result in `~/.vs-code-foundry/capabilities.json`, and routes its challenger/analyst fan-out to whatever the machine actually has. The manifest is a **presence hint, not a routing authority** — the live `foundry_capabilities` tool re-probes at call time. Every machine, including the most locked-down enterprise box with nothing but VS Code + Copilot (Tier 0), gets the real design → build → review cascade.

## The tier model

| Tier | Label | What the machine has | Multi-model challenge mechanism |
|---|---|---|---|
| **2** | `tier-2-external-clis` | VS Code + Copilot **and** external AI CLIs (`codex`, `gemini`/`agy`) | Parallel CLI lanes: `foundry_codex` (challenger) + `foundry_gemini` (analyst) |
| **1** | `tier-1-copilot-cli` | Copilot CLI present, no external AI CLIs | **Treated identically to Tier 0** in v0.4 — the Copilot-CLI dispatch path is deferred; the label is informational/observability only |
| **0** | `tier-0-native-copilot` | VS Code + Copilot only | **Native VS Code subagents** — `runSubagent` fans out to `@challenger` and `@analyst`, each pinning a different Copilot-catalog model |

**Tier 0 is a full-featured floor, not a degraded mode.** The Copilot catalog already spans Anthropic + OpenAI + Google, so Tier 0 keeps genuine cross-model challenge — it degrades cross-*CLI* challenge to cross-*model-within-Copilot*, never to a single-model echo.

## Degradation ladder

```
foundry_codex / foundry_gemini   (Tier 2, external CLIs)
        │  any CLI error, auth-dead, or tool unreachable
        ▼
native subagents (FLOOR)         runSubagent → @challenger / @analyst
        │  runSubagent itself unavailable
        ▼
inline self-review               sequential, explicit single-model disclosure
```

## Perspective dispatch (v0.5)

v0.5 adds a **dynamic** fan-out lane BESIDE the capability routing above (it does
not replace it). A coordinator self-classifies task complexity, reads the
`perspective_policy` sibling on `foundry_capabilities` (the frozen
`recommended_routing` contract is untouched — no new MCP tool, R4), and dispatches
each `(stance, model, angle, independent)` tuple via `runSubagent` with an
**explicit `model=`** drawn from the plan. Stance, model, and angle are three
orthogonal axes: challengers can be all three vendors, or the same model on
different angles, or a lead-self perspective (flagged `independent:false`, never
counted as cross-model corroboration).

The plan is sized by complexity (`trivial`→0, `simple`→1, `medium`→2,
`complex`→4 after deterministic truncation) and capped by `max_parallel` +
`max_rounds`. It is a pure projection of the static `model_roster` (in
`config.json`, deep-merged over `roster.py`'s `DEFAULT_ROSTER`) + the live probes,
so `readOnlyHint`/idempotency stay honest.

Its own degradation ladder (each rung independent of the failed rung):

```
perspective_policy (server)      foundry_capabilities → roster.resolve_perspectives
        │  server unreachable (no workspace mcp.json / tool error)
        ▼
baked default plan (persona)     prose plan in the coordinator's ## Perspective dispatch section
        │  runSubagent itself unavailable
        ▼
inline single-model self-review  explicit single-model disclosure
```

**Diversity is tier-qualified, never over-claimed.** Tier-2 (a live external CLI
subprocess the server controls) → `resolved:"verified"`. Tier-0 (in-session
subagent — the explicit-model param is a *request*, a cost-tier ceiling may
resolve it down the fallback chain) → `resolved:"unknown"` → the coordinator caps
confidence and makes **no cross-model corroboration claim**. Workers append a
`served_by=` trailer; it is a hint, never proof (no collision-detection — that
would be theater on a signal that is silent precisely where the fallback happens).

Each rung is independent of the failed rung's infrastructure, and **every transition is disclosed** in the cascade's output. There are no retry loops — one fall *down* the ladder per lane, then report.

## Manifest schema (v1)

`~/.vs-code-foundry/capabilities.json`, written at install end + first server start, refreshed on demand:

```json
{
  "schema_version": 1,
  "generated_at": "2026-06-06T12:00:00Z",
  "source": "installer | server-first-start | manual-refresh",
  "foundry_version": "0.4.0",
  "disclaimer": "presence-detected, not a reachability/auth guarantee",
  "tools": {
    "code":    {"available": true,  "path": "/usr/bin/code", "version": "1.123.0"},
    "copilot": {"available": false, "path": null, "version": null},
    "codex":   {"available": false, "path": null, "version": null},
    "gemini":  {"available": false, "path": null, "version": null},
    "agy":     {"available": false, "path": null, "version": null},
    "claude":  {"available": false, "path": null, "version": null, "bridge_enabled": false}
  },
  "capabilities": {
    "external_ai_clis": false,
    "copilot_cli_dispatch": false,
    "native_subagents_assumed": true
  },
  "tier": 0,
  "tier_label": "tier-0-native-copilot"
}
```

Both `gemini` and `agy` are probed (the gemini CLI retires 2026-06-18; no schema change needed at the cutover). **R14: the manifest never contains secrets or auth state** — only presence (`available`), resolved `path`, and `version`.

## Routing semantics

A coordinator persona (`@foundry`, `@forge`, `@bob`, `@alf`) runs a capability check **once per session**, at the first MEDIUM+ fan-out moment:

1. Call `foundry_capabilities`. Route off the LIVE `recommended_routing` (recomputed from per-process live probes, **not** the cached manifest tier) — this catches installed-but-logged-out CLIs.
2. **Tier 2** → parallel CLI lanes. Any CLI error on a lane → that lane alone falls to the floor (disclosed).
3. **Tool unreachable** (no workspace `mcp.json`) or **no external CLIs** → the baked floor, which needs no server.
4. Emit a one-line **tier banner** the first time the block runs: the tier, whether lanes resolved to CLIs or the floor, and the refresh pointer. When a lane was substituted, state it conservatively — *"requested: `<model>` — resolution unverified"* — never claim a resolved model (E8).

The banner is best-effort body prose: VS Code personas have no persistent per-session scratch store, so "once per session" is a prose instruction, not externally enforced.

## Floor mechanics

The floor is plain parallel `runSubagent` fan-out to the dedicated worker personas, each with a **self-contained brief** (workers inherit no conversation history):

```
runSubagent('challenger', { prompt: "<self-contained challenger brief>" })
runSubagent('analyst',    { prompt: "<self-contained analyst brief>" })
```

- The workers are `user-invocable: false` — dropdown-hidden, subagent-only.
- As of **v0.5** there are **four** stance workers — `challenger` (find failure modes), `analyst` (map trade-offs), `proposer` (find options), `steelman` (defend leading option) — each model-agnostic. Their `model:` arrays are **cross-vendor FALLBACK chains spanning ≥2 distinct vendor families** (the Codex C3 fix: NOT vendor-locked, so an over-tier request resolves to a *different* cheaper vendor rather than the master = silent self-review). The perspective plan's explicit `model=` chooses the actual model per dispatch; the array is only the safety net.
- The `agents:` allowlist on the coordinators (the workers) is an **optimization only** — the floor works via plain `runSubagent` by name regardless of the Experimental allowlist.
- Run the coordinator itself on the highest-tier model available (the Opus 4.8 ceiling) so a cost-tier ceiling does not collapse the workers down-chain.

## Refresh affordance

The scan is **first-run-only** — no TTL, no auto-rescan. When the machine changes (you installed/removed a CLI, or logged in):

```bash
python3 ~/.vs-code-foundry/server/refresh_capabilities.py
```

Re-probes, atomically rewrites the manifest, and prints the old → new tier delta. Equivalently `install-foundry.py --refresh-capabilities` (surgical — touches only the manifest). The `foundry_capabilities` tool response also self-advertises this command in its `refresh_command` field, so a stale manifest is self-correcting at the point of use.

## Cost-tier ceiling guidance

The v0.5 perspective fan-out is **sized by complexity** (`trivial`→0, `simple`→1, `medium`→2, `complex`→up to 4) and **capped** by `max_parallel` + `max_rounds=2`. N parallel workers ≈ **N× Copilot premium-credit usage** for that round. The worker `model:` arrays degrade gracefully under a cost-tier ceiling (the cross-vendor array resolves down-chain to a *different* vendor), and lanes are labeled with their *requested* model rather than a guaranteed one. The caps + the "one plan per design decision, not per WP" rule are the cost control; the platform offers no runtime gate. Prod admins sizing Copilot seat capacity should plan for the worst case (COMPLEX = 4 workers × 2 rounds); to tune it, edit `model_roster.fanout_policy` in `config.json`.

## Mechanical enforcement

Two test layers keep this contract honest (`foundry-server/tests/test_foundry_server.py`, stdlib `unittest`):

- **Layer 1 — Python units**: `TestFoundryEnv`, `TestManifestIO`, `TestCapabilitiesTool`, `TestRefreshCapabilities`, `TestInstallerCapabilities`, plus v0.5 `TestRoster`, `TestPerspectivePolicy`, `TestConfigDeepMerge`.
- **Layer 2 — static persona tripwires** (`TestPersonaTripwires`, 11 gates): cascade personas list `'agent'`; both floor headings present; no ungated `foundry_codex`/`foundry_gemini` references; floor pins `(copilot)`-qualified; workers `user-invocable: false`; minimal frontmatter parse for all **10** personas; **(v0.5)** workers span ≥2 distinct vendor families; coordinators carry `## Perspective dispatch` AND forward `model=` into `runSubagent`; coordinators cite the fan-out caps; workers carry the `served_by=` trailer; no stale `4.7` anywhere under `agents/`.

See [`docs/plans/2026-06-06-env-adaptive-cascade-design.md`](../../../docs/plans/2026-06-06-env-adaptive-cascade-design.md) for the v0.4 design (error matrix E1–E13, manual smoke M1–M3) and [`docs/plans/2026-06-08-dynamic-perspective-dispatch-design.md`](../../../docs/plans/2026-06-08-dynamic-perspective-dispatch-design.md) for the v0.5 perspective-dispatch design (error matrix F1–F10, manual smoke MS1–MS5).
