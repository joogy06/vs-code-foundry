# 2026-05-18 — vs-code-personal-os merge into vs-code-foundry (v0.3.0)

**Status**: Approved — ready for bob
**Type**: Cross-layer architecture merge (COMPLEX)
**Tag target**: `v0.3.0` (single tag, no rc cycle)
**Branch**: `feature/v0.3.0-personal-os-merge` (PR → main merge-commit pattern, same as v0.2.0)
**Estimated effort**: ~11 hours focused (~1.5 days with breaks + WP-14 smoke surfacing edge cases)
**Forge session**: 2026-05-18 (Opus 4.7, 1M context)
**Design exploration team**: Claude approach agent + Codex challenger (v0.130) + Gemini 3.1 Pro analyst (all parallel)

---

## 1. Executive summary

vs-code-personal-os (sibling private repo, v0.1 KIT shipped 2026-05-12) is merged INTO vs-code-foundry as the `personal-os/` subsystem. Personal-os becomes the universal-altitude command desk (the `@kit` persona); foundry remains the coding cascade (foundry/forge/bob/alf/pa). User picks the entry point per task — `@kit` for cross-workspace life management, `@foundry` for coding.

Four locked architectural decisions (user-approved 2026-05-18 in this forge session):

1. **Two MCP servers, co-registered** — `foundry-server` + `personal-os-server` both run as stdio MCP servers in workspace `.vscode/mcp.json`. Each owns its tool namespace (`foundry_*` vs `kit_*`). VS Code Copilot auto-namespaces by server-key.
2. **Unified state under `~/.vs-code-foundry/`** — personal-os state moves from `~/.vs-code-personal-os/` → `~/.vs-code-foundry/personal-os/`. Clean-room install — installer fails fast on legacy dir; no auto-migration.
3. **6 personas in foundry's `agents/`** — `kit.agent.md` hoisted alongside foundry/forge/bob/alf/pa. KIT delegates DOWN to the foundry cascade; foundry's cascade does not call up.
4. **`git subtree add` to preserve full personal-os history** — no `--squash`. All 6 personal-os commits land in foundry's log with second-parent ancestry. Original `joogy06/vs-code-personal-os` archived (with tombstone period) post-merge.

Three additional decisions locked in this forge session:

5. **Tag strategy**: straight to `v0.3.0` — no rc cycle. PR → merge-commit → tag → release.
6. **Contract map**: generate fresh foundry-wide **rev 2** covering both servers + all 6 personas, using the `component-contract-mapping` skill. Rev 1 (personal-os v0.1) preserved unchanged at `personal-os/progress/`. Rev 2 lives at root `progress/`.
7. **Refinements folded in**: all 7 (4 Codex must-fixes + 3 Gemini best-practice items).

---

## 2. Final merged repo layout

```
vs-code-foundry/                                ← root unchanged
├── README.md                                   ← amended ("v0.3.0: now also ships KIT")
├── INSTALL.md                                  ← amended (new --with-personal-os, fail-fast on legacy dir)
├── PROJECT.md                                  ← amended (new "Personal-os subsystem" section)
├── AGENTS.md                                   ← amended (R1-R13)
├── CLAUDE.md -> AGENTS.md                      ← unchanged symlink
├── CHANGELOG.md                                ← amended (v0.3.0 entry)
├── history.md                                  ← amended (2026-05-18 entry on top)
├── tasks.md                                    ← amended (new "Personal-os roadmap" section)
├── session_control.md                          ← amended (v0.3.0 cycle row)
├── index.md                                    ← amended (links kit-functional-spec, contract-maps)
├── cross-repo-review.md                        ← amended (internal-rnd + archived personal-os)
├── remote_claude.md                            ← amended (T004 thread; personal-os T001-T003 folded in)
├── LICENSE                                     ← unchanged (both MIT)
├── .gitattributes                              ← unchanged (identical between repos)
├── .gitignore                                  ← amended (union with personal-os's)
├── agents/                                     ← 6 personas now
│   ├── foundry.agent.md                        ← amended (add @kit to agents: allowlist)
│   ├── forge.agent.md                          ← amended (add @kit to agents: allowlist)
│   ├── bob.agent.md                            ← unchanged (does NOT call @kit)
│   ├── alf.agent.md                            ← unchanged (does NOT call @kit)
│   ├── pa.agent.md                             ← amended (note: PA does not subsume KIT)
│   └── kit.agent.md                            ← HOISTED from personal-os/agents/; HARD-RULE #1 rewritten
├── progress/                                   ← HOISTED + EXTENDED — foundry-wide contract map rev 2
│   ├── contract-map.yaml                       ← NEW rev 2 (covers both servers, 6 personas)
│   └── contract-map.yaml.sig                   ← HMAC sig for rev 2 (signed by foundry session.key)
├── .forge/                                     ← HOISTED — session material (single source of truth)
│   ├── session-id                              ← retained from personal-os (UUID)
│   └── session.key                             ← chmod 0600 preserved
├── installer/
│   ├── install-foundry.{cmd,ps1,py,sh}         ← amended (--with-personal-os flag, fail-fast on legacy)
│   ├── verify-foundry-setup.{cmd,ps1,sh}       ← amended (12 G-checks, verifies BOTH servers)
│   └── install-personal-os.py                  ← NEW thin shim (10 lines, delegates to install-foundry.py)
├── foundry-server/                             ← unchanged at the file level
│   ├── foundry_server.py                       ← VERSION bumped to "0.3.0"
│   └── tests/test_foundry_server.py            ← 30 → 33 tests (+3 for two-server mcp.json validation)
├── personal-os/                                ← subtree-merged from vs-code-personal-os main
│   ├── README.md                               ← preserved verbatim (subsystem README)
│   ├── HANDOVER.md                             ← preserved (historical context)
│   ├── PROJECT.md                              ← preserved (note: superseded by root PROJECT.md)
│   ├── AGENTS.md                               ← preserved (note: superseded by root R1-R13)
│   ├── history.md                              ← preserved (personal-os v0.0 → v0.1 history)
│   ├── tasks.md                                ← preserved (Phase 2-5 roadmap; root links here)
│   ├── session_control.md                      ← preserved (historical)
│   ├── index.md                                ← preserved (historical)
│   ├── cross-repo-review.md                    ← preserved (root is canonical going fwd)
│   ├── remote_claude.md                        ← preserved (root is canonical; T001-T003 folded in)
│   ├── LICENSE                                 ← preserved (same MIT)
│   ├── personal-os-server/                     ← Python MCP server (untouched at source level)
│   │   ├── personal_os_server.py               ← code-only refactor (§9.2 state-dir default)
│   │   ├── db.py, events.py, state.py, brief.py, smoke_runner.py
│   │   ├── tools/                              ← {tasks,status,bootstrap,outbox,inbox,prefs,registry}.py
│   │   │   ├── registry.py                     ← code-only refactor (§9.1 persona-zoo single-dir)
│   │   │   ├── status.py                       ← code-only refactor (§9.3 FOUNDRY_HOME env)
│   │   │   └── ...
│   │   └── tests/test_personal_os_server.py    ← 42 tests + 1 new env-override test = 43
│   ├── installer/
│   │   ├── install-personal-os.py              ← preserved verbatim (legacy standalone path)
│   │   └── verify-personal-os-setup.py         ← preserved verbatim
│   ├── templates/                              ← preserved (legacy workspace assets)
│   ├── docs/
│   │   ├── kit-functional-spec.md              ← authoritative v0.1 KIT contract (linked from root index)
│   │   ├── kit-deliberation-2026-05-12.md      ← cross-CLI ratification record
│   │   ├── design.md, conventions.md, CONTRIBUTING.md
│   ├── progress/
│   │   ├── contract-map.yaml                   ← v0.1 KIT contract rev 1 (preserved unchanged)
│   │   └── contract-map.yaml.sig               ← original HMAC sig (still valid for rev 1)
│   └── .wiki/                                  ← personal-os's local markdown wiki stub
├── skills/vs-code-copilot-foundry/             ← unchanged
├── templates/
│   ├── AGENTS.md                               ← amended (mentions KIT + personal-os)
│   ├── .vscode/
│   │   └── mcp.json                            ← REWRITTEN — registers BOTH servers (R5-compliant)
│   ├── .github/
│   │   ├── copilot-instructions.md             ← amended (adds @kit to persona list)
│   │   ├── agents/README.md                    ← amended (adds @kit row)
│   │   └── skills/README.md                    ← unchanged
└── docs/
    ├── design.md, spec-review.md               ← unchanged
    ├── architecture.md                         ← amended (new Personal-os Subsystem section)
    ├── conventions.md                          ← amended (note re personal-os/docs/conventions.md legacy)
    ├── CONTRIBUTING.md                         ← amended (running 73 tests across both servers)
    ├── models.md                               ← committed pre-merge (untracked since 2026-05-11)
    └── plans/2026-05-18-personal-os-merge-design.md  ← this doc
```

