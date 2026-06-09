# Dynamic Perspective Dispatch — Stance × Model × Angle Fan-out (v0.5)

**Date**: 2026-06-08
**Supersedes/extends**: `docs/plans/2026-06-06-env-adaptive-cascade-design.md` (v0.4.0 static Tier-0 floor)
**Closes by design**: tasks.md #48 (gemini-CLI retirement re-point), the dormant "config-driven model selection" item, the stale `Claude Opus 4.7` pin at `forge.agent.md:109`; supersedes `docs/models.md`
**Status**: APPROVED — design gate passed 2026-06-08 (user: "Approve — write doc + build")
**Forge cycle**: full COMPLEX cycle. 4 Claude approach agents (A1-prose / A2-planner-tool / A3-config-roster / A4-stance-synthesis) + Claude challenger + agy analyst (`SERVED_BY=gemini-3.5-flash`) + Codex adversarial-review (GPT, on the converged MVP). All findings verified against the live repo (Stage 1.5).
**Research grounding**: bound `.wiki/` — `comparisons/foundry-multi-model-orchestration-options.md`, `patterns/vscode-subagents-multi-model.md`, `architecture/vscode-agent-taxonomy.md`; live VS Code subagents docs (model-selection precedence + cost-tier ceiling).

---

## 0. Decision record (frozen before design)

