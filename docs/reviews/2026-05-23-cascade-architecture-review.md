# Architecture Review — vs-code-foundry `foundry → forge → bob → alf → pa (+kit)` cascade (as-built vs intent)

**Reviewer:** Claude Code (Opus 4.7) — Hermes-side session, full-flow read
**Targets reviewed:**
- `agents/{foundry,forge,bob,alf,pa,kit}.agent.md` (6 Copilot personas)
- `AGENTS.md` (R1–R13 + Project HARD-RULEs, 23KB)
- `PROJECT.md`, `tasks.md`, `session_control.md`
- `foundry-server/foundry_server.py` (15 surfaced MCP tools)
- `progress/contract-map.yaml` + `.sig` (HMAC-signed artifact)
- `personal-os/` subtree (KIT persona + personal-os-server)
**Review date:** 2026-05-23
**Method:** Read-as-built, compared against the cascade's stated intent and against its sibling `internal-rnd` (Claude Code original). No changes made. Evidence cited to file/line where possible. Priority scores use **this repo's alf formula** `(Impact + Exposure + Urgency) − Effort` (each 1–5); CRITICAL >15, MODERATE 8–15, MINOR <8 — NOT internal-rnd's multiplicative formula.

---

## Status: **A legible prompt-discipline cascade with no mechanical floor** — appropriate to the platform, but every guarantee is advisory

vs-code-foundry is a *deliberate fork* of internal-rnd's `forge → bob → alf → pa` cascade, rebuilt on GitHub Copilot's native primitives (`*.agent.md` custom agents, agentskills.io skills, MCP servers). It is markedly **simpler and more legible** than the original (bob is 172 lines here vs 573 there; no 9-state machine, no agent-teams), which lowers the drift surface. It is also **better on some platform axes** — real CI, rigorous Windows enterprise hardening, MCP spec conformance, a tool-count budget, and active tracking of VS Code/Copilot releases.