**Hoisted to root (4 items + tombstone fold-ins):**

| Source path (in personal-os subtree) | Target path (root) | Notes |
|---|---|---|
| `personal-os/agents/kit.agent.md` | `agents/kit.agent.md` | Single persona dir |
| `personal-os/progress/` | STAYS NESTED (rev 1 historical); root `progress/` created fresh in WP-16 with rev 2 | Two contract maps coexist; only rev 2 is active |
| `personal-os/.forge/` | STAYS NESTED (rev 1 session material); root `.forge/` generated fresh in WP-01b | Session material NOT consolidated — clean break for rev 2 signing |
| `personal-os/remote_claude.md` threads T001-T003 | appended to root `remote_claude.md` | Single thread log |

---

## 3. R-rule reconciliation table (R1 → R13)

Source: foundry R1-R11 (foundry's AGENTS.md), personal-os R1-R12 (personal-os's AGENTS.md).

| Final # | Title | Source(s) | Disposition |
|---|---|---|---|
| **R1** | Windows installer hardening | foundry R1 ≡ personal-os R1 | KEEP foundry's verbatim (identical). |
| **R2** | Foundry-server NEVER touches `~/.claude/` | foundry R2 | KEEP foundry's. Personal-os has no equivalent. |
| **R3** | MCP spec conformance | foundry R3 ≡ personal-os R3 | KEEP foundry's verbatim. Add one line: "applies to both foundry-server AND personal-os-server." |
| **R4** | Tool count budget | foundry R4 (≤25 foundry tools) + personal-os R4 (≤15 personal-os tools, ≤30 combined) | MERGE. New text: "Foundry-server ≤ 25, personal-os-server ≤ 15, combined ≤ 40 (leaves comfortable headroom under VS Copilot's 128 cap)." |
| **R5** | Cross-platform Python in mcp.json | foundry R5 ≡ personal-os R5 | KEEP foundry's verbatim. Applies to BOTH server entries in the merged template. |
| **R6** | Commit conventions | foundry R6 ≡ personal-os R6 | KEEP foundry's verbatim. |
| **R7** | Tests must pass | foundry R7 (30) + personal-os R7 (42) | MERGE: "73 tests total — 33 in foundry-server/tests/ + 43 in personal-os/personal-os-server/tests/. Run both before any commit that touches either server or installer." (Counts include the new tests WP-04/WP-09 add.) |
| **R8** | Python conventions | foundry R8 ≡ personal-os R8 | KEEP foundry's verbatim. |
| **R9** | Persona body conventions | foundry R9 ≡ personal-os R9 | KEEP foundry's verbatim. Add bullet: "`@kit` lives in `agents/kit.agent.md` alongside the other five; persona-zoo enumerator reads this single dir (R13)." |
| **R10** | Documentation | foundry R10 ≡ personal-os R10 | KEEP foundry's verbatim. |
| **R11** | Cross-repo review (siblings) | foundry R11 + personal-os R12 | MERGE. New text: "External siblings: internal-rnd (active, private), vs-code-personal-os (archived 2026-05-18 — merged here). Cross-pollination tracked in `cross-repo-review.md` at the root." |
| **R12** | Anti-over-engineering *(personal-os subsystem only)* | personal-os R11 | RENUMBER + SCOPE. New text: "Inside the `personal-os/` subsystem, the user has explicitly asked for the simple version. The out-of-scope list (background daemons, schtasks, cron, file watchers, WebSockets, CRDTs) applies to personal-os-server and its installer. The rest of foundry is not bound by this rule." |
| **R13** | NEW — Two-server topology + state isolation | personal-os R2 (refactored) | NEW. Defines: (a) two MCP servers, each with namespaced tools; (b) personal-os state lives at `~/.vs-code-foundry/personal-os/`; (c) personal-os-server MAY read foundry's `tasks.db` URI `mode=ro` + `status/*.json` but MUST NOT write foundry-server's state files; (d) personal-os-server IS allowed to write to its own subtree at `~/.vs-code-foundry/personal-os/`; (e) foundry-server does not read personal-os state in v0.3.0; (f) `PERSONAL_OS_HOME` env override still respected; default = `${FOUNDRY_HOME:-~/.vs-code-foundry}/personal-os/`. |

**Net rule count**: 11 → 13. **Renumbered**: personal-os R11 → R12; personal-os R12 absorbed into R11. **No rules dropped**.

---

## 4. Persona reconciliation

### 4.1 `agents/kit.agent.md` — what changes (hoisted + 4 edits)

Hoisted verbatim from `personal-os/agents/kit.agent.md` then edited:

1. **HARD-RULE #1 rewrite** (currently line 76): change `"NEVER write to foundry's state files. Personal-os reads them, never writes. (R2)"` to:
   > **NEVER write to foundry-server's state files** (`~/.vs-code-foundry/tasks.db`, `~/.vs-code-foundry/actions.jsonl`, `~/.vs-code-foundry/status/`). Personal-os reads them read-only (`?mode=ro` URI). Personal-os IS allowed to write to its OWN subtree at `~/.vs-code-foundry/personal-os/` (its kit.db, events.jsonl, state/, outbox/, inbox/). See AGENTS.md R13.

2. **First-paragraph framing** — change `"sibling to vs-code-foundry"` to `"part of vs-code-foundry"`.

3. **`tools:` block** — `foundry/*` already listed; leave alone. The wildcard works once both servers are co-registered (now the default).

4. **"See also" section** — fix the relative path: `docs/kit-functional-spec.md` → `personal-os/docs/kit-functional-spec.md` (now relative to repo root from `agents/kit.agent.md`).

**No persona-logic changes.** The five-pillar model, sub-command grammar, delegation patterns — all stay.

### 4.2 `agents/foundry.agent.md` — add @kit to allowlist

Add `kit` to the `agents:` frontmatter allowlist. Add one paragraph at the end of the routing section:

> If the task is universal-altitude (cross-workspace task surfacing, day planning, escalation routing across workspaces, scheduling), route to `@kit` instead of handling locally. `@kit` operates above the foundry cascade; you delegate UP to it as well as down to forge/bob/alf/pa.

### 4.3 `agents/forge.agent.md` — add @kit to allowlist

Same as 4.2 — add `kit` to `agents:` allowlist. Add one bullet to the routing section noting that universal-altitude requests should be deferred to `@kit`.

### 4.4 `agents/bob.agent.md`, `agents/alf.agent.md` — UNCHANGED

**Per Gemini's least-privilege recommendation** (verified high-confidence), specialized execution agents do NOT get to call `@kit`. KIT can call them (down-cascade) but they cannot escalate up. Keeps the agent graph deterministic.

### 4.5 `agents/pa.agent.md` — note re KIT coexistence

