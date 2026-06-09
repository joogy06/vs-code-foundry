---
schema_version: 1
contract_map_hash: 3b228575dff53c42ebe59e8d9ec09f3127735b30f43c3442448f298c6b29f3a3
contract_map_revision: 4
forge_session_id: 9f05f902-9bf5-4a51-aacc-789260e1ed17
frozen_at: 2026-06-08T12:00:00Z
writer: bob
consumed_request_ids: [e0b20fe0-92cd-4ae9-a1d7-0616b3600998, fcde23e4-1ad0-47d2-8b6b-43a9b2ac6fbd, abf15b1a-8653-4412-b56e-cab1daf7d569, 4cd66d34-393d-4214-8707-cae7a2199a4a, a15427e1-955b-455f-af27-a64aa53a77bf, 06f688b1-743a-4a37-9be3-bd9f650e75af, eca052cf-6d56-4bd2-8784-9a9e064c974c, d67b6be8-ac7e-4054-abcb-b6d1c5a80fd9, 4ad92520-188f-469e-ad32-ad447aae8171, 90736bfa-d856-427d-abf4-27d060281bf0, f634b0a9-0e21-4025-93b3-10ad4ea26f0c, fd265803-0f50-4fe1-a61d-3046da1e8125, 840215d4-6206-4a73-9b26-895ed16987ca, bcda67da-fc76-4300-9b4c-74a184683a15, b210bb39-6357-4dd7-8a21-e44198b23ca0, 51f42a26-9484-4d53-a6e2-f2061c2c25e1, 09cc09e2-9ec8-4c75-9a73-3947e6eb190d, 535f09ad-401b-4497-a3b6-086dd8bbea52, a68e493c-a733-4aa0-a0a1-c592b35b28a6, 173ac3e8-cf3a-43e0-b8dc-9c273d473c93, b38f3c4b-4aec-4d84-a7a8-aad8bf25fd22, 79673bac-fed2-43cf-b64a-031df26911df, ca43c0b3-66cb-4921-a471-627352e3b6b5, a35019f2-624b-437f-a6ca-15232ab6e214]
drift_canary: "ALDEBARAN-7"
pause_epoch: 0
last_rules_reread: 2026-06-08T12:00:00Z
skill_checksums:
  gates.py: ae525f3c280ddc22
  claims.py: aaefd86b94957b14
---

# Integration Ledger — vs-code-foundry rev 4 (v0.5 dynamic perspective dispatch)

One-time INITIALIZATION written by bob (Step 1.5). Supersedes the rev-3 (v0.4.0)
ledger, which reached its correct terminal state (all components UNIT_TESTED).
All subsequent stage changes go exclusively through
`claims.apply_request_idempotent` (B6 — the sole transition-event writer).
Projection rows are component-keyed (owner_wp is shared across many components;
the engine resolves a transition by wp-cell then component, so component-keying
is internally consistent — same convention as rev 3).

Rev-4 scope (per the contract map): NEW model-roster, persona-proposer,
persona-steelman; UPDATED foundry-capabilities-tool, persona-challenger,
persona-analyst, foundry-server, installer-foundry, and the four coordinators
(foundry/forge/bob/alf). Pre-existing rev-3 components that this cycle does NOT
touch are carried as PLANNED rows for projection-completeness only; they keep
their real terminal state in git history and are not re-transitioned here.

## Projection

