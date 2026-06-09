# Env-Adaptive Cascade — First-Run Capability Scan + Tier-0 Routing (v0.4)

**Date**: 2026-06-06
**Tasks**: #46 (first-run environment scan + capabilities manifest), #47 (capability-adaptive cascade content)
**Status**: APPROVED — all 9 sections user-approved 2026-06-06 (sections 1–2, 3, 4, 5, 6, 7, 8, 9 individually)
**Forge cycle**: full COMPLEX cycle — 4 Claude approach agents + UX/DX advocate + Claude challenger (workflow `wf_2509322e-67e`), Codex challenger + Codex approach explorer (GPT-5.x, `/tmp/codex-mDHr7SAZyB/`), agy analyst (`SERVED_BY=gemini-3.5-flash`). One Claude approach agent (A3-hybrid) failed structured output; its ground was covered by the UX advocate + both external models.
**Research grounding**: `.wiki/wiki/comparisons/foundry-multi-model-orchestration-options.md` + 12 raw sources (`.wiki/raw/2026-06-05-*`), verified against live VS Code docs 2026-06-05.

---

## 0. Decision record (frozen before design)

| Decision | Answer | Consequence |
|---|---|---|
| Prod baseline | **Varies per machine** | Dynamic Tier 0–2 detection; no fixed floor assumption |
| Adaptation scope | **Foundry-shipped copies only**; foreign content suggest-only (deferred) | R2 spirit extends to all foreign files |
| Scan cadence | **First run only** + explicit manual refresh | No TTL, no auto-rescan; refresh is user-initiated |
| v0.4 scope | **Core + Tier-0 path** | Tier-1 copilot-CLI dispatch, foreign-content report deferred |
| PR logistics | Merge PR #8 first; new branch `feature/v0.4-env-adaptive-cascade` off main | Clean base |
| Model ceilings (user-corrected 2026-06-06) | **Claude Opus 4.8 / GPT-5.5 / Gemini 3.5 Flash** | WP-0 bumps stale persona version pins; floor pins use current names |

### Triple-model convergence record

All three models agreed: reject full install-time persona rendering (A1); the right shape is **thin hybrid — static personas with a baked Tier-0 floor as the PRIMARY safety path, manifest as hint not authority**; atomic safe-degrading manifest; MCP `initialize` never blocks; floor uses plain `runSubagent` (Experimental `agents:` allowlist = optimization only); cost-tier ceiling needs explicit handling.

One disagreement, resolved: agy proposed `foundry_capabilities(refresh=true)`; Codex flagged the `readOnlyHint` violation. **Resolution: strictly read-only tool; refresh = installer flag + standalone script run via `runInTerminal`.**

### Verified findings (Stage-1.5 discipline applied during convergence — all 6 VERIFIED against repo)

1. Persona `model:` chains use the BYOK form (`'Claude Opus 4.7 (anthropic)'`, forge.agent.md:5) — may not resolve on no-BYOK prod; ALSO stale on version number (4.8 is current).
2. **No coordinator persona lists the `agent` tool** (foundry/forge/bob/alf verified) — the Tier-0 path is currently unreachable.
3. pa.agent.md bans caching `foundry_health` across sessions ("Subprocess availability changes (codex/gemini auth, network); re-check each session") — manifest must not become a trusted routing authority.
4. AGENTS.md R7 says "33 unit tests"; actual foundry-server suite = **55** test methods.
5. `_check_cli` uses `timeout=5` per probe, sequential — naïve first-start scanning could stall; scanner uses 2s bounds + background thread.
6. forge.agent.md hard rule "NEVER skip the parallel Codex+Gemini step" is a dead-end instruction on Tier 0 — must become mechanism-conditional.

---

## 1. Goal

Make the foundry cascade **environment-adaptive**. On any machine — dev box with codex/gemini CLIs through locked-down prod with only VS Code + Copilot — the cascade detects available capabilities once (first run), records them, and **re-routes its multi-model work instead of failing**. Tier 0 retains genuine multi-model challenge via native VS Code subagents pinning different Copilot-catalog models (the Copilot catalog spans Anthropic + OpenAI + Google, so cross-CLI challenge degrades to cross-model-within-Copilot, not to single-model).

**Non-goals (v0.4)**: Tier-1 copilot-CLI dispatch; suggest-only report for foreign agent-foundry content; rewriting files foundry didn't ship; any persona templating engine; converting top-level persona `model:` chains to `(copilot)` form (that's #27, informed by O1).