| Decision | Answer | Consequence |
|---|---|---|
| What rotates by complexity | **Challenger fan-out only; master stays Claude Opus 4.8 (cost-tier ceiling)** | Ceiling master ⇒ every cheaper perspective is spawnable in-session at Tier 0; NO CLI escape hatch needed |
| Stance structure | **Named library separate from model**: proposer / challenger / analyst / steelman | Stance, model, and prompt-angle are three orthogonal axes |
| Where model is chosen | **At dispatch** via `runSubagent` explicit-model param (priority #1 > frontmatter > parent; shipped VS Code 1.116–1.117) | One model-agnostic stance worker spawned on N models |
| Dispatch object | **A perspective plan = list of `(stance, model, angle)` tuples**, NOT a `stance → model` map | Supports "one stance across all 3 vendors", "several stances on one model", lead-self-challenge |
| Policy surface | **Sibling `perspective_policy` key on `foundry_capabilities`** — the frozen 2-key `recommended_routing` contract is untouched | Preserves the stable lane→executor contract + its test (Codex C1) |
| Worker `model:` arrays | **Kept as cross-vendor FALLBACK chains** — NOT removed | Removing them would route an over-tier request straight to master = silent self-review (Codex C3) |
| served_by collision-detection | **CUT** | Theater on a self-reported signal that is silent precisely where the fallback happens (Claude challenger C3) |
| New MCP tool | **None** | Server can't gate native `runSubagent`; a planner tool is "expensive advice" duplicating `_recommended_routing` (Claude challenger C1, GF-2) |

### Triple-model convergence record

- **All 4 Claude approaches** agreed the model must lift OUT of the worker INTO the dispatch call. A1 (prose) honest about the no-enforcement-floor gap; A2 (planner tool) **rejected** — duplicates the existing `_recommended_routing` (verified `foundry_server.py:676-697`), and the server can't gate `runSubagent` so the "mechanical floor" is theater; A3 (config-roster) is the genuinely-new capability ("models evolve = 1 edit"); A4 (stance grid + synthesis) owns the worker/merge layer.
- **agy** (gemini-3.5-flash) added: diversity is **tier-specific** — Tier-2 CLI-subprocess fan-out is server-verified, only Tier-0 in-session subagents carry the silent-fallback risk; cross-vendor matters because LLMs show *family-egocentric bias* (MoA / LMSYS-MT-Bench).
- **Codex** (adversarial on the converged MVP) caught three shared blind spots — see §0 rows: worker-array-is-the-fallback (C3), `stance→model` still locks one model per stance so it doesn't meet the ask (needs `(stance×model×angle)` tuples), and the broken config lifecycle (installer clobbers `config.json`).

### Stage-1.5 verified findings (against the live repo)

1. `_recommended_routing()` (`foundry_server.py:676-697`) **exists** — pure, live-probe-driven, 2-key (`design_challenge`, `analyst`) lane→executor. Already absorbs #48: line 689 `gemini_live = avail("gemini") or avail("agy")`. **Frozen by this design.**
2. `foundry_capabilities()` already returns `recommended_routing` (`:716`), `readOnlyHint: true`. We add a **sibling** key, never mutate the existing one.
3. Config merge is shallow — `defaults.update(user_cfg)` (`foundry_server.py:98`) — unsafe for a nested roster.
4. Installer overwrites `config.json` unconditionally (`install-foundry.py:559`) — "one JSON edit" would be erased on reinstall. **Prerequisite fix.**
5. Distinct `foundry_*` names ≈ 18 (docs say "16 visible/17 schemas") — R4 headroom tighter than documented; reinforces "add no new tool". Reconcile the count in docs.
6. Stale `'Claude Opus 4.7 (anthropic)'` in a code-comment example at `forge.agent.md:109` (v0.4.0 WP-0 miss).

---

## 1. Goal

Make the cascade's challenge/review fan-out **dynamic and non-locked**. Stance, model, and prompt-angle are three orthogonal axes. A coordinator composes a *perspective plan* sized by task complexity, dispatches each `(stance, model, angle)` tuple via `runSubagent`'s explicit-model param, and synthesizes the returns with **honest, mechanically-bounded diversity claims**. The master stays Opus 4.8 (the cost-tier ceiling) so the full cheaper-model palette is spawnable in-session at Tier 0; on Tier 2 the existing CLI-subprocess lanes give *verified* model diversity.

**Delivers the user's ask:** challengers can be all 3 vendors *or* the same model on different angles; challenger-can-be-itself (without being counted as independent cross-model evidence); models swap via one config edit as the landscape evolves — nothing locked to a role.

**Non-goals (v0.5):** a server-side planner/executor tool (cut); behavioral model-family probes (agy's "context-shibboleth" — deferred); recursive lead-self nesting (`agents:`-self + depth flag — deferred; lead-self is a flat subagent); converting *all* top-level coordinator `model:` chains to `(copilot)` (that's #27); angle fully independent of stance (v0.5 angle defaults from stance, override-allowed).

---

## 2. Approach — "roster data + sibling policy projection + honest synthesis"

1. **`roster.py`** — one shared stdlib module (server + installer import it): `DEFAULT_ROSTER` (baked safe default, mirrors `DEFAULT_SAFE_MANIFEST`), `read_roster(home)` (deep-merge over defaults; corrupt/missing → defaults; never raises), `resolve_perspectives(complexity, roster, live_probes)` → a **perspective plan**.
2. **`perspective_policy` sibling key** on `foundry_capabilities` — pure projection of `live_probes` + roster. The frozen `recommended_routing` is untouched; `readOnlyHint`/idempotency stay honest because the projection is deterministic from environment + static config (the *complexity input* is passed by the caller, mirroring how the persona already self-classifies).
3. **Stance personas** — `proposer` + `steelman` new; `challenger` + `analyst` re-cast. Each is **model-agnostic in intent but carries a cross-vendor `model:` fallback array** (the deterministic safety net when an explicit model is unavailable). `user-invocable: false`.
4. **Coordinator consumption** — `foundry/forge/bob/alf` read `perspective_policy`, dispatch each tuple via `runSubagent({model, prompt})`, and synthesize with the 3-fact honesty model. A **baked default plan** in persona prose keeps the floor alive when the MCP server is unreachable (preserves v0.4.0 E6).
5. **Enforcement** — `TestPersonaTripwires` static gates + manual smoke (the platform's only real assurance; the server cannot gate `runSubagent`).
6. **Config lifecycle** — deep-merge defaulting + installer preserves user `config.json` (prerequisite).

Degradation ladder (each rung independent of the failed rung): `perspective_policy (server) → baked default plan (persona prose) → inline single-model self-review`, every transition disclosed.

---

## 3. Components

| # | File | New/Mod | Est. | Purpose |
|---|---|---|---|---|
| C1 | `foundry-server/roster.py` | NEW | ~120–150 LOC | `DEFAULT_ROSTER`, `ROSTER_SCHEMA_VERSION`, `POLICY_SCHEMA_VERSION`, `read_roster()` (deep-merge, corrupt-safe), `resolve_perspectives(complexity, roster, live_probes)` → perspective plan; deterministic truncation to `max_parallel`; expands a stance's `vendors:[...]` into one tuple per vendor; flags lead-self `independent:false` |
| C2 | `foundry-server/foundry_server.py` | MOD | +35–50 LOC | `foundry_capabilities` gains a `perspective_policy` key (calls `roster.resolve_perspectives`); `recommended_routing` UNCHANGED; **deep-merge** config load (replace shallow `defaults.update` at :98; `load_config` opens at :83) |
| C3 | `installer/install-foundry.py` | MOD | +30–45 LOC | Preserve existing `config.json` user values on reinstall (deep-merge `model_roster` + others into the written default; stop the unconditional clobber at :559); deploy `roster.py` beside server |
| C4 | `agents/proposer.agent.md`, `agents/steelman.agent.md` | NEW | ~45–60 lines each | Stance workers: proposer (find options → 2–4 distinct options + cheapest test each); steelman (defend the leading option → strongest case + 2 conditions it still fails). `user-invocable:false`, cross-vendor `model:` fallback array, `served_by=` trailer |
| C5 | `agents/challenger.agent.md`, `agents/analyst.agent.md` | MOD | +8–15 lines each | Re-cast model-agnostic: keep cross-vendor fallback array (≥2 vendors), add explicit-dispatch note + `served_by=` trailer + angle line. Existing E8 caveat retained |
| C6 | `agents/{foundry,forge,bob,alf}.agent.md` | MOD | +20–30 lines each | Perspective-plan consumption block (read `perspective_policy` → `runSubagent` per tuple with explicit `model`); 3-fact diversity honesty + two-gate synthesis; cite fan-out caps; lead-self non-independent; baked default plan (server-down floor). `## Perspective dispatch` is a NEW section added beside the retained v0.4.0 `## Capability routing` / `## Capability floor (Tier 0)` headings (not a rename). Fix stale 4.7 at forge:109 |
| C7 | `foundry-server/tests/test_foundry_server.py` | MOD | +~20 tests | `TestRoster` + `TestPerspectivePolicy` + `TestPersonaTripwires` extension (see §6) |
| C8 | Docs | MOD | — | Rewrite `docs/models.md` → pointer (retain its served_by-reliability note); AGENTS.md (R7 count, tool-count reconcile, optional R15); INSTALL.md (fan-out cost + config-preserve note); `references/capability-tiers.md`; CHANGELOG `[0.5.0]`; cross-repo-review.md R11; tasks.md (#48 + config-driven item closed); `VERSION="0.5.0"` both sites |

Boundaries: R2 (nothing touches `~/.claude/`), R4 (no new tool — stays ≤25), R8 (stdlib only), R9 (display-names), R12 (cuts honored), R14 (roster holds model **names + policy only**, no secrets/auth/presence — categorically distinct from `capabilities.json`).

---

## 4. Data flow

**Perspective plan shape** (`resolve_perspectives` output, `POLICY_SCHEMA_VERSION=1`):

```json
{
  "complexity": "complex",
  "master": "Claude Opus 4.8 (anthropic)",
  "perspectives": [
    {"stance": "challenger", "model": "GPT-5.5 (copilot)",        "angle": "find failure modes", "independent": true},
    {"stance": "challenger", "model": "Gemini 3.5 Flash (copilot)","angle": "find failure modes", "independent": true},
    {"stance": "analyst",    "model": "Gemini 3.5 Flash (copilot)","angle": "map trade-offs",     "independent": true},
    {"stance": "steelman",   "model": "Claude Opus 4.8 (copilot)", "angle": "defend leading option","independent": false}
  ],
  "caps": {"max_parallel": 4, "max_rounds": 2},
  "diversity": {"requested_vendors": ["openai","google","anthropic"], "resolved": "unknown", "angle_verified": true},
  "truncated": false,
  "policy_schema": 1
}
```

- `resolved` = `"verified"` when the lane runs a CLI subprocess (Tier 2 — server controls the binary) and `"unknown"` for in-session subagents (Tier 0). `independent:false` marks the lead-self perspective (never counted as cross-model corroboration).
- A stance whose policy lists `vendors:["openai","google","anthropic"]` expands into one tuple per vendor (**"challengers can be all 3"**). The whole list is truncated to `max_parallel` deterministically (stable order: by policy order, then vendor order).

**`model_roster`** (in `config.json`, deep-merged over `DEFAULT_ROSTER`):

```json
"model_roster": {
  "schema_version": 1,
  "lead_default": "Claude Opus 4.8 (anthropic)",
  "vendors": {
    "anthropic": ["Claude Opus 4.8 (copilot)", "Claude Sonnet 4.6 (copilot)"],
    "openai":    ["GPT-5.5 (copilot)", "GPT-5 mini (copilot)"],
    "google":    ["Gemini 3.5 Flash (copilot)", "Gemini 3 Pro (copilot)"]
  },
  "stances": {
    "proposer":   {"angle": "find options"},
    "challenger": {"angle": "find failure modes"},
    "analyst":    {"angle": "map trade-offs"},
    "steelman":   {"angle": "defend leading option"}
  },
  "fanout_policy": {
    "trivial": {"max_parallel": 0, "plan": []},
    "simple":  {"max_parallel": 1, "plan": [{"stance": "challenger", "vendors": ["openai"]}]},
    "medium":  {"max_parallel": 2, "plan": [{"stance": "challenger", "vendors": ["openai"]}, {"stance": "analyst", "vendors": ["google"]}]},
    "complex": {"max_parallel": 4, "plan": [{"stance": "proposer", "vendors": ["anthropic"]}, {"stance": "challenger", "vendors": ["openai","google","anthropic"]}, {"stance": "analyst", "vendors": ["google"]}, {"stance": "steelman", "vendors": ["anthropic"]}]}
  },
  "caps": {"max_rounds": 2}
}
```

**Persona routing (fan-out moments, once/session):**

```mermaid
sequenceDiagram
    participant F as coordinator (Opus 4.8 master)
    participant CAP as foundry_capabilities.perspective_policy
    participant SA as runSubagent(stance, model=…)
    F->>F: self-classify complexity (trivial/simple/medium/complex)
    alt server reachable
        F->>CAP: perspective_policy(complexity)
        CAP-->>F: perspective plan [(stance,model,angle,independent)]
    else server unreachable (E6)
        Note over F: use BAKED default plan in persona prose
    end
    loop each tuple (≤ max_parallel)
        F->>SA: runSubagent(stance, {model, prompt+served_by probe})
    end
    Note over F: synthesis — 3-fact honesty; lead-self NOT independent;<br/>resolved=unknown ⇒ cap confidence, no cross-model corroboration claim
    F->>F: foundry_log_action(plan + per-tuple served_by)  %% #36
```

**Config read path**: `read_roster(home)` = `deep_merge(DEFAULT_ROSTER, load_config(home).get("model_roster", {}))`; corrupt/missing/schema-mismatch → `DEFAULT_ROSTER`. Never raises (mirrors `read_manifest`).

---

## 5. Error handling

Principle: **every failure degrades to a disclosed, lower-diversity floor — never a dead end, never a silent same-model collapse passed off as diversity.**

| # | Failure | Behavior |
|---|---|---|
| F1 | Roster missing/corrupt | `read_roster` → `DEFAULT_ROSTER`; stderr note; never raises |
| F2 | Config deep-merge collision | Deep-merge: user keys win at leaf level; unknown keys preserved; schema-mismatch roster block → defaults |
| F3 | MCP server unreachable (#21 / no workspace mcp.json) | Persona uses **baked default plan** (prose) — no server needed (preserves v0.4.0 E6) |
| F4 | **Cost-tier ceiling exceeded** (explicit model pricier than master) | Worker `model:` fallback array catches it (cross-vendor, NOT same-as-master) → resolves to a *different* cheaper vendor, preserving diversity; only if the whole array is unavailable does it fall to master, and that lane is then logged `resolved:collapsed` |
| F5 | In-session resolution unknown (Tier 0) | `diversity.resolved="unknown"` → synthesis caps confidence, treats returns as *independently-prompted* (angle-diverse) perspectives, **never** claims cross-model corroboration |
| F6 | Lead-self perspective | `independent:false` → counted as the master's own view, never as a corroborating vote |
| F7 | Plan exceeds `max_parallel` | Deterministic truncation (stable order); `truncated:true`; coordinator logs what was dropped (no silent cap) |
| F8 | Installer reinstall | Deep-merge preserves existing `model_roster` + user config; only fills missing keys |
| F9 | `runSubagent` unavailable | Last rung: inline sequential single-model self-review + explicit single-model disclosure |
| F10 | Stance unknown / vendor empty | Drop that tuple defensively; never crash; log skip |

Deliberate non-behaviors: no served_by collision-detection (unreliable signal); no behavioral model-probe (deferred); no auto-refresh.

---

## 6. Testing

**Layer 1 — Python units** (~16):
- `TestRoster`: `DEFAULT_ROSTER` schema keys; `read_roster` deep-merge (user leaf wins, unknown keys preserved); corrupt/missing → default; no-secrets guard (no key matches `key|token|secret|auth`); `resolve_perspectives` complexity matrix (trivial→0, simple→1, medium→2, complex→4 after truncation); vendor-expansion (challenger×3 vendors → 3 tuples); deterministic truncation order; lead-self `independent:false`; R9 display-name shape on all roster model strings.
- `TestPerspectivePolicy`: `foundry_capabilities` returns `perspective_policy`; `recommended_routing` **unchanged** (regression guard on the frozen 2-key contract); `readOnlyHint` still true; policy is pure (same input → same output).
- `TestConfigDeepMerge`: nested `model_roster` survives a partial user config; shallow-merge regression guard.

**Layer 2 — static persona tripwires** (`TestPersonaTripwires` extension, ~5): (a) `_WORKER_PERSONAS` = {proposer, challenger, analyst, steelman}, all `user-invocable:false` with `model:` arrays spanning **≥2 vendors** (not vendor-locked); (b) each coordinator body contains the verbatim `## Perspective dispatch` marker AND forwards `model=` into a `runSubagent` call (literal-token check), NOT a hardcoded single model; (c) coordinator body cites the fan-out caps token; (d) each worker body contains the `served_by=` trailer instruction; (e) no stale `4.7` anywhere in `agents/`.

**Layer 3 — manual smoke** (win11-laptop, extends #23/v0.4 M-set; results → `remote_claude.md`): MS1 explicit-model param honored on clean no-BYOK install; MS2 over-tier request → fallback array resolves to a *different vendor* (not master); MS3 unavailable explicit model → frontmatter fallback chain; MS4 server-unreachable → baked default plan fires (E6); MS5 invalid model string → graceful.

Counts (re-counted at ship; acceptance is "full suite green", never a hardcoded number): foundry-server suite ~93 → ~113–117; combined ~136 → ~156–160. New tests tempfile/`sys.executable`-based (windows-latest-compatible).

---

## 7. Performance

| Path | Budget |
|---|---|
| MCP initialize | 0 added (no scan on handshake) |
| `foundry_capabilities` w/ `perspective_policy` | <5ms warm (pure dict compute over cached probes + static roster) |
| `read_roster` | <2ms (one `load_config` read, cached by caller) |
| Fan-out (runtime, Copilot meter) | **~N× premium credits per round**, N = `max_parallel`; bounded by `max_parallel` (complex=4) and `max_rounds` (=2). One INSTALL.md line for prod admins |

Cost control is the caps (`max_parallel`, `max_rounds`) + the "one plan per design decision, not per WP" rule, cited in coordinator prose and asserted by tripwire (the cap *value* is data; honoring it is prose — the platform offers no runtime gate). Token budget: +20–30 lines/coordinator (~350–500 tok), <12% body growth, within R10.

---

## 8. Open questions — accepted dispositions

| # | Question | Disposition |
|---|---|---|
| O1 | `(copilot)` pin resolution on clean no-BYOK install | MS1 validates; ship per documented grammar; intersects #27 |
| O2 | Does `runSubagent` expose the *resolved* model? | MS1/MS2 answer; until then `resolved:"unknown"` + capped-confidence synthesis (never over-claims) |
| O3 | Angle independent of stance | v0.5: angle defaults from stance, policy may override per tuple; full free-form angle library deferred |
| O4 | Lead-self via recursive nesting | No — flat subagent, `independent:false`; recursive (`agents:`-self + depth≤5 Experimental) deferred until a need appears |
| O5 | New AGENTS.md rule? | **Optional R15**: "Model selection is dispatch-time + roster-driven; worker `model:` arrays are cross-vendor fallback chains, never role→vendor locks; diversity claims are tier-qualified (Tier-2 verified, Tier-0 requested-unverified)." Decide at WP-8 |
| O6 | Behavioral model-family probe (agy context-shibboleth) | Deferred — interesting but unproven; `resolved:"unknown"` honesty covers the gap without it |

---

## 9. Work packages

Dependency graph: **WP-0 → WP-1 → WP-2 → WP-6**; **WP-3 → WP-6**; **{WP-2, WP-6} → WP-7 → WP-8**. (WP-0 is the prerequisite hygiene/lifecycle fix Codex flagged.)

| WP | Scope | Acceptance |
|---|---|---|
| WP-0 | **Prereq lifecycle/hygiene**: config **deep-merge** (`foundry_server.py:98`) + installer **preserve** `config.json` (`install-foundry.py:559`); fix stale `4.7` at `forge.agent.md:109`; reconcile the tool-count statement in AGENTS.md/PROJECT.md | `TestConfigDeepMerge` green; reinstall smoke preserves a hand-edited `model_roster`; grep shows no `4.7` in `agents/` |
| WP-1 | C1 `roster.py` + `TestRoster` | new tests green; module importable standalone; stdlib-only; deterministic |
| WP-2 | C2 `foundry_capabilities` sibling `perspective_policy` + `TestPerspectivePolicy` | sibling present; `recommended_routing` byte-identical (regression guard); `readOnlyHint` true; no new tool (count unchanged) |
| WP-3 | C4 proposer + steelman personas; C5 re-cast challenger + analyst (cross-vendor fallback, served_by trailer, angle) | tripwires green; `install_agents` globs all 8+2 personas; workers span ≥2 vendors |
| WP-6 | C6 coordinator perspective-dispatch block + 3-fact synthesis + baked default plan + cap citation (foundry/forge/bob/alf) | tripwires green; baked plan present; lead-self `independent:false`; no hardcoded single-model dispatch |
| WP-7 | C7 `TestPersonaTripwires` extension + manual smoke MS1–MS5 doc'd in `remote_claude.md` | 5 static gates green against WP-3/WP-6 output |
| WP-8 | C8 docs: `docs/models.md`→pointer (keep served_by note), AGENTS.md (count + R7 + optional R15), INSTALL.md, capability-tiers.md, CHANGELOG `[0.5.0]`, cross-repo-review R11, tasks.md (#48 + config-driven closed), `VERSION="0.5.0"` both sites | docs build; R10 caps respected; full combined suite green |

Per-WP commits (house pattern). **Not bob's**: MS1–MS5 manual smoke post-merge; **v0.5 tag waits on MS1**. Branch: `feature/v0.5-dynamic-perspective-dispatch` off main.

---

## Component Contract Map

`progress/contract-map.yaml` **rev 4** — extends rev 3 (env-adaptive cascade) with the components below.

| Component | Purpose | Inputs | Outputs | Callers | Callees | Flow role |
|---|---|---|---|---|---|---|
| model-roster | Stdlib roster + perspective-plan resolver (deep-merge default, complexity→`(stance,model,angle)` tuples, deterministic truncation) | roster_config (opaque), complexity (technical), live_probes (opaque) | perspective_plan (opaque) | foundry-capabilities-tool, installer-foundry | — | terminal |
| persona-proposer | Tier-0 find-options stance worker (model-agnostic, cross-vendor fallback, subagent-only) | proposer_brief (opaque) | option_set (opaque) | foundry/forge/bob/alf personas | — | terminal |
| persona-steelman | Tier-0 defend-leading-option stance worker (model-agnostic, cross-vendor fallback, subagent-only) | steelman_brief (opaque) | defense_report (opaque) | foundry/forge/bob/alf personas | — | terminal |

**Updated existing components**: foundry-capabilities-tool (+`perspective_policy` projection; `recommended_routing` frozen), persona-challenger/persona-analyst (model-agnostic re-cast + cross-vendor fallback + served_by trailer), persona-foundry/forge/bob/alf (perspective-dispatch + 3-fact synthesis + baked default plan), foundry-server (config deep-merge), installer-foundry (config preserve + deploy roster.py).

**Declared flows**: FLOW-001…007 unchanged; **FLOW-008** (dynamic perspective dispatch: coordinator → `foundry_capabilities.perspective_policy` → `runSubagent` per tuple → synthesis, critical).

**New semantic types**: none (existing registry + `kind: opaque` suffice; roster content is model-name + policy data, never secrets — R14).