| WP | component | stage | generation | deps |
|----|-----------|-------|------------|------|
| persona-alf | persona-alf | UNIT_TESTED | 0 | persona-challenger, persona-analyst, persona-proposer, persona-steelman |
| persona-bob | persona-bob | UNIT_TESTED | 0 | persona-alf, foundry-server, persona-challenger, persona-analyst, persona-proposer, persona-steelman |
| persona-forge | persona-forge | UNIT_TESTED | 0 | persona-bob, persona-alf, foundry-server, persona-challenger, persona-analyst, persona-proposer, persona-steelman |
| persona-foundry | persona-foundry | UNIT_TESTED | 0 | persona-forge, persona-bob, persona-alf, persona-kit, persona-challenger, persona-analyst, persona-proposer, persona-steelman |
| persona-kit | persona-kit | PLANNED | 0 | personal-os-server, foundry-server |
| persona-pa | persona-pa | PLANNED | 0 | foundry-server |
| foundry-server | foundry-server | UNIT_TESTED | 0 | foundry-skill-registry, foundry-job-manager, foundry-capabilities-tool, foundry-env-scanner |
| foundry-skill-registry | foundry-skill-registry | PLANNED | 0 | — |
| foundry-job-manager | foundry-job-manager | PLANNED | 0 | — |
| personal-os-server | personal-os-server | PLANNED | 0 | personal-os-db, personal-os-events, personal-os-state, personal-os-brief, personal-os-tools, foundry-server |
| personal-os-db | personal-os-db | PLANNED | 0 | — |
| personal-os-events | personal-os-events | PLANNED | 0 | — |
| personal-os-state | personal-os-state | PLANNED | 0 | — |
| personal-os-brief | personal-os-brief | PLANNED | 0 | personal-os-db, personal-os-state |
| personal-os-tools | personal-os-tools | PLANNED | 0 | personal-os-db, personal-os-events, personal-os-state, personal-os-brief |
| installer-foundry | installer-foundry | UNIT_TESTED | 0 | foundry-server, personal-os-server, workspace-verifier, foundry-env-scanner, model-roster |
| workspace-verifier | workspace-verifier | PLANNED | 0 | — |
| foundry-env-scanner | foundry-env-scanner | PLANNED | 0 | — |
| foundry-capabilities-tool | foundry-capabilities-tool | UNIT_TESTED | 0 | foundry-env-scanner, model-roster |
| refresh-capabilities-script | refresh-capabilities-script | PLANNED | 0 | foundry-env-scanner |
| persona-challenger | persona-challenger | UNIT_TESTED | 0 | — |
| persona-analyst | persona-analyst | UNIT_TESTED | 0 | — |
| model-roster | model-roster | UNIT_TESTED | 0 | — |
| persona-proposer | persona-proposer | UNIT_TESTED | 0 | — |
| persona-steelman | persona-steelman | UNIT_TESTED | 0 | — |


## Transition log