Add one paragraph: "Foundry's `@pa` does NOT subsume `@kit`. `@kit` operates at universal altitude (cross-workspace, life management); `@pa` operates at workspace altitude (this project's tasks + action log). They coexist."

Optionally add a 4th handoff button: "Hand to @kit (cross-workspace view)" with `send: false`.

### 4.6 Persona cross-reference graph (after merge)

```
@kit ──┬─delegates──▶ @forge ──hands to──▶ @bob ──hands to──▶ @alf
       │                  ▲                                          │
       │                  │                                          │
       └────────────────────────────────────────────────────────────▶ @pa
                          │
@foundry  ──routes to──▶  @forge / @kit       (foundry routes UP to kit too)
```

Foundry's cascade unchanged. KIT slots in **above** all of them at universal altitude. Foundry and forge can call kit (route-up); bob/alf/pa cannot.

---

## 5. Persistent state layout

After merge, single state root:

```
~/.vs-code-foundry/                          ← unified user state
├── config.json                              ← foundry config (shape unchanged)
├── tasks.db                                 ← foundry tasks (workspace-scoped via workspace_id)
├── actions.jsonl                            ← foundry actions log
├── server/foundry_server.py                 ← foundry-server install copy
├── agents/                                  ← SINGLE persona dir (6 files)
│   ├── foundry.agent.md
│   ├── forge.agent.md
│   ├── bob.agent.md
│   ├── alf.agent.md
│   ├── pa.agent.md
│   └── kit.agent.md
├── skills/vs-code-copilot-foundry  →  ~/.copilot/skills/vs-code-copilot-foundry  (v0.2.x compat symlink)
├── status/                                  ← foundry status files (KIT reads RO per R13)
└── personal-os/                             ← NEW — personal-os subsystem state
    ├── kit.db                               ← SQLite WAL (tasks, sessions, delegations, personas)
    ├── events.jsonl                         ← append-only action log
    ├── personas-registry.json               ← cached, validated persona inventory
    ├── workspaces.json                      ← registered foundry workspaces
    ├── config.json                          ← personal-os runtime config
    ├── server/personal_os_server.py         ← personal-os-server install copy
    ├── state/
    │   ├── last-session.json                ← atomic checkpoint
    │   └── scratchpad/<sid>.md
    ├── outbox/<target-ws>/<iso>-<seq>.json  ← queued cross-workspace prompts
    ├── inbox/<src-ws>/<iso>-<seq>.json      ← escalations from foundry workspaces
    └── cache/
```

**Env override semantics:**

- `FOUNDRY_HOME` → overrides `~/.vs-code-foundry/` (unchanged)
- `PERSONAL_OS_HOME` → still respected; **defaults change** from `~/.vs-code-personal-os/` to `${FOUNDRY_HOME:-~/.vs-code-foundry}/personal-os/`
- `PERSONAL_OS_WORKSPACE_ROOT` → unchanged (set by installer)
- `FOUNDRY_WORKSPACE` → unchanged

**Clean-room install policy**: installer detects existing `~/.vs-code-personal-os/`. If present, **FAILS FAST** with:

```
Error: Legacy personal-os state detected at /home/<user>/.vs-code-personal-os/

This directory predates the 2026-05-18 merge. The new unified state location is
/home/<user>/.vs-code-foundry/personal-os/

Options:
  1. Preserve data:    mv ~/.vs-code-personal-os ~/.vs-code-foundry/personal-os
                       (then rerun this installer)
  2. Discard v0.1 data: rm -rf ~/.vs-code-personal-os
                       (then rerun this installer)
  3. Keep legacy path: PERSONAL_OS_HOME=~/.vs-code-personal-os python3 install-foundry.py [...]
                       (the env override is honored permanently)

Refer to INSTALL.md §"Migrating from v0.1 personal-os" for details.
```

Optional flag `--migrate-legacy` performs option 1 automatically (mv with timestamp backup).

---

## 6. Server topology + mcp.json template

### 6.1 Topology

Two stdio processes, co-registered. VS Code Copilot launches both on first `@foundry` or `@kit`. Each owns its tool namespace via VS Code's server-key prefix (`foundry.foundry_codex`, `personal-os.kit_health`, etc.). No tool-name renaming needed (Gemini confirmed high-confidence).

Cross-server data flow is filesystem-only — personal-os reads foundry's `~/.vs-code-foundry/tasks.db?mode=ro` and `~/.vs-code-foundry/status/<id>.json` files; never writes them (R13).

### 6.2 Merged `templates/.vscode/mcp.json`

```json
{
  "$schema": "https://json.schemastore.org/mcp.json",
  "_comment": "VS Code Copilot MCP config for vs-code-foundry workspaces. Two servers: foundry-server (@foundry/@forge/@bob/@alf/@pa cascade) and personal-os-server (@kit universal altitude). Top-level key is 'servers' (NOT 'mcpServers' like Claude Code's .mcp.json). See docs/architecture.md.",

  "inputs": [
    {"type": "promptString", "id": "foundry-codex-key", "description": "Optional: Codex API key (leave empty to use codex CLI OAuth)", "password": true},
    {"type": "promptString", "id": "foundry-gemini-key", "description": "Optional: Gemini API key (leave empty to use gemini CLI OAuth)", "password": true}
  ],

  "servers": {
    "foundry": {
      "type": "stdio",
      "command": "{{PYTHON_EXECUTABLE}}",
      "args": ["-u", "{{FOUNDRY_SERVER_PATH}}"],
      "env": {
        "FOUNDRY_HOME": "{{FOUNDRY_HOME}}",
        "FOUNDRY_WORKSPACE": "${workspaceFolder}",
        "FOUNDRY_LOG_LEVEL": "INFO"
      },
      "dev": {
        "watch": "{{FOUNDRY_SERVER_WATCH_GLOB}}",
        "debug": {"type": "debugpy"}
      }
    },
    "personal-os": {
      "type": "stdio",
      "command": "{{PYTHON_EXECUTABLE}}",
      "args": ["-u", "{{PERSONAL_OS_SERVER_PATH}}"],
      "env": {
        "FOUNDRY_HOME": "{{FOUNDRY_HOME}}",
        "PERSONAL_OS_HOME": "{{PERSONAL_OS_HOME}}",
        "PERSONAL_OS_WORKSPACE_ROOT": "${workspaceFolder}"
      }
    }
  }
}
```

**Symmetry refinement (Codex finding)**: both server entries pass `FOUNDRY_HOME`. Foundry-server didn't need it before (it defaulted to `~/.vs-code-foundry/`), but with custom `--prefix` installs the default was unreliable. Now explicit on both sides.

### 6.3 Installer placeholder interpolation

In `install-foundry.py:_customize_mcp_template()`:

| Placeholder | Value at install time |
|---|---|
| `{{PYTHON_EXECUTABLE}}` | `sys.executable` (R5 — same for both servers) |
| `{{FOUNDRY_HOME}}` | `${foundry_home}` (whatever `--prefix` resolved to; absolute path) |
| `{{FOUNDRY_SERVER_PATH}}` | `${foundry_home}/server/foundry_server.py` |
| `{{FOUNDRY_SERVER_WATCH_GLOB}}` | `${foundry_home}/server/**/*.py` |
| `{{PERSONAL_OS_SERVER_PATH}}` | `${foundry_home}/personal-os/server/personal_os_server.py` |
| `{{PERSONAL_OS_HOME}}` | `${foundry_home}/personal-os/` |

`${workspaceFolder}` stays as a VS Code variable (interpolated at runtime).

### 6.4 mcp.json merge logic — 4-case matrix

Current `install-foundry.py` lines 305-345 ONLY recognize `servers.foundry`. Extend to handle both. Cases:

