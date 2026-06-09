---
schema_version: 1
contract_map_hash: f0231d8f0919d00ac8d0bc79b2cced6736e08c3a0b305bd7888a8105b0ac14d9
contract_map_revision: 1
forge_session_id: 1f114f24-5740-43ac-8531-4dda4bf02c35
frozen_at: 2026-05-12T01:00:00Z
writer: bob
consumed_request_ids: []
drift_canary: "ALDEBARAN-7"
pause_epoch: 0
projection:
  personal-os-server: {stage: INTEGRATED, generation: 1}
  kit-db:             {stage: INTEGRATED, generation: 1}
  events-log:         {stage: INTEGRATED, generation: 1}
  session-state:      {stage: INTEGRATED, generation: 1}
  morning-brief:      {stage: INTEGRATED, generation: 1}
  tool-tasks:         {stage: INTEGRATED, generation: 1}
  tool-status:        {stage: INTEGRATED, generation: 1}
  tool-bootstrap:     {stage: INTEGRATED, generation: 1}
  tool-outbox:        {stage: INTEGRATED, generation: 1}
  tool-inbox:         {stage: INTEGRATED, generation: 1}
  tool-prefs:         {stage: INTEGRATED, generation: 1}
  tool-registry:      {stage: INTEGRATED, generation: 1}
  workspace-templates: {stage: INTEGRATED, generation: 1}
  installer:          {stage: INTEGRATED, generation: 1}
  smoke-runner:       {stage: INTEGRATED, generation: 1}
last_rules_reread: 2026-05-12T01:00:00Z
---

# Integration ledger — vs-code-personal-os / KIT v0.1

Bob is the sole writer (CB4). Skills emit transition requests to
`.ledger/requests/<uuid>.request.yaml`; bob consumes them.

## Stage transitions

### 2026-05-12T07:10:00Z — direct execution batch (spawn prompt "skip S029")

All 15 components advanced from PLANNED → INTEGRATED in a single bob
direct-execution batch. The spawn prompt explicitly waived the S029
scope-pause cycle ("greenfield workspace with no prior contract") and
agent-teams sub-delegation was not used.

| Component | Stage transition | Evidence |
|---|---|---|
| personal-os-server | PLANNED → INTEGRATED | 14 tools listed via `tools/list`; smoke `initialize`+`shutdown` PASS |
| kit-db | PLANNED → INTEGRATED | 3 unittest cases PASS — schema, PRAGMAs (WAL/user_version=1/busy_timeout=5000), 30-thread write-lock |
| events-log | PLANNED → INTEGRATED | 3 unittest cases PASS — append, unknown-action rejection, truncated-line tail tolerance |
| session-state | PLANNED → INTEGRATED | 4 unittest cases PASS — atomic write/read, scratchpad, resume-window logic |
| morning-brief | PLANNED → INTEGRATED | 3 unittest cases PASS — empty state, resume section, on-disk == returned-md parity |
| tool-tasks | PLANNED → INTEGRATED | 4 unittest cases PASS — create/update/list-filter/not-found |
| tool-status | PLANNED → INTEGRATED | 3 unittest cases PASS — render, refresh-writes-file, health |
| tool-bootstrap | PLANNED → INTEGRATED | 2 unittest cases PASS — fresh scaffold, refuse non-empty |
| tool-outbox | PLANNED → INTEGRATED | 3 unittest cases PASS — queue write, bad ws-id reject, expired filter |
| tool-inbox | PLANNED → INTEGRATED | 2 unittest cases PASS — list, resolve+archive+reply |
| tool-prefs | PLANNED → INTEGRATED | 2 unittest cases PASS — first-write bootstrap, append+upsert |
| tool-registry | PLANNED → INTEGRATED | 5 unittest cases PASS — register idempotent, bad-id reject, persona enum filename/control-chars rejection, resume |
| workspace-templates | PLANNED → INTEGRATED | 3 unittest cases PASS — mcp.json uses placeholder, all bundle files exist, .github/agents/kit.agent.md is verbatim copy |
| installer | PLANNED → INTEGRATED | unittest: idempotent re-run; live: install + verify PASS; absolute python path validated; --skip-smoke=false PASS |
| smoke-runner | PLANNED → INTEGRATED | end-to-end run: 14 tools PASS in 0.16s; clean shutdown exit=0 |

Gates run during this batch:

- `G1` (with ledger binding) — PASS
- `G2` (schema validation on contract-map.yaml) — PASS
- `G_CONTRACT_SCOPE` (WP-13 / integrated_to_verified) — PASS (critical=0, advisory=30; advisory items are test fixtures and template files inside the existing component directories, not novel scope)

Dual-verdict gating (audit_spawn + verification_arbiter, required for
INTEGRATED → VERIFIED) was NOT run for this batch — direct execution
without agent-teams. INTEGRATED is the high-water mark.