| # | WP | component | from -> to | generation | evidence |
|---|----|-----------|-----------|------------|----------|
| 1 | foundry-server | foundry-server | PLANNED -> SCAFFOLDED | 0 | WP-0 config deep-merge: deep_merge() helper added + load_config uses it (replaces shallow dict.update at :98); test scaffolding TestConfigDeepMerge present (stdlib unittest, R7/R8) |
| 2 | foundry-server | foundry-server | SCAFFOLDED -> UNIT_TESTED | 0 | bob-direct unittest (trusted runner, CB3): TestConfigDeepMerge 6 tests OK; full foundry-server suite 99 OK; bundle .ledger/evidence/foundry-server/unit-test-bundle.json |
| 3 | installer-foundry | installer-foundry | PLANNED -> SCAFFOLDED | 0 | WP-0 installer config-preserve: write_config deep-merges defaults UNDER existing config.json (stops unconditional clobber at :587); _deep_merge helper added; TestConfigDeepMerge installer cases present |
| 4 | installer-foundry | installer-foundry | SCAFFOLDED -> UNIT_TESTED | 0 | bob-direct unittest + reinstall smoke (trusted runner, CB3): installer preserve cases OK; reinstall retained hand-edited model_roster + max_concurrent_jobs=99 + bridge; foundry-server suite 99 OK |
| 5 | model-roster | model-roster | PLANNED -> SCAFFOLDED | 0 | WP-1 NEW foundry-server/roster.py: DEFAULT_ROSTER, ROSTER_SCHEMA_VERSION, POLICY_SCHEMA_VERSION, read_roster (deep-merge, corrupt-safe, R14 secret-strip), resolve_perspectives (complexity matrix, vendor-expansion, deterministic truncation, lead-self flag); TestRoster (22) present (stdlib unittest) |
| 6 | model-roster | model-roster | SCAFFOLDED -> UNIT_TESTED | 0 | bob-direct unittest (trusted runner, CB3): TestRoster 22 tests OK; full foundry-server suite 121 OK; matrix trivial→0/simple→1/medium→2/complex→4 verified; bundle .ledger/evidence/model-roster/unit-test-bundle.json |
| 7 | foundry-capabilities-tool | foundry-capabilities-tool | PLANNED → SCAFFOLDED | 0 | WP-2 foundry_capabilities gains perspective_policy SIBLING key (roster.resolve_perspectives over live_probes + read_roster); recommended_routing FROZEN byte-identical; optional complexity arg in inputSchema; readOnlyHint preserved; NO new tool (R4); TestPerspectivePolicy (8) present |
| 8 | foundry-capabilities-tool | foundry-capabilities-tool | SCAFFOLDED → UNIT_TESTED | 0 | bob-direct unittest (trusted runner, CB3): TestPerspectivePolicy 8 OK + TestCapabilitiesTool 7 OK; recommended_routing 2-key frozen-contract regression guard GREEN; visible tool count still 16; full foundry-server suite 130 OK |
| 9 | persona-proposer | persona-proposer | PLANNED → SCAFFOLDED | 0 | WP-3 NEW agents/proposer.agent.md: find-options stance worker, model-agnostic, cross-vendor fallback array (anthropic+openai), user-invocable:false, served_by trailer, angle line (static-tripwire-validated component) |
| 10 | persona-proposer | persona-proposer | SCAFFOLDED → UNIT_TESTED | 0 | bob-direct static check PASS: frontmatter parses; user-invocable:false; model spans 2 distinct vendors (anthropic+openai); served_by= present; angle 'find options'; returns 2-4 options |
| 11 | persona-steelman | persona-steelman | PLANNED → SCAFFOLDED | 0 | WP-3 NEW agents/steelman.agent.md: defend-leading-option stance worker, model-agnostic, cross-vendor fallback array (anthropic+google), user-invocable:false, served_by trailer, angle line (static-tripwire-validated component) |
| 12 | persona-steelman | persona-steelman | SCAFFOLDED → UNIT_TESTED | 0 | bob-direct static check PASS: frontmatter parses; user-invocable:false; model spans 2 distinct vendors (anthropic+google); served_by= present; angle 'defend leading option'; strongest case + 2 failure conditions |
| 13 | persona-challenger | persona-challenger | PLANNED → SCAFFOLDED | 0 | WP-3 re-cast agents/challenger.agent.md model-agnostic: cross-vendor fallback array now spans openai+google (was openai-only — Codex C3 fix), served_by= trailer added, angle 'find failure modes', explicit-dispatch note; E8 caveat retained |
| 14 | persona-challenger | persona-challenger | SCAFFOLDED → UNIT_TESTED | 0 | bob-direct static check PASS: user-invocable:false; model spans 2 distinct vendors (openai+google); served_by= present; (copilot) catalog form; E8 label retained; existing TestPersonaTripwires 6 OK |
| 15 | persona-analyst | persona-analyst | PLANNED → SCAFFOLDED | 0 | WP-3 re-cast agents/analyst.agent.md model-agnostic: cross-vendor fallback array now spans google+anthropic (was google-only — Codex C3 fix), served_by= trailer added, angle 'map trade-offs', explicit-dispatch note; E8 caveat retained |
| 16 | persona-analyst | persona-analyst | SCAFFOLDED → UNIT_TESTED | 0 | bob-direct static check PASS: user-invocable:false; model spans 2 distinct vendors (google+anthropic); served_by= present; (copilot) catalog form; E8 label retained; existing TestPersonaTripwires 6 OK |
| 17 | persona-foundry | persona-foundry | PLANNED → SCAFFOLDED | 0 | WP-6 agents/foundry.agent.md: NEW '## Perspective dispatch' section added BESIDE retained '## Capability routing' + '## Capability floor (Tier 0)' (not renamed); reads perspective_policy -> runSubagent per tuple with explicit model=; 3-fact diversity honesty + two-gate synthesis (null-hypothesis + burden-of-falsification); fan-out caps cited; lead-self independent:false; baked default plan (E6 server-down floor) (static-tripwire-validated component) |
| 18 | persona-foundry | persona-foundry | SCAFFOLDED → UNIT_TESTED | 0 | bob-direct static check PASS: ## Perspective dispatch present; perspective_policy referenced; 'model: p.model' forwarded into runSubagent (not hardcoded single model); max_parallel cap cited; independent:false present; baked default plan present; null-hypothesis + burden-of-falsification present; retained Capability routing/floor headings; existing TestPersonaTripwires 6 OK |
| 19 | persona-forge | persona-forge | PLANNED → SCAFFOLDED | 0 | WP-6 agents/forge.agent.md: NEW '## Perspective dispatch' section added BESIDE retained '## Capability routing' + '## Capability floor (Tier 0)' (not renamed); reads perspective_policy -> runSubagent per tuple with explicit model=; 3-fact diversity honesty + two-gate synthesis (null-hypothesis + burden-of-falsification); fan-out caps cited; lead-self independent:false; baked default plan (E6 server-down floor) (static-tripwire-validated component) |
| 20 | persona-forge | persona-forge | SCAFFOLDED → UNIT_TESTED | 0 | bob-direct static check PASS: ## Perspective dispatch present; perspective_policy referenced; 'model: p.model' forwarded into runSubagent (not hardcoded single model); max_parallel cap cited; independent:false present; baked default plan present; null-hypothesis + burden-of-falsification present; retained Capability routing/floor headings; existing TestPersonaTripwires 6 OK |
| 21 | persona-bob | persona-bob | PLANNED → SCAFFOLDED | 0 | WP-6 agents/bob.agent.md: NEW '## Perspective dispatch' section added BESIDE retained '## Capability routing' + '## Capability floor (Tier 0)' (not renamed); reads perspective_policy -> runSubagent per tuple with explicit model=; 3-fact diversity honesty + two-gate synthesis (null-hypothesis + burden-of-falsification); fan-out caps cited; lead-self independent:false; baked default plan (E6 server-down floor) (static-tripwire-validated component) |
| 22 | persona-bob | persona-bob | SCAFFOLDED → UNIT_TESTED | 0 | bob-direct static check PASS: ## Perspective dispatch present; perspective_policy referenced; 'model: p.model' forwarded into runSubagent (not hardcoded single model); max_parallel cap cited; independent:false present; baked default plan present; null-hypothesis + burden-of-falsification present; retained Capability routing/floor headings; existing TestPersonaTripwires 6 OK |
| 23 | persona-alf | persona-alf | PLANNED → SCAFFOLDED | 0 | WP-6 agents/alf.agent.md: NEW '## Perspective dispatch' section added BESIDE retained '## Capability routing' + '## Capability floor (Tier 0)' (not renamed); reads perspective_policy -> runSubagent per tuple with explicit model=; 3-fact diversity honesty + two-gate synthesis (null-hypothesis + burden-of-falsification); fan-out caps cited; lead-self independent:false; baked default plan (E6 server-down floor) (static-tripwire-validated component) |
| 24 | persona-alf | persona-alf | SCAFFOLDED → UNIT_TESTED | 0 | bob-direct static check PASS: ## Perspective dispatch present; perspective_policy referenced; 'model: p.model' forwarded into runSubagent (not hardcoded single model); max_parallel cap cited; independent:false present; baked default plan present; null-hypothesis + burden-of-falsification present; retained Capability routing/floor headings; existing TestPersonaTripwires 6 OK |