| Existing `mcp.json` contains | Action |
|---|---|
| Neither `foundry` nor `personal-os` | Write full template (existing behavior, both servers) |
| `foundry` present, `personal-os` absent | Insert `personal-os` block only; keep `foundry` as-is; backup |
| `personal-os` present, `foundry` absent | Insert `foundry` block only; keep `personal-os` as-is; backup |
| Both present | Warn "both entries already exist — leaving untouched"; do not overwrite |

Backup path: `${workspace}/.foundry-backup/<iso-timestamp>/mcp.json` (existing pattern).

Unit test in WP-04 exercises all 4 cases.

---

## 7. Installer plan — ONE installer, two payloads

### 7.1 `installer/install-foundry.py` — upgrades

1. **New CLI flag**: `--with-personal-os` / `--no-personal-os` (default ON).
2. **New CLI flag**: `--migrate-legacy` (auto-move `~/.vs-code-personal-os/` → `~/.vs-code-foundry/personal-os/`).
3. **New function `_detect_legacy_personal_os()`** — called early; if `~/.vs-code-personal-os/` exists and neither `--migrate-legacy` nor `PERSONAL_OS_HOME` is set, fail fast with §5's guidance message.
4. **New function `install_personal_os_server(foundry_home)`**:
   - `mkdir -p ${foundry_home}/personal-os/{server,state,state/scratchpad,outbox,inbox,cache}`
   - Recursively copy `personal-os/personal-os-server/` (14 .py files + `tools/` subdir) → `${foundry_home}/personal-os/server/`
   - Preserve mode 0755 on `.py` executables
   - Write `${foundry_home}/personal-os/config.json` (defaults)
   - Touch `${foundry_home}/personal-os/events.jsonl` (empty)
5. **`install_agents()`** — no code change needed (already loops over `agents/*.agent.md`); count assertion: expect 6 not 5 in info log.
6. **`_customize_mcp_template()`** — interpolate the 6 placeholders from §6.3 (was 2). Implement the 4-case merge logic from §6.4.
7. **`write_config()`** — add `personal_os_home`, `personal_os_server_path` keys to foundry's `config.json`.
8. **`smoke_test()`** — keep foundry smoke; add personal-os smoke leg (initialize → tools/list → kit_health) using `personal-os/personal-os-server/smoke_runner.py`.
9. **STDLIB ONLY** stays (R8). No new deps.

### 7.2 `installer/install-personal-os.py` — thin shim

```python
#!/usr/bin/env python3
"""install-personal-os — shim that delegates to install-foundry.py.

After the 2026-05-18 merge, personal-os is installed as a subsystem of
foundry. This shim exists for users with muscle memory who type
`install-personal-os` and for the personal-os-only smoke-test CI path.
"""
import os, sys, subprocess

here = os.path.dirname(os.path.abspath(__file__))
target = os.path.join(here, "install-foundry.py")
sys.exit(subprocess.run(
    [sys.executable, target, "--with-personal-os", *sys.argv[1:]]
).returncode)
```

Personal-os's legacy installer at `personal-os/installer/install-personal-os.py` is **preserved verbatim** for historical reference and standalone-personal-os builds.

### 7.3 Windows wrappers

Foundry's existing `install-foundry.cmd` / `install-foundry.ps1` already drive `install-foundry.py`. The `--with-personal-os` default-ON propagates automatically. No wrapper line-count concern (R1 last row — verifier .ps1 grows ~95 → ~120 lines, well under 250 cap).

Personal-os has no `.cmd`/`.ps1` wrappers (Phase 2 deferred). The merge inherits foundry's wrappers; personal-os's Phase 2 hardening becomes a tasks.md item under "Personal-os roadmap."

### 7.4 `installer/verify-foundry-setup.{sh,cmd,ps1}` — 9 → 12 G-checks

- **G10**: `${foundry_home}/personal-os/server/personal_os_server.py` exists + Python parse OK.
- **G11**: `${foundry_home}/personal-os/kit.db` is a valid SQLite (when present after first launch).
- **G12**: workspace `.vscode/mcp.json` registers BOTH `foundry` AND `personal-os` server entries; both `command` are absolute paths (R5 + R13).

PS1 line count: ~95 → ~120 lines. Safe.

---

## 8. Subtree-merge git command sequence

### 8.1 Pre-flight — clean BOTH worktrees (REQUIRED)

```bash
# Foundry side: commit the untracked docs/models.md (was parked since 2026-05-11)
cd /path/to/vs-code-foundry
git status --short
# Expected: ?? docs/models.md
git add docs/models.md
git commit -m "docs: commit docs/models.md WIP before personal-os merge

Parked since 2026-05-11. Pre-merge housekeeping so the working tree is clean
before the subtree-add operation. Content is unchanged from the draft state;
will be retargeted in a future task (cross-repo backlog item)."

# Personal-os side: commit the 3 dirty files
cd /path/to/vs-code-personal-os
git status --short
# Expected: M history.md, M session_control.md, M tasks.md
git add history.md session_control.md tasks.md
git commit -m "Pre-merge: capture 2026-05-16/-18 session notes before subtree merge"
git push origin main   # keeps GitHub archive consistent with the merged content
```

### 8.2 Feature branch + subtree merge

```bash
cd /path/to/vs-code-foundry
git checkout main && git pull origin main
git checkout -b feature/v0.3.0-personal-os-merge

# Add personal-os as a temporary remote pointing at the local source
git remote add personal-os-src /path/to/vs-code-personal-os
git fetch personal-os-src main

# Subtree-merge under the personal-os/ prefix. NO --squash (preserves all 6 commits)
git subtree add --prefix=personal-os personal-os-src main

# Verify
git log --oneline -15                        # 6 new commits with personal-os/ paths
ls personal-os/                              # personal-os tree appears here
git log --oneline -- personal-os/PROJECT.md  # personal-os's original commits visible

# Drop temp remote (we don't intend to pull updates back)
git remote remove personal-os-src
```

**Semantic note (Codex finding)**: `git subtree add` preserves the historical commits AS-IS with their original paths. New operations (commits made after the merge) use the `personal-os/` prefix. Old commits in `git log` still reference `personal-os-server/` (no prefix). This is correct behavior — preserves authorship and timestamps faithfully. Documented here so the divergence doesn't confuse future log archaeology.

### 8.3 Hoist + delete sweep (one commit per WP-02)

```bash
cd /path/to/vs-code-foundry
git mv personal-os/agents/kit.agent.md agents/kit.agent.md
# Note: personal-os/.forge/ STAYS NESTED (historical session for rev 1).
# Root /.forge/ was created fresh in WP-01b — do NOT git mv personal-os/.forge to root.
# Note: personal-os/progress/ STAYS NESTED (rev 1 historical).
# Root /progress/ is created fresh in WP-16 with the new rev 2 contract map.
# remote_claude.md fold-in is manual — see §11.10 in this doc
git rm -r personal-os/agents      # empty after kit.agent.md hoisted
git commit -m "WP-02: Hoist kit.agent.md to agents/ after subtree merge"
```

### 8.4 Why not other strategies

| Strategy | Pros | Cons | Verdict |
|---|---|---|---|
| `git subtree add` (no squash) | Preserves history; reversible (`git subtree split`); simple | Adds 6 commits to log via merge-commit | **Chosen.** |
| `git subtree add --squash` | One squashed commit, cleaner log | History flattened; loses authorship granularity | Rejected — single-developer history is small and worth preserving |
| `git filter-repo --to-subdirectory-filter` then `git pull` | Cleanest history | Destroys source repo locally; manual force-push | Overkill |
| Cherry-pick + ad-hoc rename | Full control | Tedious; loses authorship | Rejected |
| Plain `cp -r` + new commit | Trivial | Destroys history entirely | Rejected |

---

## 9. Code changes inside `personal-os/personal-os-server/`

### 9.1 Persona-zoo single-dir collapse — `tools/registry.py`