## 2. Approach — "static floor + manifest hint + live tool"

1. **`foundry_env.py`** — one shared stdlib scanner module (installer + server import it): bounded probes (2s/binary), tier computation, atomic manifest write.
2. **`~/.vs-code-foundry/capabilities.json`** — written at install end + first server start (background). Labeled *"presence-detected, not a reachability/auth guarantee"*. No secrets, no TTL-trusted routing.
3. **`foundry_capabilities`** MCP tool (**16 visible tools after add; 17 schemas incl. hidden bridge; R4 cap 25**, `readOnlyHint: true`) — `{manifest_hint, live_probes (per-process session cache), recommended_routing, refresh_command}`. `recommended_routing` recomputed from LIVE probes (handles installed-but-logged-out).
4. **Persona changes**: add `'agent'` tool to coordinators; compact capability-routing section; **baked Tier-0 floor** (plain parallel `runSubagent`, `'(copilot)'` model-pin arrays, dedicated worker personas); hard rules rewritten mechanism-conditional; once-per-session tier banner; master-tier guidance.
5. **Mechanical tripwires**: stdlib unit tests + static persona text gates (the fork's first enforcement floor beyond prose).

Degradation ladder: `foundry_codex/gemini → native subagents (floor) → inline self-review` — each rung independent of the failed rung's infrastructure, each transition disclosed.

## 3. Components

| # | File | New/Mod | Est. | Purpose |
|---|---|---|---|---|
| C1 | `foundry-server/foundry_env.py` | NEW | ~180–220 LOC | `probe_binary()` (2s bound, bare-name invocation — resolved-path hardening deferred to #37-gated change), `probe_all()` (code, copilot, codex, gemini, agy, claude, git), `compute_tier()`, `build_manifest()` (schema v1), `write_manifest_atomic()` (tmp + `os.replace`), `read_manifest()` (corrupt → quarantine `.corrupt-<ts>` + safe default), `DEFAULT_SAFE_MANIFEST` |
| C2 | `foundry-server/foundry_server.py` | MOD | +60–80 LOC | `foundry_capabilities` tool; first-start daemon-thread scan when manifest missing (initialize unaffected; safe default until scan lands); `foundry_health` unchanged (stays live per pa rule) |
| C3 | `foundry-server/refresh_capabilities.py` | NEW | ~40–60 LOC | Standalone manual refresh: re-probe → atomic rewrite → print old→new tier delta. Deployed beside server file. The explicit-refresh affordance |
| C4 | `installer/install-foundry.py` | MOD | +50–70 LOC | Manifest write at install end (via `foundry_env` for one schema); `--refresh-capabilities` flag; deploys C1+C3 to `<home>/server/`; tier-verdict banner; reframe the "no CLIs" warning (~line 151) into positive Tier-0 wording. Verifier (`verify-foundry-setup.*`) gains G-check #13: manifest exists + parses + schema v1 |
| C5 | `agents/{foundry,forge,bob,alf}.agent.md` | MOD | +15–25 lines each | `'agent'` tool; capability-routing section; baked Tier-0 floor; conditional hard rules; once-per-session banner; cost-tier master guidance. `pa`: one-line health-vs-capabilities note. `kit`: unchanged |
| C6 | `agents/challenger.agent.md`, `agents/analyst.agent.md` | NEW | ~40–60 lines each | Tier-0 worker personas, `user-invocable: false` (dropdown-hidden, subagent-only). challenger `model: ['GPT-5.5 (copilot)', 'GPT-5 mini (copilot)']`; analyst `model: ['Gemini 3.5 Flash (copilot)', 'Gemini 3 Pro (copilot)']`. `install_agents()` picks them up by glob (8 personas total) |
| C7 | `foundry-server/tests/test_foundry_server.py` | MOD | +14–18 tests | See §6 |
| C8 | Docs | MOD | — | AGENTS.md (R7 count fix, R14, capability-tier paragraph), INSTALL.md ("Capability tiers" + refresh + fan-out cost note), PROJECT.md row, CHANGELOG `[0.4.0]`, `skills/vs-code-copilot-foundry/references/capability-tiers.md` (~100 lines), cross-repo-review.md R11 entry, tasks.md (#46/#47 status + file #48) |

Boundaries: R2 (nothing touches `~/.claude/`), R4 (16 visible / 17 schemas of 25), R8 (stdlib only), R9 (worker personas follow conventions), R13 (manifest in foundry home).

Structural choice (approved): C6 = dedicated workers rather than overloading coordinator personas (coordinator bodies are token-heavy and wrong-shaped for narrow review lanes).

## 4. Data flow

**Install time**: `check_prerequisites()` → `foundry_env.probe_all()` → `build_manifest(source="installer")` → atomic write → tier banner on stdout.

**First server start (manifest missing)**: initialize responds immediately; daemon thread probes + writes (`source="server-first-start"`); until done, `foundry_capabilities` returns `DEFAULT_SAFE_MANIFEST` (`tier: 0, status: "scanning", safe_default: true`). Worst transient = over-conservative routing, never a dead call.

**Persona routing (fan-out moments only, once per session)**:

```mermaid
sequenceDiagram
    participant F as coordinator persona
    participant CAP as foundry_capabilities
    participant CLI as foundry_codex/gemini
    participant SA as runSubagent → challenger/analyst
    F->>CAP: capability check (once/session)
    alt Tier 2 per live probes
        F->>CLI: parallel lanes
        Note over F: any CLI error → that lane falls to floor
    else no external CLIs
        F->>SA: FLOOR
    else tool unreachable (#21)
        Note over F: baked floor needs NO server
        F->>SA: FLOOR
    end
```

Three entry conditions, one identical floor — baked prose + native VS Code primitives, zero dependencies on foundry-server/manifest/CLIs.

**Tier-1 semantics in v0.4**: `compute_tier` returns 1 for copilot-CLI-only machines and the manifest records it, but personas treat Tier 1 **identically to Tier 0** (the Tier-1 copilot-CLI dispatch path is deferred; the tier label is informational/observability only). One sentence in each persona's routing block states this.

**Banner statefulness**: "once per session" = the persona emits the tier banner the first time its capability-routing block runs in a conversation — a prose instruction, best-effort, with **no external state store** (VS Code personas have no persistent per-session scratch). The banner is body prose, not separately tripwire-tested.

**Manual refresh**: `python3 ~/.vs-code-foundry/server/refresh_capabilities.py` (user, or persona via `runInTerminal`) → re-probe → atomic rewrite → prints tier delta.

**Manifest schema v1** (concrete):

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

Both `gemini` and `agy` probed (gemini CLI retires 2026-06-18; no schema change needed at cutover). Tool response ≠ raw manifest: adds `live_probes`, `recommended_routing` (live-recomputed), `refresh_command`, `routing_schema` version.

## 5. Error handling

Principle: **every failure degrades to the baked Tier-0 floor — never a dead end, never silent.**

| # | Failure | Behavior |
|---|---|---|
| E1 | Manifest missing | Background scan; safe default (`scanning`) meanwhile |
| E2 | Manifest corrupt | Quarantine rename → safe default → background re-scan; never raise |
| E3 | Partial write | Impossible: tmp + `os.replace` (atomic POSIX + NTFS same-volume) |
| E4 | Dir unwritable | stderr log; in-memory manifest for session; `persisted: false` flag |
| E5 | Probe hang | `timeout=2` per binary → `{available:false, error:"timeout"}`; background thread anyway |
| E6 | Tool unreachable (#21: no workspace mcp.json) | Baked floor IS the primary path; banner explains + points to workspace wiring |
| E7 | CLI present, auth-dead | Live layer catches at call time → lane falls to floor + disclosed substitution |
| E8 | Cost-tier ceiling downgrade | Array pins resolve down-chain; master-tier instruction; lanes labeled `requested_model`; disclosure wording gated on M2 result |
| E9 | `agents:` allowlist regresses (Experimental) | Floor never depends on it — plain runSubagent by name |
| E10 | `runSubagent` unavailable | Last rung: inline sequential self-review + explicit single-model disclosure |
| E11 | Schema/routing version mismatch | Treated identically to E6 → floor |
| E12 | Scan thread crashes | try/except wrapper; safe default persists; retry next start |
| E13 | Stale manifest (machine changed) | `recommended_routing` follows live probes; tool response suggests refresh command (self-advertising affordance) |

Deliberate non-behaviors: no auto-refresh on drift (first-run-only is the user's decision); no retry loops (one fall *down* the ladder per lane, then report).

## 6. Testing

**Layer 1 — Python units** (~21–24 new): `TestFoundryEnv` (tier matrix, schema keys, ISO-8601, no-secrets guard, probe timeout via fake hanging script, missing binary no-raise); `TestManifestIO` (atomicity under simulated failure, corrupt→quarantine+safe-default, missing→safe-default, unwritable→in-memory `persisted:false` [skipIf nt/root]); `TestCapabilitiesTool` (readOnlyHint present, ≤25 tool guard, response shape, scanning-state safe default); `TestInstallerCapabilities` (manifest written under isolated HOME/prefix, `--refresh-capabilities` touches only the manifest, C1+C3 deployed).

**Layer 2 — static persona tripwires** (`TestPersonaTripwires`, 5–6): (1) cascade personas list `'agent'`; (2) BOTH marker headings present verbatim: `## Capability routing` AND `## Capability floor (Tier 0)`; (3) **no ungated `foundry_codex`/`foundry_gemini` references** — single mechanical predicate: the *gated zone* is every body line from the `## Capability routing` heading up to (exclusive) the next `## ` heading; every body line matching `foundry_(codex|gemini)` must either fall inside the gated zone OR contain the literal token `when available`. No other escape; frontmatter `tools:` entries (`foundry/*`) are exempt; (4) floor pins are `'(copilot)'`-qualified arrays; (5) workers have `user-invocable: false` + non-empty model arrays; (6) frontmatter minimal-parse check (stdlib-only — full YAML validation impossible, documented).

**Layer 3 — manual smoke (win11-laptop, extends #23's round; results → `remote_claude.md`)**: M1 = `'(copilot)'` pin resolves on clean no-BYOK install (answers O1); M2 = expanded subagent call shows resolved model? (answers O2, gates E8 wording upgrade); M3 = remove workspace mcp.json → floor + E6 banner, no dead loop.

Counts (two baselines, stated once): **foundry-server suite 55 → ~78–82**; **combined both-server suite 98 → ~121–125** (43 personal-os tests unchanged). Exact numbers re-counted at ship; acceptance is "full suite green", never a hardcoded count. Same WP fixes the stale "33" in AGENTS.md/PROJECT.md. All new tests tempfile/sys.executable-based (windows-latest-compatible; doesn't deepen #37 debt).

## 7. Performance

| Path | Budget |
|---|---|
| MCP initialize | 0 added (scan never on handshake path) |
| First-run scan | ≤ ~15s worst-case, <3s typical; background |
| `foundry_capabilities` | <5ms warm (file read + per-process probe cache; first call/session pays one live round ≈ today's `foundry_health`) |
| `refresh_capabilities.py` | <5s, synchronous by design |
| Installer delta | +1–3s |

Token budget: +15–25 lines/persona (~250–400 tok), <10% body growth; check fires once/session at fan-out moments only; banner once/session. Fan-out economics: floor uses **2 workers** (challenger + analyst) — N× Copilot-meter cost, one INSTALL.md line for prod admins; array pins degrade cost gracefully under the ceiling.

## 8. Open questions — accepted dispositions

| # | Question | Disposition |
|---|---|---|
| O1 | `'(copilot)'` pin resolution on clean no-BYOK install | Ship per documented grammar; M1 validates; one-line fix if wrong. Intersects #27 |
| O2 | Does runSubagent expose resolved model? | M2 answers; banner ships conservative "requested-model" wording; upgrade post-validation |
| O3 | gemini CLI retirement 2026-06-18 → Tier-2 analyst lane | Out of v0.4; manifest probes both gemini+agy; **file task #48** |
| O4 | Convert top-level persona model chains to `(copilot)`? | No — floor pins only; #27 owns the matrix. (WP-0 bumps stale *version numbers* in place: Opus 4.7→4.8) |
| O5 | New AGENTS.md rule? | **Yes — R14**: "Capability adaptation rewrites only foundry-shipped copies (never foreign files, never `~/.claude/`); `capabilities.json` is a presence hint, not a routing authority, and never contains secrets/auth state." |

Phase-2 candidates noted, not in scope: server-side `foundry_explore`/`foundry_design` mechanical routing (evolves dormant #7); Tier-1 copilot-CLI dispatch; foreign-content suggest-only report.

## 9. Work packages

Dependency graph: WP-0 → WP-8; WP-1 → {WP-2, WP-3, WP-4}; WP-5 → WP-6 → WP-7; {WP-2, WP-4, WP-7} → WP-8 → WP-9.

| WP | Scope | Acceptance |
|---|---|---|
| WP-0 | AGENTS.md R7 count fix (re-counted), model-name currency bump across 6 persona chains (Opus 4.7→4.8; verify others current: GPT-5.5, Sonnet 4.6+), add R14 | grep shows no "4.7" in persona model chains; R14 present; counts accurate |
| WP-1 | C1 `foundry_env.py` + `TestFoundryEnv` + `TestManifestIO` | new tests green; module importable standalone; no non-stdlib imports |
| WP-2 | C2 server: tool + daemon scan + session probe cache | `TestCapabilitiesTool` green; tools/list shows **16 visible entries (17 incl. hidden bridge when enabled)** incl. capabilities with readOnlyHint; initialize latency unchanged |
| WP-3 | C3 `refresh_capabilities.py` | runs standalone; atomic rewrite; prints delta |
| WP-4 | C4 installer + verifier G-check #13 + **G3 persona-count fix** (pre-existing bug: G3 hardcodes 5 names, missing `kit` since v0.3.0; post-v0.4 there are 8 files). New G3 semantics: the **6 coordinator personas** (foundry, forge, bob, alf, pa, kit) are required by name; worker personas (challenger, analyst) are present-if-globbed, never name-asserted | `TestInstallerCapabilities` green; isolated-prefix smoke shows banner + manifest; `--refresh-capabilities` is surgical; verifier passes on a fresh 8-persona install |
| WP-5 | C6 worker personas (current model pins per §0 ceilings) | files valid per tripwires; install_agents picks them up |
| WP-6 | C5 cascade persona edits + pa note (conservative E8 wording) | tripwires green; no ungated CLI refs; floor sections present |
| WP-7 | `TestPersonaTripwires` | 5–6 gates green against WP-5/6 output |
| WP-8 | C8 docs + cross-repo-review entry + tasks.md (#48 filed) | docs build; R10 caps respected; CHANGELOG `[0.4.0]` |
| WP-9 | `VERSION = "0.4.0"` both sites; full suite green (combined ~121–125 per §6); branch + PR (no auto-merge) | suite output in report; PR opened |

Per-WP commits (house pattern). **Not bob's**: M1–M3 manual smoke post-merge; **v0.4 tag waits for M1**.

Branch: `feature/v0.4-env-adaptive-cascade` off main (post-PR-#8 merge).

## Component Contract Map

`progress/contract-map.yaml` **rev 3** (G2: PASS) — extends the rev 2 baseline (15 components, 5 flows) with the 5 new components below plus call-graph/integration updates to the four cascade personas, foundry-server, installer-foundry, and workspace-verifier (12→13 G-checks).

| Component | Purpose | Inputs | Outputs | Callers | Callees | Flow role |
|---|---|---|---|---|---|---|
| foundry-env-scanner | Shared stdlib capability scanner: bounded probes, tier computation, atomic manifest IO | probe_targets (opaque), foundry_home (opaque) | capabilities_manifest (opaque), scan_timestamp (iso_8601_datetime) | foundry-server, installer-foundry, refresh-capabilities-script, foundry-capabilities-tool | — | terminal |
| foundry-capabilities-tool | Read-only MCP tool: manifest hint + live probes + live-recomputed routing | capabilities_params (opaque) | capabilities_report (opaque) | foundry-server | foundry-env-scanner | terminal |
| refresh-capabilities-script | Standalone manual refresh: re-probe → atomic rewrite → tier delta | refresh_args (opaque) | tier_delta_report (opaque) | — (user/persona via terminal) | foundry-env-scanner | entry |
| persona-challenger | Tier-0 challenge worker, GPT-family `(copilot)` array, subagent-only | challenge_brief (opaque) | challenge_verdict (opaque) | foundry/forge/bob/alf personas | — | terminal |
| persona-analyst | Tier-0 analysis worker, Gemini-family `(copilot)` array, subagent-only | analysis_brief (opaque) | analysis_report (opaque) | foundry/forge/bob/alf personas | — | terminal |

**Updated existing components**: persona-foundry/forge/bob/alf (callees += both workers; Tier-0 floor integration point; tripwire success criteria), foundry-server (callees += capabilities-tool + env-scanner; 16/17-tool criteria; first-start daemon scan), installer-foundry (callees += env-scanner; manifest write + `--refresh-capabilities` + deploy + banner), workspace-verifier (13 G-checks).

**Declared flows (7 total)**: FLOW-001…005 unchanged from rev 2; **FLOW-006** (Tier-0 design challenge: forge → challenger via runSubagent floor, critical); **FLOW-007** (first-run scan: installer → env-scanner → manifest, critical).

**New semantic types declared for this project**: none (existing registry + `technical` closed list + `kind: opaque` suffice; manifest content is deliberately opaque-presence data, never secrets — R14).