But the defining structural fact is this: **the entire enforcement engine is gone.** There is no `gates.py`, no `claims.py`, no `audit_spawn`, no dual-verdict, no ledger. Every "hard rule" in every persona is prose. The `progress/contract-map.yaml` + `.sig` exist as HMAC-signed artifacts but **no code reads or verifies them** — they are ceremonial. So where internal-rnd's verdict was "strong integrity, weak efficacy proof," vs-code-foundry's is "**no integrity layer at all — pure prompt discipline, plus whatever safety the IDE host provides.**" That is a defensible choice for a Copilot fork (the platform doesn't easily host mid-agent subprocess gates), but it must be named honestly because the signed contract-map currently implies a guarantee the system does not deliver.

---

## Stated intent (for reference)

Deliver a `design → build → review` cascade equivalent to internal-rnd's forge→bob→alf→pa, using only Copilot's native customization stack (custom agents, agent skills, MCP) plus two focused Python MCP servers. Triple-model design (Claude + Codex + Gemini). Stay decoupled from Claude Code (`~/.claude/` untouched; optional bridge off by default). Run on enterprise-hardened Windows.

---

## CRITICAL / keystone — structural, though the additive formula compresses the score

### V1. No enforcement engine — every hard rule is prose, nothing is mechanically gated
internal-rnd's whole thesis was "convert prose rules into subprocess gates because LLMs drift." vs-code-foundry drops that thesis entirely. `bob.agent.md` "Hard rules" (lines 147–157: NEVER mark complete if tests fail, ALWAYS run the full suite, ALWAYS report PARTIAL honestly) are unenforced prose. There is no backstop if the model ignores them. The drift that internal-rnd documented in its own #43/#44 has *zero* mechanical mitigation here. This is intrinsic to the platform choice to some degree — but it means the cascade's discipline is exactly as reliable as the model's instruction-following on a given turn, with no floor.
**Priority: 8** (I5 + E4 + U3 − Eff4) — scored MODERATE by the additive formula, but flagged as the **keystone**: it is the root cause beneath V2–V5. The formula compresses high-impact/high-effort items.

### V2. The signed contract-map is dead code — it implies a guarantee that does not exist
`progress/contract-map.yaml` + `progress/contract-map.yaml.sig` exist, HMAC-signed, documented in AGENTS.md (lines 245–248) as "rev 2, covers both servers." But a full grep of `foundry-server/`, `agents/`, and the test suite finds **no runtime read, no signature verification, no gate** consuming them. The only references are the AGENTS.md file-tree listing and bob's mention of the *Claude-side* pipeline. This is a vestigial copy of internal-rnd's pattern that was never wired in. A signed artifact that nothing verifies is worse than no artifact — it signals integrity the system doesn't enforce. **Decision needed: wire it (add a verify step bob/forge must pass) or remove it and document that vs-code-foundry is prompt-discipline-only.**
**Priority: 6** (I3 + E3 + U2 − Eff2) — MINOR by score, but the "false guarantee" makes it worth an explicit decision.

### V3. No independent verification of bob's output
In internal-rnd, `INTEGRATED → VERIFIED` requires a cold-context dual-verdict (audit_spawn + verification_arbiter). Here, **bob self-reports** COMPLETE/PARTIAL/FAILED (`bob.agent.md` Step 5), the only objective check is "run the test suite" (Step 4), and "report PARTIAL honestly" is prose (line 156). `@alf` *can* review bob's output but only runs if the user invokes it — it is not in the build path. So the design→build arc has no independent verifier; a padded "COMPLETE" is caught only if a human or a separately-invoked alf looks.
**Priority: 8** (I4 + E4 + U3 − Eff3) — MODERATE.

### V4. No efficacy telemetry — but the substrate already exists
Same gap as internal-rnd G3: no metric for bob-PARTIAL rate, Codex/Gemini false-positive rate (forge/alf both cite a "~60% FP rate" with no measurement behind it), user-override rate, or test-failure-at-completion rate. **Better positioned than internal-rnd, though** — `foundry_log_action` + `~/.vs-code-foundry/actions.jsonl` already log actions. The substrate is there; what's missing is a rollup/metric layer. Without it, the "triple-model coverage is the value-add" claim (forge HARD-RULE, line 115) is unfalsifiable.
**Priority: 8** (I4 + E4 + U3 − Eff3) — MODERATE.

---

## MODERATE

### V5. Autonomy is fully delegated to the IDE host — foundry has no backstop of its own
`bob.agent.md` (lines 118–129) cedes the permission model to VS Code 1.121's `claudeAgent.allowAutoPermissions` ("execute without prompts but with background safety checks") and warns against `allowDangerouslySkipPermissions`. But those "background safety checks" are **Copilot's, not foundry's** — and if a user flips the dangerous setting, there is nothing foundry-side to catch a destructive action. internal-rnd at least had gates as a backstop regardless of the host. Here the trust model is entirely the IDE's.
**Priority: 6** (I4 + E3 + U2 − Eff3) — MINOR/MODERATE boundary.

### V6. Fork drift from internal-rnd is structural and one-directional
AGENTS.md R2 explicitly accepts persona drift ("Drift between this repo and Claude Code's canonical bob/alf/pa is acceptable — this is a fork"). The consequence: internal-rnd's rigor *advances* (the gate system, dual-verdict, the S038 security batch #109–#113) and **none of it flows here.** `cross-repo-review.md` is a manual cross-pollination queue. Over time this fork falls progressively behind the original on rigor, by design, with only human diligence to close the gap.
**Priority: 6** (I3 + E4 + U3 − Eff4) — MINOR/MODERATE boundary.

### V7. Windows — the primary enterprise target — has the least automated coverage
CI (task #11, shipped) runs ubuntu + macos × py3.10/3.11/3.12, but **Windows is excluded** (tests use POSIX paths `/bin/cat`, `/tmp`); Windows is validated manually (#23). Yet Windows is where bugs keep surfacing: cp1252 console (#22, v0.3.2), py3.14 (v0.3.2), WinError 1314 symlink (#18), datetime.utcnow deprecation (#23). The riskiest, most-targeted platform is the only one without a CI job. Adding platform-skip decorators + a `windows-latest` job would close the highest-yield testing gap in the repo.
**Priority: 8** (I4 + E4 + U3 − Eff3) — MODERATE. Distinct from #23 (which is a one-off manual re-validation); this is about *automating* it.

---

## MINOR

### V8. No SAST / secrets gate on generated code
bob writes code with only an *optional* `foundry_codex` review (bob lines 143). No secrets scan, no SAST, no pre-commit security gate. internal-rnd has a pre-push secrets-scan + the S038 SAST batch in flight; none of that exists here. The Copilot fork ships code to user workspaces with no security floor beyond "ask Codex if you feel like it."
**Priority: 7** (I4 + E3 + U3 − Eff3) — MINOR (just under threshold).

### V9. Terminal read/write security boundary unaddressed — *relates to existing #33*
VS Code agents can now read/write any open terminal; `foundry_codex`/`foundry_gemini` subprocesses run in terminals other agents can read. Tracked as #33 but not mitigated. Cross-referenced, not re-filed.
**Priority: 6** (I3 + E3 + U2 − Eff2) — tracked under #33.

### V10. Cross-server "read-only" access is convention, not enforced
R13 says personal-os-server reads foundry state read-only via SQLite URI `mode=ro`. That's advisory — a future code path could open rw. No test asserts the read-only invariant holds across all personal-os→foundry reads.
**Priority: 5** (I3 + E2 + U2 − Eff2) — MINOR.

### V11. Version-constant drift across files (acknowledged, unfixed)
`foundry_server.py:34` VERSION and `install-foundry.py` VERSION must be hand-synced; the v0.1.2 notes literally say "pre-existing drift acknowledged." No single source of version truth. A release can ship with mismatched self-reported versions.
**Priority: 5** (I2 + E3 + U2 − Eff2) — MINOR.

### V12. `foundry_design` coordinator is still a hint, not shipped — *relates to existing #7*
forge's headline "triple-model in parallel" is prose-instructed to the LLM (forge Step 2), not orchestrated by code — the coordinator script (#7) never shipped, so the parallel dispatch depends on the model following instructions each time. Cross-referenced to #7.
**Priority: 5** (I3 + E3 + U2 − Eff3) — tracked under #7.

### V13. No rollback/checkpoint for a half-completed bob run
bob here runs sequentially in one chat with no `.bob-checkpoint.md` equivalent (internal-rnd has one). An interrupted multi-WP run loses progress state; recovery is manual `git`. Per-WP commits (bob line 78) mitigate partially but there's no resume protocol.
**Priority: 5** (I3 + E3 + U2 − Eff3) — MINOR.

---

## Ranked summary

| Rank | ID | Gap | Score | Band |
|---|---|---|---|---|
| 1 | V1 | No enforcement engine — all hard rules are prose (keystone) | 8* | CRITICAL-structural |
| 2 | V3 | No independent verification of bob's output | 8 | MODERATE |
| 2 | V4 | No efficacy telemetry (substrate exists in actions.jsonl) | 8 | MODERATE |
| 2 | V7 | Windows excluded from CI (riskiest platform, least coverage) | 8 | MODERATE |
| 5 | V8 | No SAST/secrets gate on generated code | 7 | MINOR |
| 6 | V2 | Signed contract-map is dead code (false guarantee) | 6 | CRITICAL-structural |
| 6 | V5 | Autonomy fully delegated to IDE; no foundry backstop | 6 | MINOR/MOD |
| 6 | V6 | Fork drift from internal-rnd is structural, one-directional | 6 | MINOR/MOD |
| 6 | V9 | Terminal read/write security boundary — **dup of #33** | 6 | tracked |
| 10 | V10 | Cross-server read-only is convention, not enforced | 5 | MINOR |
| 10 | V11 | Version-constant drift across files | 5 | MINOR |
| 10 | V12 | forge_design coordinator unshipped — **dup of #7** | 5 | tracked |
| 10 | V13 | No rollback/checkpoint for half-completed bob run | 5 | MINOR |

\* V1's score (8) understates its importance — the additive formula compresses high-impact/high-effort items. It is the keystone beneath V2–V5.

## The throughline (and how it differs from internal-rnd)

| Axis | internal-rnd | vs-code-foundry |
|---|---|---|
| Integrity floor | Strong (HMAC, gates, dual-verdict, ledger) | **None** — prose only |
| Efficacy proof | Missing (no telemetry) | Missing — but `actions.jsonl` substrate exists |
| Complexity / drift surface | High (bob 573 lines, 9-state machine) | **Low** (bob 172 lines, sequential) — a genuine advantage |
| Platform maturity | Single-host, untested elsewhere | **Better** — CI, Windows hardening, MCP conformance |
| Trust model | Self-contained gates | Delegated to IDE host |

vs-code-foundry traded internal-rnd's heavy deterministic floor for legibility and native IDE integration. That trade is reasonable, but it leaves the cascade's correctness resting entirely on prompt discipline + the IDE's safety checks. The two highest-leverage moves are: **(a) decide the contract-map's fate (V2) — wire a real verify step or delete the ceremonial artifact**, and **(b) build the telemetry rollup (V4) on the actions.jsonl substrate you already have**, so the "triple-model is worth it" and "60% FP rate" claims become measurable. Everything else is incremental.

## Recommended sequencing

1. **V2 decision first** — it's cheap and removes a false guarantee. If you wire it, V1 partially closes (you'd have one real gate).
2. **V4 telemetry** — substrate exists; highest ROI for making every other claim measurable.
3. **V7 Windows CI** — highest-yield testing gap; the riskiest platform is uncovered.
4. **V3 + V8** — add an independent verification pass and a security floor to the build path.
5. **V1/V5/V6** — the structural trade-offs; revisit once V2/V4 clarify how much mechanical floor this fork actually wants.

---

*Filed into `tasks.md` as tasks #35–#43 (V9 → existing #33, V12 → existing #7, cross-referenced not re-filed). This review is read-only analysis; no flow files were modified. Companion review for the sibling repo: `internal-rnd-mirror/internal-rnd docs/reviews/2026-05-23-orchestration-flow-architecture-review.md`.*