**Current** (lines 186-200):
```python
own_dir = Path(__file__).resolve().parents[2] / "agents"
own = _enumerate_dir(own_dir, "vs-code-personal-os", ...)
all_personas.extend(own)
foundry_dir = Path("~/.vs-code-foundry/agents").expanduser()
fnd = _enumerate_dir(foundry_dir, "foundry", ...)
all_personas.extend(fnd)
```

**New** (single dir):
```python
# All personas live in the foundry agents dir post-2026-05-18 merge.
# The personal-os subsystem no longer has a separate agents/ tree;
# kit.agent.md sits alongside foundry/forge/bob/alf/pa.
agents_dir = Path(
    os.environ.get("FOUNDRY_HOME") or os.path.expanduser("~/.vs-code-foundry")
) / "agents"
personas = _enumerate_dir(
    agents_dir, "vs-code-foundry",
    time_budget_ms=PERSONA_ENUM_TIME_CAP_MS,
    started_at=started, warnings=warnings,
)
all_personas.extend(personas)
```

**Test impact**: 2 tests in `test_personal_os_server.py` reference dual-dir behavior — update both to use `FOUNDRY_HOME=<tmpdir>` with 6 `*.agent.md` files. Add one NEW test exercising custom `FOUNDRY_HOME` env override.

### 9.2 Default state-dir — `personal_os_server.py` lines 465-466

**Current**:
```python
state_dir = (
    os.environ.get("PERSONAL_OS_HOME")
    or os.path.expanduser("~/.vs-code-personal-os")
)
```

**New**:
```python
# Default to ~/.vs-code-foundry/personal-os/ post-merge.
# PERSONAL_OS_HOME env var still respected as override.
# FOUNDRY_HOME env var controls the parent (parent + "/personal-os/").
state_dir = os.environ.get("PERSONAL_OS_HOME")
if not state_dir:
    foundry_home = os.environ.get("FOUNDRY_HOME") or os.path.expanduser("~/.vs-code-foundry")
    state_dir = os.path.join(foundry_home, "personal-os")
```

### 9.3 Foundry-detection paths — `tools/status.py` lines 119, 230

Refactor both sites to use the env-override pattern:
```python
foundry_home = Path(os.environ.get("FOUNDRY_HOME") or os.path.expanduser("~/.vs-code-foundry"))
```
Cosmetic but consistent — and matches the FOUNDRY_HOME symmetry refinement from §6.2.

### 9.4 Hardcoded workspace_id strings — LEAVE ALONE

The string `"vs-code-personal-os"` appears as a default workspace_id label in 4 files. It's a UI/persona-zoo display label, not a path. Changing churns tests for no functional gain. **No edits.**

### 9.5 Templates referencing old path — `personal-os/templates/.github/copilot-instructions.md`

Edit references to `~/.vs-code-personal-os/`:
- `"personal-os state lives at ~/.vs-code-personal-os/"` → `"personal-os state lives at ~/.vs-code-foundry/personal-os/ by default (PERSONAL_OS_HOME env override respected)"`
- Drop "(separate from foundry)" disclaimer everywhere.

---

## 10. Contract map disposition — REV 2 generated this cycle

User chose option 2: generate fresh foundry-wide contract map rev 2.

### 10.1 Rev 1 (preserved unchanged)

Lives at `personal-os/progress/contract-map.yaml` + `.sig`. Original HMAC sig still valid (signed by `1f114f24-5740-43ac-8531-4dda4bf02c35` forge session). Documents the v0.1 KIT design (15 personal-os components, 7 flows). Historical artifact — DO NOT re-sign.

### 10.2 Rev 2 (NEW — covers full merged repo)

Generated via `component-contract-mapping` skill in WP-16. Covers:
- **foundry-server**: `foundry_server.py` (the single MCP server), its 15 MCP tools as separate components, the SkillRegistry subsystem
- **personal-os-server**: `personal_os_server.py`, its 14 MCP tools, the 6 internal modules (db, events, state, brief, tools/, smoke_runner)
- **personas**: 6 persona files at `agents/` (foundry/forge/bob/alf/pa/kit)
- **installer**: `install-foundry.py`, `verify-foundry-setup.{sh,cmd,ps1}`
- **inter-component flows**: foundry-server ↔ personal-os-server (filesystem RO read), kit_queue_prompt ↔ workspace inbox routes, persona-zoo enumeration

