# @testbed + testbed-server design — WORK IN PROGRESS

> **Status:** PAUSED at section 2 user-approved; sections 3-9 deferred to next session.
> **Started:** 2026-05-23 forge cycle (Claude Opus 4.7 lead + 3 approach agents + Claude challenger + Codex/GPT-5.5 challenger + Gemini 3.1 Pro analyst).
> **Target version:** v0.4 (separate PR from v0.3.4-followups currently in flight as PR #8).
> **Do NOT re-spawn the design team on resume** — full convergence captured below.

---

## How to resume

The next session should:

1. Read this file end-to-end (it captures the parallel-model team output + user decisions)
2. **Skip Step 1-6 of the forge protocol** (project context, clarifying Qs, complexity, tool probes, hard-rules — already done)
3. **Skip Step 6 design-exploration spawn** — outputs are captured in `## Approach agent results` and `## Challenger findings` below
4. **Resume at Step 7 section presentation, starting at Section 3 (Components)** — pause after each section per forge protocol
5. After all sections (3-9) approved, **promote this file** to the canonical `docs/plans/2026-05-23-testbed-and-contract-loop-design.md` by removing the "WIP" header + filling in the deferred sections
6. **Then** invoke `component-contract-mapping` skill to generate `progress/contract-map.yaml` for testbed-server's components (per forge Step 8a — testbed introduces new components, contract map is mandatory)
7. HMAC-sign per forge Step 8a.2 using `.forge/session.key`
8. Run G1 (`python3 ~/.claude/skills/_meta/gates.py G1 ... --no-ledger-binding`)
9. Run spec-review subagent (forge Step 8b)
10. After user approval, spawn bob (forge Step 9) — passing path to the canonical design doc + signed contract map

---

## Section 1 — Goal (USER-APPROVED 2026-05-23)

A new VS Code Copilot custom-agent persona — **`@testbed`** — and a third MCP server — **`testbed-server`** — that together implement a contract-driven verification layer for vs-code-foundry. @testbed reads any present ledger artifacts (contract-map, design-skeleton, wiring snapshot, functional-intent) and exercises the delivered product against them, producing structured **terminal** reports verdicting each declared item as `DECLARED-AND-DELIVERED` / `DECLARED-NOT-DELIVERED` / `DELIVERED-NOT-DECLARED` / `DELIVERED-BROKEN` / `INCONCLUSIVE` / `INFRA-FAILED`.

**Phase 1 (v0.4) ships three deterministic verification modalities:**

- **B — Functional UI** — replays declared `flows[]` from `progress/contract-map.yaml` via VS Code 1.121 browser-agent tools (`clickElement`, `typeInPage`, `runPlaywrightCode`); captures console errors and DOM transitions
- **C — Behavioral script/CLI** — exercises declared `function_class: script|cli|http|mcp_tool` integration points via subprocess (existing JobManager pattern); compares stdout/stderr/exit-code/response-shape against contract
- **D — Structural** — read-only verification that declared components/files/exports exist in the wiring graph + filesystem; cheapest, always runs

Modality **A — Visual** deferred to v0.5 (requires PIL/numpy-as-optional-dep or LLM-vision-as-advisory mode — out of scope for stdlib-only v0.4).

**Audiences (priority order):**
1. vs-code-foundry users running `@bob` — auto-invoked at @bob's Step 4 when HMAC-fresh ledger artifacts present
2. vs-code-foundry users running `@alf` — defers URL-rendered-behavior targets to @testbed
3. vs-code-foundry users running `@forge` on UI designs — optional "Preview with @testbed" handoff for mockups

**Why now:** VS Code 1.121 (May 2026) shipped browser-agent tools gated by `workbench.browser.enableChatTools`. Before 1.121 this work wasn't possible without bundling Playwright (violates R8 stdlib-only).

**Explicit non-goals (Phase 1):**

- ❌ Visual pixel-diff (modality A) — deferred to v0.5
- ❌ Auto-fix re-loop with multi-iteration `WP-fix-N` mini-WPs — testbed is **terminal**; bob handles at most one user-approved recheck
- ❌ Auto-starting dev servers without explicit opt-in config (`testbed.server` block in `.vscode/settings.json` + URL allowlist + prod-env refusal)
- ❌ Cross-workspace direct invocation from @kit — must route via `kit_queue_prompt` to target-workspace @bob/@pa
- ❌ Parsing forge design doc prose for declarations (only fenced machine-readable contract blocks count; INCONCLUSIVE otherwise)
- ❌ internal-rnd adoption — this is side-loaded VS-Code-only; `cross-repo-review.md` entry is informational, not a port request
- ❌ Production-target testing — testbed is dev/staging only by config default

**Success criteria for v0.4:**
1. `@testbed` discoverable in Copilot Chat `@`-autocomplete on a fresh installer run
2. testbed-server registers in workspace `.vscode/mcp.json` alongside foundry-server + personal-os-server (3-server topology)
3. `@bob` auto-invokes `@testbed` after WPs done when any signed ledger artifact present + HMAC freshness valid
4. End-to-end smoke: forge design → bob implement → testbed verify → report at `progress/testbed-reports/<ts>.yaml` with at least one `DECLARED-AND-DELIVERED` verdict
5. R-rule compliance: R4 (combined ≤40 tools after split), R6 (no co-author lines), R8 (stdlib-only Python), R9 (persona conventions), R10 (`testbed.agent.md` ≤400 lines), R11 (`cross-repo-review.md` informational entry filed), R13 extended to three-server topology
6. 98 existing tests pass; new tests added: ~25 in `testbed-server/tests/test_testbed_server.py` + ~5 in `foundry-server/tests/test_foundry_server.py` (cascade-edge changes)

---

## Section 2 — Approach (USER-APPROVED 2026-05-23)

### Chosen: "Terminal verifier in a third MCP server"

A new persona **`@testbed`** is the only orchestrator the user/agent interacts with. It runs in a new dedicated MCP server **`testbed-server`** co-registered alongside `foundry-server` and `personal-os-server` in workspace `.vscode/mcp.json` (three-server topology). It implements three deterministic verification modalities (B / C / D). Each invocation produces ONE terminal report at `progress/testbed-reports/<UTC-ISO>.yaml` and stops — no auto-fix re-loop, no implicit recursion. Bob's only options after testbed returns are: surface to user, OR (user-approved) re-run last WP + one explicit recheck. Triggered by @bob when a workspace artifact passes HMAC freshness check; falls back to `INCONCLUSIVE` when no signed fresh artifact exists.

**Key shape decisions (user-approved):**

- Phase 1 modalities: **B + C + D only**; modality A (visual) deferred to v0.5
- Loop shape: **terminal**, single optional recheck after user approval
- Tool surface: **separate `testbed-server`** (3rd MCP server), ~6 tools
- Trigger gate: **HMAC freshness check** on ledger artifacts (uses existing `.forge/session.key` and `.sig` files); INCONCLUSIVE otherwise
- Dev-server policy: **explicit opt-in** via `testbed.server` block in `.vscode/settings.json`; URL allowlist (localhost / 127.0.0.1 / *.test); production-env refusal

### Alternatives rejected (with reasoning)

| Alt | What | Why rejected |
|---|---|---|
| **1 — Modality-isolated personas** | Split into `@testbed-ui`, `@testbed-flow`, `@testbed-script`, `@testbed-struct` | 10 personas total; allowlist matrix explodes; 80% protocol duplication; user explicitly framed as polymorphic single agent |
| **2 — Embed in @bob (no new persona)** | Verification becomes a stage of @bob's Step 4 | Conflates write/verify roles; KIT/alf can't delegate to "part of bob"; bob.agent.md (173 lines) blows past R10 cap with 4 modalities; loses direct user invocation |
| **3 — 8 tools in foundry-server (Approach C original)** | 15 → 23 tools in foundry-server | Claude challenger CRITICAL: budget collapses next iteration (Phase 2/3 wants auth-flow / perf / multi-tenant — all breach 25 cap); Codex challenger MODERATE: "expose ONE bounded tool"; coupling forces foundry-server protocol bumps for testbed evolution |
| **4 — Auto-fix re-loop with mini-WPs (Approach B's original cascade)** | @bob applies findings as `WP-fix-N`, loops with 15% diminishing-returns gate | Claude challenger CRITICAL: "scope creep with a friendly name — bob would silently fix things @forge intentionally deferred"; Codex challenger CRITICAL: "no explicit termination protocol, can retrigger indefinitely"; design authority belongs in @forge |

### Cited findings driving the chosen shape

- **Codex analyst (research)** → "Use a Router Pattern. The @testbed persona should be lightweight, responsible only for reading the artifact, identifying the modality, and utilizing internal MCP tools. Complex logic should be hidden behind MCP tool implementations, not stuffed into the agent's system prompt."
- **Gemini analyst (research)** → "Bi-Directional Contract Testing... @testbed should act as the Bi-Directional Broker. The YAML artifacts (contract-map.yaml) act as the consumer's strict requirements, and @testbed uses dynamic testing against the built app (the provider) to verify fulfillment."
- **Gemini analyst (research)** → "Strict runtime boundary validation. In Python, use `pydantic` models with `extra='ignore'` to parse the YAML." → adapted to stdlib-only: defensive minimum-subset parsing with `partial_parse_warnings` field
- **Codex challenger (CRITICAL)** → "Require an explicit `testbed.server` contract: command, cwd, env, readiness URL, timeout, teardown, side-effect warning. Default to 'server unavailable' instead of guessing." → drives the opt-in dev-server policy
- **Claude challenger (CRITICAL)** → "Require HMAC signature check against `.forge/session.key`... If sig invalid or session.key absent → INCONCLUSIVE." → drives the freshness gate

### Intentional deviations from challenger advice

- **Codex challenger said "add zero MCP tools for MVP"** — rejected. Read-side artifact access, dev-server lifecycle, and report persistence genuinely need tools; VS Code native browser tools alone can't do them. We accepted the spirit (minimal surface) with ~6 tools instead of 8
- **Claude challenger said "consider dropping to D+C only (deterministic core)"** — rejected. User explicitly chose B+C+D in the prior gate; modality B (functional UI flow replay) is the closest thing to "did the button you said you added actually do the thing" which is the original user pain point

---

## Approach agent results (captured 2026-05-23, do NOT re-spawn)

### Approach A — Persona body + modality dispatch

(Sketched ~340-line persona body for `agents/testbed.agent.md` with frontmatter declaring `model: [Claude Opus 4.7, Claude Sonnet 4.6]`, explicit tool list, `agents: [alf]` only allowlist, handoff to @alf for triage. 4 modality sections with decision tree, terminal report-schema, hard rules, anti-patterns. Frontmatter and tool list captured in head; full body sketch in agent return — to be revised by section 3 to reflect terminal-not-re-loop posture and ~6 tools instead of 8.)

**Key sketch decisions** (carry forward into Section 3):
- Persona body opens with explicit terminal posture statement: "you observe and verdict, then stop"
- `agents: [alf]` only (no `bob` in testbed's allowlist — testbed never delegates back; bob is the caller)
- Modality D (structural) ALWAYS runs (cheapest, most universal)
- Report schema is YAML at `progress/testbed-reports/<UTC-ISO-ts>.yaml`; atomic write; per-modality `evidence:` block; `summary.overall: PASS | PARTIAL | FAIL`

### Approach B — Cascade integration

(Allowlist matrix updates for all 6 existing personas + 1 new testbed. Sequence diagrams in mermaid for happy path / auto-fix re-loop / cross-workspace. Loop-termination algorithm with MAX_ITERATIONS=3, 15% diminishing-returns gate, cycle-detection on finding hashes. KIT routing: NO direct testbed invocation; must go via `kit_queue_prompt` to target-workspace bob/pa.)

**Auto-fix re-loop section: REJECTED per user decision** — replaced by terminal posture (single user-approved recheck max).

**Carry forward into Section 3:**
- Cascade allowlist matrix (foundry: +testbed; forge: +testbed; bob: +testbed; alf: +testbed; pa: +testbed; kit: unchanged; testbed: alf only)
- KIT routing via queue
- @forge handoff button conditional on UI mockup / design-skeleton presence
- @alf URL-target heuristic (rendered/interactive → testbed; static content → keep web/fetch)
- Depth concern: testbed terminal posture means `@kit → @bob → @testbed` = depth 3 (safe); no re-loop pushes deeper

### Approach C — foundry-server MCP tool surface + read-side schemas

**REJECTED per user decision** — chosen approach uses a separate `testbed-server` instead of expanding foundry-server. BUT the read-side schema strategy carries forward, just relocated to testbed-server:

**Read-side schemas (carry forward into Section 3):**
- `progress/contract-map.yaml` minimum subset: `schema: contract-map.v1` REQUIRED + `components[]` REQUIRED + `flows[]` OPTIONAL. Unknown keys ignored.
- `.design-ledger/skeletons/<screen>.yaml` minimum subset: `schema: design-skeleton.v1` + `screen` + `breakpoints[]` + `nodes[]` (id, bbox per breakpoint, styles, binds_to).
- `.wiring/latest.json` minimum subset: `schema: wiring-snapshot.v1` + `nodes[]` + `edges[]`.
- All readers version-pin to `.v1`; fail-fast → INCONCLUSIVE on unknown version with explicit error message.
- Stdlib parser only: regex line-based YAML reader (extends `SkillRegistry._parse_frontmatter` pattern); no PyYAML.

**testbed-server MCP tool surface (carry forward into Section 3) — ~6 tools:**
- `testbed_run(target_url, modalities, declaration_paths, project_root)` — long-running; returns Task handle
- `testbed_report_list(workspace, limit, since_iso)` — read recent reports
- `testbed_report_get(report_id)` — read specific report
- `testbed_contract_map_read(project_root)` — read contract-map.v1 with minimum subset
- `testbed_skeleton_read(project_root, screen)` — read design-skeleton.v1
- `testbed_wiring_read(project_root, anchors, edge_budget)` — read wiring-snapshot.v1
- (dev-server lifecycle handled INSIDE `testbed_run` rather than separate tools — fewer tools, atomic teardown guarantee)

---

## Challenger findings (captured 2026-05-23)

### Claude challenger — verdict NEEDS-REWORK, 4 CRITICAL

| # | Finding | Severity | Resolution in chosen approach |
|---|---|---|---|
| 1 | Tool budget collapses on next iteration (Phase 2/3 wants auth, perf, multi-tenant — breaches 25 cap) | CRITICAL | ✓ Split testbed-server from day one (chosen approach) |
| 2 | Dev-server auto-start = production-detonation risk | CRITICAL | ✓ Explicit opt-in config + URL allowlist + prod-env refusal |
| 3 | Auto-fix re-loop bypasses @forge (scope creep with friendly name) | CRITICAL | ✓ Terminal testbed (chosen approach); no auto-fix |
| 4 | "Any ledger artifact present" trigger fires on stale artifacts | CRITICAL | ✓ HMAC freshness check via `.forge/session.key` |
| 5 | Modality A overpromises (no PIL/numpy for pixel-diff) | MODERATE | ✓ Modality A deferred to v0.5 entirely |
| 6 | Schema version not checked → silent mis-parse when internal-rnd ships .v2 | MODERATE | ✓ Version-pin every reader, fail-fast → INCONCLUSIVE |
| 7 | Ledger-absent fallback (parse forge prose) is brittle | MODERATE | ✓ INCONCLUSIVE unless fenced machine-readable contract block |
| 8 | Persona body length will breach 400-line cap | MODERATE | ⏳ Push modality detail to `references/visual-testing-playbook.md` (Section 3 work) |

### Codex challenger (GPT-5.5) — verdict NEEDS-REWORK, 3 CRITICAL

| # | Finding | Severity | Resolution |
|---|---|---|---|
| 1 | No explicit termination protocol; auto-delegation can retrigger indefinitely | CRITICAL | ✓ Terminal testbed; HMAC-fresh gate; max-1 user-approved recheck |
| 2 | Dev-server startup side-effectful and underspecified | CRITICAL | ✓ Explicit `testbed.server` contract + allowlist + prod-refusal |
| 3 | Auto-delegation fires on stale `.design-ledger` from old runs | CRITICAL | ✓ HMAC freshness check via `.forge/session.key` |
| 4 | Contract-map schema drift assumption | MODERATE | ✓ Version-pin |
| 5 | Visual modality without PIL/numpy is DOM-geometry-only | MODERATE | ✓ Modality A deferred |
| 6 | Ledger-absent fallback brittle | MODERATE | ✓ INCONCLUSIVE unless fenced block |
| 7 | Behavioral script/CLI subprocess can be destructive | MODERATE | ⏳ Allowlist + cwd-sandbox + timeout + env-scrub (Section 5 work) |
| 8 | Tool budget concern | MODERATE | ✓ Split testbed-server |
| 9 | Allowlist depth (@kit → @testbed → @bob → @testbed = ≥4) | MODERATE | ✓ Terminal posture → max depth 3 |

### Gemini analyst (Gemini 3.1 Pro) — 8 research areas

Citations preserved in chat history (`Bi-Directional Contract Testing`, Percy/Applitools/Playwright `toHaveScreenshot`, VS Code 1.121 `screenshotPage`/`runPlaywrightCode`, Pydantic `extra='ignore'`, Playwright `webServer` config, agent-loop diminishing returns, Router Pattern for multi-modal personas, `.agent.md` length / "lost-in-the-middle"). Drives Section 6 (Testing) — recommended mocking strategy for browser tools; deterministic seed for LLM-vision (deferred to v0.5); record/replay puppeteer transcripts as JSON for unit tests.

---

## Sections to complete (next session — Section 3 onwards)

- **Section 3 — Components** — files created (persona body, testbed-server modules, reference skill, INSTALL.md updates), files modified (5 existing persona allowlists, AGENTS.md, PROJECT.md, installer, mcp.json template), line-count estimates per file
- **Section 4 — Data flow** — verdict pipeline: inputs (workspace artifacts) → modality dispatch → tool calls → evidence capture → report write → return to caller
- **Section 5 — Error handling** — INCONCLUSIVE vs INFRA-FAILED vs DELIVERED-BROKEN; dev-server crash mid-run; HMAC verify failure; schema-version mismatch; behavioral-script timeout/destructive-cmd refusal
- **Section 6 — Testing** — stdlib-unittest test classes; how to mock browser tools (`runPlaywrightCode` returns a stubbed transcript); how to test report writes (tempdir + ledger-hash fixtures); test count target ~25
- **Section 7 — Performance** — modality run-time budgets (D < 5s; B per-flow < 30s; C per-entry-point < 10s); concurrency (modalities run sequentially per component; components can run in parallel)
- **Section 8 — Open questions** — does @kit's `kit_queue_prompt` envelope need a new `kind: testbed-verify` value; do we need a new `cross-repo-review.md` Outbound entry framing testbed as informational-only; does `testbed_report_list` go through `~/.vs-code-foundry/testbed-reports/<workspace-id>/` (KIT-style cross-workspace) or stay strictly per-workspace
- **Section 9 — WP plan** — sequential WP table for @bob, each with file scope + line estimate + dependencies; target ~8-12 WPs for Phase 1

---

## Cross-references

- Cascade architecture self-review: [`docs/reviews/2026-05-23-cascade-architecture-review.md`](../reviews/2026-05-23-cascade-architecture-review.md) — independent context-frame on what gaps exist; #35-#43 backlog items may inform Section 5 (error handling) and Section 6 (testing) when testbed lands
- Related backlog tasks: #44 (this cycle continuation), #45 (testbed-server impl)
- Existing 4-server design precedent: `personal-os-server` co-registration pattern in v0.3.0 — see [`docs/plans/2026-05-18-personal-os-merge-design.md`](2026-05-18-personal-os-merge-design.md)
- internal-rnd analogous skills (informational only — vs-code-foundry side-loads with different boundaries): `visual-architect`, `visual-arbiter`, `design-drift-arbiter`, `verification-arbiter`, `component-contract-mapping`, `intent-extract`, `wiring-extract-static`, `integration-flow-testing`