Lives at root `progress/contract-map.yaml` + `.sig`. Signed by the foundry session.key (new session material created in WP-01b: `.forge/session-id` UUID + `.forge/session.key` chmod 0600 — generated fresh, NOT inherited from personal-os's rev 1 session).

Documented in `docs/plans/2026-05-18-personal-os-merge-design.md` (this file) §10.

### 10.3 Both maps coexist; only rev 2 is "active"

`progress/contract-map.yaml` (rev 2) is the active map. Bob's G1 gate consults rev 2 only. Rev 1 at `personal-os/progress/` is a frozen historical record — no gate references it.

---

## 11. Doc reconciliation

| Root file | Action |
|---|---|
| `PROJECT.md` | Add row to Components table for `personal-os/personal-os-server/`. Update `agents/` row from 5 → 6. Add second-server arrow to Integration Map. New "Personal-os subsystem" section (~30 lines). Keep total under 400 (R10). |
| `AGENTS.md` | Reconcile to R1-R13 per §3. ~228 → ~280 lines. |
| `README.md` | Add sentence: "v0.3.0 ships with KIT, a personal-os subsystem providing `@kit` universal-altitude persona for cross-workspace task tracking." Update install footprint section. |
| `INSTALL.md` | Mention `--with-personal-os` (default ON), `--migrate-legacy` flag, fail-fast behavior. Subsection "Personal-os subsystem layout" (the new `~/.vs-code-foundry/personal-os/` tree). Migration note for v0.1 users. |
| `tasks.md` | Bump v0.3.0 entry → done. NEW section "Personal-os roadmap (post-merge)" — copy Phase 2-5 items from `personal-os/tasks.md`, prefix `[personal-os]`. Stay under 400 lines (R10) — link out to `personal-os/tasks.md` if needed. |
| `history.md` | Append 2026-05-18 entry (top of file) — see §11.6 template. |
| `session_control.md` | Reset Carry-over list with v0.3.0 ship items. |
| `index.md` | Add entries: kit-functional-spec, kit-deliberation, two contract maps. |
| `cross-repo-review.md` | Update intro (internal-rnd + archived personal-os). Add 2026-05-18 entry in decisions history. |
| `remote_claude.md` | Append T004 thread (post-merge → Windows laptop). Fold personal-os T001-T003 inline as historical block. |
| `CHANGELOG.md` | New `[0.3.0] — 2026-05-18` section. 5 bullets. |
| `docs/architecture.md` | Append "Personal-os subsystem" section. |
| `docs/conventions.md` | Top-line note: "personal-os/docs/conventions.md is the legacy copy — this file supersedes it." |
| `docs/CONTRIBUTING.md` | Document running 73 tests across both servers. |
| `docs/plans/2026-05-18-personal-os-merge-design.md` | THIS FILE — written as Step 8 of this forge session. |

### 11.6 history.md entry template

```markdown
## 2026-05-18 — v0.3.0: vs-code-personal-os merged in (subtree, full history preserved)

vs-code-personal-os/main (6 commits, v0.1 KIT shipped 2026-05-12) subtree-merged
under personal-os/. kit.agent.md hoisted to agents/. .forge/ session material
hoisted. progress/ rev 2 generated fresh (foundry-wide, both servers, 6 personas).
R-rules reconciled to R1-R13. Two-MCP-server topology ships by default. Source
repo joogy06/vs-code-personal-os archived (tombstone period: README banner +
pinned issue, then archive).

Forge cycle:
- Approach agent (Claude 1020-line plan) + Codex challenger (4 must-fixes) +
  Gemini analyst (3 best-practice refinements). All three reviews integrated.
- Codex found: foundry's untracked docs/models.md (handled in pre-flight);
  kit.agent.md HARD-RULE #1 needed rewrite (now allows writes to own subtree);
  FOUNDRY_HOME env symmetry on foundry-server mcp.json entry; 4-case mcp.json
  merge logic in installer.
- Gemini recommended: installer fail-fast on legacy ~/.vs-code-personal-os/;
  tombstone period before GitHub archive; least-privilege persona allowlist
  (kit only in foundry + forge allowlists, not bob/alf).

Bob delivered: 16 WPs across feature/v0.3.0-personal-os-merge → PR → main
merge-commit → v0.3.0 tag → GitHub release.

Files: see `git log v0.2.0..v0.3.0 --oneline` (16+6 commits).
```

---

## 12. Test plan

### 12.1 Final inventory

```
foundry-server/tests/test_foundry_server.py                     30 → 33 tests (+3 for two-server mcp.json validation in WP-04)
personal-os/personal-os-server/tests/test_personal_os_server.py 42 → 43 tests (+1 for FOUNDRY_HOME env override in WP-09)
                                                                ─────────
                                                                 76 total
```

### 12.2 Local test commands

```bash
# Foundry-server (33 tests)
cd foundry-server
python3 -m unittest tests.test_foundry_server -v

# Personal-os-server (43 tests)
cd personal-os/personal-os-server
python3 -m unittest tests.test_personal_os_server -v

# Both from repo root
python3 -m unittest discover -v -s foundry-server -p 'test_*.py' && \
python3 -m unittest discover -v -s personal-os/personal-os-server -p 'test_*.py'
```

Document the combined invocation in root AGENTS.md "Build / test / lint" section.

### 12.3 CI implication

None for this merge. (Future v0.4.0 task: extend `.github/workflows/ci.yml` matrix to run both server suites.)

---

## 13. Risk register

| # | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| 1 | Subtree merge conflict on identically-named files | High (will happen) | Low — files land at `personal-os/<name>.md`, no conflict | Pre-flight diff confirms no root-path collision (§8.4). Subtree always lands under prefix by design. |
| 2 | Personal-os tests fail after state-dir default change | High | Medium — test suite fails | WP-09 updates the 2 affected tests + adds 1 new. Run full 76-test suite before declaring WP-09 done. |
| 3 | Persona-zoo enumerator change breaks `kit_health` smoke | Medium | High — first user interaction fails | WP-09 adds env-override test + smoke runner exercises `kit_health` with populated `FOUNDRY_HOME`. |
| 4 | `.vscode/mcp.json` merge logic accidentally drops foundry entry | Medium | High — workspace unusable | WP-04 ships 4-case unit test. Backup existing mcp.json to `.foundry-backup/<ts>/` (existing pattern). |
| 5 | Windows installer never tested with two MCP servers | Medium | Medium — Windows launch failure | WP-14 smoke runs on linux-dev04; WP-17 Windows smoke runs via remote_claude.md T004 protocol. |
| 6 | Rev 1 signature breaks if someone naively re-signs under foundry's session.key | Low | Medium — historical artifact becomes confusing | This doc + `personal-os/progress/contract-map.yaml.sig` explicitly documented as immutable rev 1. |
| 7 | Rev 2 contract map generation fails or fails G2 validation | Low | Medium — blocks WP-16 | Run `component-contract-mapping` skill iteratively; if G2 fails, fix design doc references not the YAML. |
| 8 | v0.1 personal-os users lose state on upgrade (no auto-migration by default) | Medium | High for the user (single-user) | Installer fail-fast + clear migration message + `--migrate-legacy` opt-in flag + `PERSONAL_OS_HOME` env escape hatch. |
| 9 | Two MCP servers exceed VS Copilot's tool budget when combined with other user-installed servers | Low | Medium — chat tool picker degrades | R4 caps combined at ≤40; Copilot's hard cap is 128. Plenty of headroom. |
| 10 | `git subtree split` reversibility lost if hoist commits intermix with non-trivial edits | Low | Low — we can still `git revert -m 1 <merge-sha>` | WP-02 keeps hoist minimal (3 `git mv` + 1 rm). Non-trivial edits live in later WPs. |

---

## 14. Work-package decomposition (16 WPs)

Each WP = single commit. Order is dependency-driven. WP-04 + WP-07 can run in parallel after WP-03. WP-14 is the end-to-end smoke gate. WP-15 promotes to v0.3.0.

### WP-00 — Pre-flight cleanup (BOTH worktrees)

- **Scope**: Commit foundry's untracked `docs/models.md`; commit personal-os's 3 dirty files; push personal-os to GitHub so the remote and merge content stay consistent.
- **Files touched**: `docs/models.md` (foundry); `history.md`, `session_control.md`, `tasks.md` (personal-os).
- **Tests run**: `git status` clean in both worktrees post-commit.
- **Commit (foundry)**: `docs: commit docs/models.md WIP before personal-os merge`
- **Commit (personal-os)**: `Pre-merge: capture 2026-05-16/-18 session notes before subtree merge`
- **Estimate**: 15 min.

### WP-01 — Subtree merge personal-os under `personal-os/`

- **Scope**: Per §8.2. Create `feature/v0.3.0-personal-os-merge` branch. Add temp remote. `git subtree add --prefix=personal-os personal-os-src main` (no squash). Drop temp remote. Verify 6 commits visible.
- **Files touched**: every file in `personal-os/<everything>` (added).
- **Tests run**: None (haven't moved anything).
- **Commit**: Auto-generated by `git subtree add` — subject `Merge: subtree add vs-code-personal-os under personal-os/`.
- **Estimate**: 15 min.

### WP-01b — Generate fresh foundry session material

- **Scope**: Subtree merge brings personal-os's `.forge/session-id` + `.forge/session.key`. Since rev 2 will be foundry-wide, we generate fresh session material BEFORE hoisting (personal-os's session goes into `personal-os/.forge/` as historical; new at root in WP-16).
- **Files touched**: NEW `.forge/session-id` (UUID), NEW `.forge/session.key` (chmod 0600).
- **Commit**: `WP-01b: Initialize foundry forge session material for rev 2 contract map`
- **Estimate**: 5 min.

### WP-02 — Hoist `kit.agent.md` to root `agents/`

- **Scope**: Per §8.3. `git mv personal-os/agents/kit.agent.md agents/kit.agent.md`. `personal-os/.forge/` STAYS NESTED (rev 1 historical session); root `.forge/` already created fresh in WP-01b. `personal-os/progress/` STAYS NESTED (rev 1 historical); root `progress/` not created yet (WP-16 will create it for rev 2).
- **Files touched**: 1 `git mv`; `personal-os/agents/` removed (empty after).
- **Tests run**: `stat -c '%a' .forge/session.key` returns `600` (from WP-01b); `ls agents/` shows 6 personas.
- **Commit**: `WP-02: Hoist kit.agent.md to agents/ after subtree merge`
- **Estimate**: 10 min.

### WP-03 — Merge `.gitignore` + `remote_claude.md` log

- **Scope**: Union foundry's `.gitignore` with personal-os's. Append T001-T003 from personal-os's `remote_claude.md` into root's with a "(merged from vs-code-personal-os 2026-05-18)" header.
- **Files touched**: `.gitignore`, `remote_claude.md`.
- **Tests run**: None.
- **Commit**: `WP-03: Merge .gitignore + remote_claude.md log from personal-os subtree`
- **Estimate**: 15 min.

### WP-04 — Upgrade `installer/install-foundry.py` (both servers + fail-fast + 4-case mcp.json)

- **Scope**: Per §7.1 — new `--with-personal-os` flag (default ON), `--migrate-legacy` flag, `_detect_legacy_personal_os()` function with fail-fast guidance, new `install_personal_os_server()`, updated `_customize_mcp_template()` (6 placeholders), updated mcp.json merge (4 cases), updated `write_config()`, updated `smoke_test()` with personal-os leg.
- **Files touched**: `installer/install-foundry.py`, `templates/.vscode/mcp.json` (rewrite per §6.2).
- **Tests run**: Existing 30 foundry tests; +3 new tests in `foundry-server/tests/test_foundry_server.py` for the 4-case mcp.json merge + the two-server template parse.
- **Commit**: `WP-04: install-foundry.py installs both servers; mcp.json template registers both; fail-fast on legacy ~/.vs-code-personal-os/`
- **Estimate**: 1.5 hr.

### WP-05 — Add `installer/install-personal-os.py` shim

- **Scope**: 10-line shim per §7.2.
- **Files touched**: NEW `installer/install-personal-os.py` (executable).
- **Tests run**: `python3 installer/install-personal-os.py --help` exits 0 with foundry's help passed through.
- **Commit**: `WP-05: install-personal-os.py shim delegates to install-foundry.py --with-personal-os`
- **Estimate**: 15 min.

### WP-06 — Upgrade `installer/verify-foundry-setup.{sh,cmd,ps1}` to 12 G-checks

- **Scope**: Per §7.4 — add G10, G11, G12 to all three wrappers symmetrically.
- **Files touched**: `installer/verify-foundry-setup.sh`, `.ps1`, `.cmd`.
- **Tests run**: Run `verify-foundry-setup.sh` against a fresh install at `/tmp/foundry-test-<ts>/`; expect 12/12 PASS. Line-count check on `.ps1` (~120 lines, under 250 cap).
- **Commit**: `WP-06: verify-foundry-setup verifies both servers + mcp.json double-registration`
- **Estimate**: 30 min.

### WP-07 — Update root `AGENTS.md` to R1-R13

- **Scope**: Per §3. Reconcile all 13 rules.
- **Files touched**: `AGENTS.md`.
- **Tests run**: `wc -l AGENTS.md` < 400 (R10).
- **Commit**: `WP-07: AGENTS.md reconciled to R1-R13 (merge: foundry R1-R11 + personal-os R1-R12)`
- **Estimate**: 45 min.

### WP-08 — Update root docs (PROJECT/README/INSTALL/tasks/history/index/CHANGELOG/cross-repo)

- **Scope**: All of §11 doc edits (8 root files). ONE commit (all doc-only, all depend on merge being landed).
- **Files touched**: 8 root files.
- **Tests run**: `wc -l` < 400 on each (R10).
- **Commit**: `WP-08: Update root docs (PROJECT/README/INSTALL/tasks/history/index/CHANGELOG/cross-repo) for the merge`
- **Estimate**: 1.5 hr.

### WP-09 — `personal-os-server` code changes + persona body update + foundry persona allowlists

- **Scope**: Per §9 + persona allowlists (foundry.agent.md + forge.agent.md add `kit` to `agents:`). Per §4.1 rewrite kit.agent.md HARD-RULE #1.
- **Files touched**: `personal-os/personal-os-server/tools/registry.py`, `tools/status.py`, `personal_os_server.py`, `tests/test_personal_os_server.py`, `agents/kit.agent.md`, `agents/foundry.agent.md`, `agents/forge.agent.md`, `agents/pa.agent.md` (the pa coexistence note).
- **Tests run**: Full 43-test personal-os suite; expect 43 PASS (2 modified + 1 added).
- **Commit**: `WP-09: persona-zoo single-dir collapse; kit HARD-RULE rewrite; foundry/forge allowlist kit; pa coexistence note`
- **Estimate**: 1.5 hr.

### WP-10 — Audit: foundry-server tests cover two-server mcp.json validation

- **Scope**: AUDIT-ONLY work package. WP-04 already adds 3 tests for two-server mcp.json validation. WP-10's job is to verify (a) the 3 WP-04 tests cover all 4 merge cases from §6.4, (b) both `command` values are validated as absolute paths (R5), (c) both `args[1]` end in `.py`. If any coverage gap is found, the FIX lands as an amend to WP-04's commit (not a new WP-10 commit) — keeps test count locked at 33. If WP-04 fully covers it, WP-10 produces NO test changes; just a one-line note in the commit message.
- **Files touched**: NONE expected. If a gap was found mid-audit, possibly `foundry-server/tests/test_foundry_server.py` — but as part of the WP-04 commit, not a new commit.
- **Tests run**: 33 foundry-server tests (unchanged).
- **Commit**: `WP-10: Audit confirms two-server mcp.json validation coverage (no new tests)` — OR — empty commit if user prefers no-op markers (`git commit --allow-empty -m "..."`)
- **Estimate**: 15 min (audit only).

### WP-11 — Update workspace templates

- **Scope**: Per §11 — templates/AGENTS.md, templates/.github/copilot-instructions.md, templates/.github/agents/README.md. Each mentions @kit + personal-os subsystem.
- **Files touched**: 3 templates.
- **Tests run**: `python3 -c "import json; json.load(open('templates/.vscode/mcp.json'))"` passes.
- **Commit**: `WP-11: Workspace templates mention KIT + personal-os subsystem`
- **Estimate**: 30 min.

### WP-12 — Update docs/architecture.md, conventions.md, CONTRIBUTING.md

- **Scope**: Per §11.11, §11.12 — light edits documenting the personal-os subsystem.
- **Files touched**: 3 docs.
- **Tests run**: None.
- **Commit**: `WP-12: docs/{architecture,conventions,CONTRIBUTING}.md reference personal-os subsystem`
- **Estimate**: 30 min.

### WP-13 — Personal-os subsystem doc edits (subsystem README marker)

- **Scope**: Inside `personal-os/`, add one top-line note to `PROJECT.md` and `AGENTS.md`: "Superseded by root /PROJECT.md and /AGENTS.md (R1-R13) after the 2026-05-18 merge — this file is the v0.1 historical record."
- **Files touched**: `personal-os/PROJECT.md`, `personal-os/AGENTS.md` (top-line note only — content preserved verbatim below the note).
- **Tests run**: None.
- **Commit**: `WP-13: Mark personal-os/{PROJECT,AGENTS}.md as historical (superseded by root)`
- **Estimate**: 15 min.

### WP-14 — End-to-end smoke on clean prefix

- **Scope**: Dry-run installer on isolated `/tmp/`:
  ```bash
  python3 installer/install-foundry.py --yes \
    --prefix /tmp/foundry-test-$(date +%s) \
    --workspace /tmp/ws-test-$(date +%s)
  ```
  Run `verify-foundry-setup.sh --prefix /tmp/foundry-test-<ts>`. Run `smoke_runner.py` for personal-os.
- **Files touched**: None (verification only).
- **Tests run**: Full 76-test suite + verify-foundry-setup (12/12) + smoke_runner (PASS in <60s) + manual `tools/list` against both servers.
- **Commit**: `WP-14: End-to-end smoke validates two-server install on clean prefix`
- **Estimate**: 45 min — may surface bugs requiring WP-04/09 edits; accept that.

### WP-15 — Generate foundry-wide contract map rev 2

- **Scope**: Invoke `component-contract-mapping` skill on the merged repo. Produces `progress/contract-map.yaml` (rev 2) covering both servers + 6 personas + installer. Run G2 validation; sign via HMAC using `.forge/session.key` (created in WP-01b). Render markdown table into this design doc.
- **Files touched**: NEW `progress/contract-map.yaml`, NEW `progress/contract-map.yaml.sig`. Possibly edits to THIS design doc to reference the rendered table.
- **Tests run**: `python3 ~/.claude/skills/_meta/gates.py G1 "$(pwd)" --no-ledger-binding` exit 0.
- **Commit**: `WP-15: Generate foundry-wide contract map rev 2 (covers both servers, 6 personas, installer)`
- **Estimate**: 1.5 hr.

### WP-16 — Bump VERSION to 0.3.0; PR; tag

- **Scope**: `foundry_server.py` VERSION = "0.3.0"; `install-foundry.py` config `version` field = "0.3.0"; CHANGELOG.md v0.3.0 entry. Open PR `feature/v0.3.0-personal-os-merge` → main; merge with merge-commit; tag `v0.3.0`. **CRITICAL: rev 2 contract map (WP-15) must be on the branch BEFORE this WP runs — the tagged commit must include `progress/contract-map.yaml` + `.sig`.**
- **Files touched**: `foundry-server/foundry_server.py`, `installer/install-foundry.py`, `CHANGELOG.md`.
- **Tests run**: Full 76-test suite (last gate before tag). G1 signature verification on rev 2 (`gates.py G1` must still exit 0 on the head commit).
- **Commit**: `WP-16: Bump VERSION to 0.3.0`
- **PR/merge/tag sequence**:
  ```bash
  gh pr create --base main --head feature/v0.3.0-personal-os-merge --title "v0.3.0: merge vs-code-personal-os" --body "<release notes>"
  gh pr merge --merge --delete-branch  # merge-commit, not squash, not rebase
  git checkout main && git pull origin main
  git tag -a v0.3.0 -m "v0.3.0: vs-code-personal-os merged in as personal-os/ subsystem"
  git push origin v0.3.0
  gh release create v0.3.0 --notes-file <(echo "...")
  ```
- **Estimate**: 45 min.

### WP-17 — GitHub repo archive ceremony (post-merge, post-tag)

- **Scope**: ONLY after WP-15 ships v0.3.0 to remote.
  1. Edit `joogy06/vs-code-personal-os` README.md to a one-paragraph "merged" banner.
  2. Open a final GitHub issue at vs-code-personal-os: title "Repository merged into vs-code-foundry", body with migration context + link, then LOCK the issue, PIN to repo.
  3. After ~24-48h tombstone period (or immediate if user prefers), archive: Settings → Danger zone → Archive this repository.
- **Files touched**: `joogy06/vs-code-personal-os/README.md` only.
- **Tests run**: None.
- **Commit (on archived repo)**: `Archive: repository merged into vs-code-foundry v0.3.0`
- **Estimate**: 20 min (excluding tombstone wait).

### Total estimate

~11 hours focused. Realistically 1.5-2 days with breaks + WP-14 surfacing edge cases + WP-16 contract map iteration.

### WP dependency graph

```
WP-00 ──▶ WP-01 ──▶ WP-01b ──▶ WP-02 ──▶ WP-03 ──┬─▶ WP-04 ──▶ WP-05 ──▶ WP-06 ──▶ WP-10 ──▶ WP-14 ──▶ WP-15 ──▶ WP-16 ──▶ WP-17
                                                  │                                                                   │
                                                  ├─▶ WP-07 ──▶ WP-08 ──▶ WP-11 ──▶ WP-12 ──▶ WP-13 ─────────────────┤
                                                  │                                                                   │
                                                  └─▶ WP-09 ──────────────────────────────────────▶ (joins WP-14) ───┘
```

WP-04 + WP-07 + WP-09 can proceed in parallel after WP-03. WP-14 fans in code+install changes. **WP-15 (rev 2 contract map) runs BEFORE WP-16 (tag)** so the tagged commit includes `progress/contract-map.yaml` + sig. WP-17 (GitHub archive) follows WP-16.

---

## 15. Rollback plan

### 15.1 Pre-tag (anywhere up to WP-15)

```bash
cd /path/to/vs-code-foundry
# Abandon the feature branch entirely:
git checkout main
git branch -D feature/v0.3.0-personal-os-merge

# Or surgical revert:
git log --oneline -20                  # find the subtree-merge SHA
git revert -m 1 <merge-sha>            # creates a new commit undoing the subtree
```

### 15.2 Post-tag (after `git push origin v0.3.0`)

```bash
git tag -d v0.3.0
git push origin :refs/tags/v0.3.0      # delete tag on remote
gh release delete v0.3.0                # delete GitHub release
# Then revert as in 15.1.
```

### 15.3 State recovery

If a user upgrades to v0.3.0 and the new state layout breaks their day:
- Set `PERSONAL_OS_HOME=~/.vs-code-personal-os` env var → reverts to legacy path.
- Manual `mv ~/.vs-code-foundry/personal-os/* ~/.vs-code-personal-os/` if they want to roll back state too.

### 15.4 Personal-os repo recovery

If the merge has to be abandoned entirely AND we've already archived the source repo on GitHub: unarchive it via Settings → Danger zone. (Archive is reversible — GitHub-side state, not data-destroying.)

---

## 16. Post-merge actions

### 16.1 GitHub archive (WP-17)

After v0.3.0 lands:
1. Push tombstone README to `joogy06/vs-code-personal-os`.
2. Pin migration issue.
3. Archive after tombstone period (user's call on duration — recommended ~24-48h).

### 16.2 Update remote_claude.md (T004 thread)

Append a new ASK or REPLY thread documenting the merge → Windows laptop handover.

### 16.3 Skill_factory pollination check (R11)

File an outbound entry in `cross-repo-review.md`:
- The two-MCP-server topology + subtree-merge mechanics + R-rule reconciliation + persona allowlist asymmetry are reusable patterns for internal-rnd if it ever wants a universal-altitude persona.

### 16.4 Foundry GitHub repo description update

Update repo description to: "VS Code + GitHub Copilot agentic workflow. design → build → review cascade + KIT universal-altitude command desk. Standalone fork. v0.3.0."

---

## 17. Bob's marching orders (for the spawn prompt)

1. **Read this design doc first**. It is the authoritative spec.
2. **Honor the WP ordering** (WP-00 → 17). WP-04 / WP-07 / WP-09 parallel after WP-03 is OK.
3. **One commit per WP**. No bundling — even if a WP is small.
4. **No commit signing tricks**. No `Co-Authored-By: Claude`. No `--no-verify`. No `--amend` (per R6).
5. **Branch strategy**: `feature/v0.3.0-personal-os-merge`. PR back to main with merge-commit (mirrors v0.2.0 cycle).
6. **Tests are gates**. After each WP that touches code (WP-04, WP-09, WP-10, WP-11), the relevant test suite must pass. WP-14 runs the full 76-test combined gate.
7. **Contract map rev 2 (WP-15) is generated BEFORE the tag (WP-16)** — the tagged commit MUST include `progress/contract-map.yaml` + sig. Bob invokes the `component-contract-mapping` skill and signs using `.forge/session.key` (created in WP-01b).
8. **WP-17 (GitHub archive) is post-tag**. Do NOT archive vs-code-personal-os before v0.3.0 is pushed and the release is published.
9. **Halt on any of**: G1 failure on rev 2 signature; test failure that can't be fixed without architecture change; mcp.json merge logic ambiguity; conflict that requires a user design decision.
10. **Final report**: list the 16 commits on the feature branch, the merge commit SHA on main, the v0.3.0 tag SHA, the GitHub release URL. Include verification artifacts (test counts, smoke output, verifier output).

---

## 18. Appendix — Forge session artifacts

- Approach plan (Claude general-purpose agent, 1020 lines): `/tmp/forge-approach-merge-plan.md` (ephemeral; not committed)
- Codex challenger output: `/tmp/codex-merge-YunCKRGUSv/challenger.md` (ephemeral; key findings folded into §3 refinements)
- Gemini analyst output: `/tmp/codex-merge-YunCKRGUSv/gemini-analyst.md` (ephemeral; key recommendations folded into §3-§6)
- Forge session ID: TBD (created by WP-01b)
- This document: `docs/plans/2026-05-18-personal-os-merge-design.md`

— END —
