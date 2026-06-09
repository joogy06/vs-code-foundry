# vs-code-foundry — repo history

Tracks all changes and decisions. New session at the bottom.

**Project**: vs-code-foundry
**Created**: 2026-05-11
**Purpose**: Standalone agentic workflow for VS Code + GitHub Copilot. Equivalent of Claude Code's forge → bob → alf → pa cascade, using Copilot's native customization primitives.

---

## 2026-05-22 → 2026-05-29 — VS Code 1.121 followups + cascade self-review + @testbed forge cycle (in flight)

Long single-thread session bridging v0.3.4 doc-only followups, a full cascade architecture self-review, and a forge cycle for the proposed `@testbed` persona + `testbed-server` (third MCP server) for v0.4. Date stamps moved across the session as it ran; treat range as one continuous narrative.

**v0.3.4-followups branch shipped (PR #8 open):**

| What | Where |
|---|---|
| `agents/forge.agent.md` — mermaid output guidance in Step 4 (#34 — VS Code 1.121 ships built-in `Mermaid Markdown Features` extension) | Persona body |
| `agents/bob.agent.md` — "Autonomy: Claude-agent permission settings (VS Code 1.121+)" section recommending `github.copilot.chat.claudeAgent.allowAutoPermissions`, explicitly NOT recommending `allowDangerouslySkipPermissions` (#25) | Persona body |
| `INSTALL.md` — "Autonomy modes" subsection (#25), Q2 NOTE block about `--with-personal-os` + skipped workspace install limitation (#21), "Known interactions" section with Claude Code agent name collision remediation + April-2026 terminal r/w security boundary (#20 + #33) | Workspace docs |
| `installer/install-foundry.py` — post-install INFO block when `--with-personal-os` ON + workspace install skipped, explaining `@kit` appears but tools fail until workspace MCP wiring is in place (#21) | Installer |
| `AGENTS.md` — new `## Project HARD-RULEs` section (R4 ≤40 combined tool cap; R6 no direct push to main in multi-author setup) per session-start hard-rule scan | Project conventions |
| `tasks.md` — added #24–#34 from VS Code 1.121 / Copilot April-2026 release review (AHP / BYOK / `VSCODE_AGENT` / OTel / mermaid / terminal r/w security) | Backlog |

55/55 foundry-server tests pass; no behavior changes; doc-only batch. Commit `fa61479` on `feature/v0.3.4-copilot-1.121-followups`; PR #8 open against main.

**Post-v0.3.3 docs catch-up shipped to main (commit `26a206f`):**

PROJECT.md (+1 row documenting `~/.copilot/agents/*.agent.md` v0.3.3 install path), session_control.md (Active Sessions flipped to idle + 5 new history rows v0.3.1/v0.3.2/v0.3.3/post-ship), history.md (the 2026-05-21 entry covering the win11-laptop smoke). These were uncommitted in the working tree from the v0.3.0–v0.3.3 release flurry and finally landed on main this session.

**Branch pruning:**

Local: deleted `feature/v0.1.2-codex-bundle`, `feature/v0.1.3-cleanup-bundle`, `feature/v0.2.0-ms-agent-skills-alignment` (all merged via PR #1/#2/#3). Remote: deleted same three plus `feature/v0.3.0-personal-os-merge` (PR #4). `feature/v0.3.2-windows-python314-compat` + `feature/v0.3.3-agents-copilot-path` were already auto-pruned by GitHub on PR merge. v0.3.1 has no surviving branch — only the tag — which matches the v0.3.1 release notes. End state: 2 local (main + `feature/v0.3.4-copilot-1.121-followups`), 3 remote (main + same feature + HEAD). All deleted commits remain reachable via release tags.

**Cascade architecture self-review (2026-05-23, full-flow read):**

Out-of-band Hermes session read all 6 personas + AGENTS.md (R1–R13 + new Project HARD-RULEs) + `foundry_server.py` + `progress/contract-map.yaml` + `personal-os/` subtree against stated intent and against sibling internal-rnd's enforcement engine. Output: [`docs/reviews/2026-05-23-cascade-architecture-review.md`](docs/reviews/2026-05-23-cascade-architecture-review.md) (14 KB), 13 gaps V1–V13, 9 filed as tasks #35–#43 (V9 → #33 already filed; V12 → #7 already filed; V10/V11/V13 bundled into #43).

Defining finding: **this fork dropped internal-rnd's entire enforcement engine** — no `gates.py`, no `claims.py`, no dual-verdict, no `.ledger/`; all persona hard rules are prose; `progress/contract-map.yaml` + `.sig` are HMAC-signed but read/verified by NOTHING in this repo. Vestigial of internal-rnd's pattern, never wired. A signed artifact nothing verifies implies integrity the system doesn't enforce.

Top moves filed:
- **#35 (HIGH)** — decide contract-map fate: wire a real verify step (gives the fork one genuine mechanical gate, partially closes V1) OR delete + document prompt-discipline-only posture
- **#36 (MEDIUM)** — efficacy-telemetry rollup on existing `actions.jsonl` substrate (makes "triple-model coverage is the value-add" claim falsifiable; substrate already exists, only rollup layer missing)
- **#37 (MEDIUM)** — `windows-latest` CI job (Windows is where bugs keep surfacing: cp1252 #22, py3.14 v0.3.2, WinError 1314 #18, datetime.utcnow v0.3.2 — yet the only platform CI EXCLUDES)
- **#38** — independent verification pass on bob's COMPLETE/PARTIAL/FAILED self-report (auto-alf-handoff or `foundry_verify` MCP tool)
- **#39** — SAST/secrets gate on bob-generated code (port internal-rnd's `scripts/secrets-scan.{sh,py}` + bandit/semgrep)
- **#40 (HIGH, keystone)** — no mechanical enforcement floor; minimum-viable-floor sequence = wire #35 + #38 + #39, re-evaluate after
- **#41** — autonomy fully delegated to IDE host; foundry has no backstop of its own (folds with #33 INSTALL.md Security section)
- **#42** — fork drift cadence: internal-rnd rigor advances asymmetrically; treat `cross-repo-review.md` Outbound entries as a monthly pollination cadence
- **#43** — bundled minor: V10 personal-os→foundry "read-only" SQLite mode=ro not enforced; V11 VERSION constant hand-synced across `foundry_server.py:34` + `install-foundry.py` (drift acknowledged in v0.1.2 notes); V13 bob has no `.bob-checkpoint.md` resume protocol

Trade-off is reasonable for a Copilot fork (more legible — bob.agent.md 172 lines vs internal-rnd's 573; better platform maturity — CI, Windows hardening, MCP spec conformance) but cascade correctness now rests entirely on prompt discipline + IDE host safety. The review uses THIS repo's additive alf formula (Impact + Exposure + Urgency − Effort), not internal-rnd's multiplicative one — scoring methodology cited inline.

**@testbed forge cycle (in flight, paused at section 2 approved):**

User requested a polymorphic contract-verification persona for VS Code's new browser-agent tools (VS Code 1.121 `screenshotPage` / `clickElement` / `runPlaywrightCode` gated by `workbench.browser.enableChatTools`). After the routing options were explored, scope settled on: dedicated `@testbed` persona (7th in the cascade) + dedicated `testbed-server` (3rd MCP server, mirrors personal-os-server precedent per R13). Forge cycle invoked with full triple-model design pass:

- 3 Claude approach agents (persona body + modality dispatch / cascade integration / MCP tool surface) — all returned complete partial designs
- Claude challenger — verdict NEEDS-REWORK, 4 CRITICAL findings (tool budget collapses next iteration; dev-server auto-start = production-detonation risk; auto-fix re-loop bypasses @forge; stale ledger artifacts falsely trigger)
- Codex challenger (GPT-5.5) — verdict NEEDS-REWORK, 3 CRITICAL findings (no explicit loop termination; dev-server startup side-effectful and underspecified; auto-delegation fires on stale `.design-ledger`)
- Gemini analyst — 8 areas of research grounding (bi-directional contract testing best practices 2026, visual-diff false-positive sources, browser-agent surface limitations, schema-drift mitigation, dev-server lifecycle patterns from Playwright `webServer`, loop-termination via monotonic gates, multi-modality "router pattern" anti-patterns, persona-body length / "lost-in-the-middle")

Convergence pause presented to user; three decisions made:

1. **Phase 1 scope re-cut: B+C+D only** (Functional UI / Behavioral script-CLI / Structural) — modality A (visual pixel-diff) deferred to v0.5; stdlib-only constraint blocks PIL/numpy
2. **Loop shape: terminal testbed** — bob's only response after testbed reports is "surface to user" OR (user-approved) "re-run last WP + one explicit recheck". No auto-fix re-loop.
3. **Tool surface: separate `testbed-server`** — 3rd MCP server, mirrors personal-os-server (R13). Combined ≤40 cap: ~15 (foundry) + 14 (personal-os) + ~6 (testbed) = ~35/40. Frees foundry-server budget for Phase 2/3 testbed expansion.

Plus implicit gates: HMAC freshness check on ledger artifacts (uses existing `.forge/session.key` and `.sig`); dev-server policy = explicit opt-in via `testbed.server` block in `.vscode/settings.json` + URL allowlist (localhost / 127.0.0.1 / *.test) + production-env refusal.

Forge sections 1 (Goal) and 2 (Approach) presented and user-approved. Sections 3-9 (Components / Data flow / Error handling / Testing / Performance / Open questions / WP plan) **deferred to next session**. Work-in-progress checkpoint preserved at [`docs/plans/2026-05-23-testbed-design-WIP.md`](docs/plans/2026-05-23-testbed-design-WIP.md) so the next session doesn't re-spawn the triple-model team. Filed as task #44 (forge cycle continuation) and #45 (testbed-server implementation, v0.4 target).

**Tags shipped this date range**: none (v0.3.4 in PR #8 not yet merged).

---

## 2026-05-21 — v0.3.x post-ship Windows install diagnostic

User performed first Windows install of the v0.3.x line on win11-laptop. v0.3.1 install completed functionally (foundry-server smoke PASS, all 7 personal-os smoke assertions PASS) but the personal-os smoke runner crashed on its report-printing loop with `UnicodeEncodeError` (Windows cp1252 console encoding can't render em-dashes in log lines). v0.3.2 fix shipped same session. Subsequent diagnostic uncovered v0.3.3 (agent persona files weren't reaching `~/.copilot/agents/` for user-level-only installs — they only landed at `~/.vs-code-foundry/agents/` which VS Code Copilot doesn't auto-scan).

**Three patches shipped 2026-05-18 (same day as v0.3.0):**

| Tag | What | Tests |
|---|---|---|
| v0.3.1 | `install-foundry.cmd` sentinel-based fallback to direct Python when `.ps1` blocked by ExecutionPolicy / AppLocker / WDAC / CLM / GPO / Zone.Identifier. New `-NoPowerShell` opt-out flag. 8 PS→Python arg translations in `:try_python_direct` branch. R1 hardening preserved. | 89 (76 + 13 new `TestWindowsFallback`) |
| v0.3.2 | `smoke_runner.py` reconfigures `sys.stdout/stderr` to UTF-8 with `errors="replace"` at startup (CLM-tolerant `Set-Content` for the sentinel write in .ps1 already). `install-foundry.py` passes `PYTHONIOENCODING=utf-8` in smoke subprocess env (defense-in-depth). All 3 `datetime.utcnow()` sites in `install-foundry.py` replaced with `datetime.now(timezone.utc)` (Python 3.14 deprecation). CHANGELOG also backfilled missing `[0.3.1]` section that was silently dropped on the v0.3.1 ship commit. | 95 (89 + 6 new `TestPython314Compat`) |
| v0.3.3 | `install_agents()` now deploys persona files to BOTH `${foundry_home}/agents/` (bookkeeping; read by personal-os-server's persona-zoo enumerator) AND `~/.copilot/agents/` (MS-standardized user-level Copilot Chat auto-discovery path, parallel to v0.2.0's `~/.copilot/skills/`). Pre-v0.3.3, user-level-only installs (workspace=n) silently failed: persona files were on disk but Copilot Chat couldn't see them. | 98 (95 + 3 new `TestAgentsCopilotDiscoveryPath`) |

**2026-05-21 diagnostic findings on win11-laptop (no code change required for these):**

1. **`WinError 1314` symlink** — expected behavior; documented Windows Developer-Mode-required path. Installer's existing `try / except OSError` catches it, emits warning, continues. Foundry works via the new `~/.copilot/skills/` path regardless. Already handled in v0.2.0; reconfirmed correct in v0.3.x.
2. **`@kit` discoverable but tools nonfunctional** — user ran installer with `Install to current workspace? n`. Persona files reached `~/.copilot/agents/` after v0.3.3 manual copy + reload, so `@kit` appeared in `@` autocomplete. But the `kit_*` tools (14 of them) require `personal-os-server` to be registered in some workspace's `.vscode/mcp.json` — which the workspace-skip install never deployed. Documented user-facing guidance: re-run installer with `-WorkspacePath <some_dir>` to wire up MCP registration.
3. **Persona name dupes from `~/.claude/agents/`** — VS Code Copilot scans both `~/.copilot/agents/` and `~/.claude/agents/` per MS Agent Skills spec. User's win11-laptop has Claude Code installed with `alf.md` + `bob.md` + `evo.md` + `pa.md` + `wiki.md` at `~/.claude/agents/`, three of which (alf/bob/pa) collide with foundry's persona names. Three remediation options documented (move Claude agents aside / delete the 3 colliding / live with it). Not a foundry bug — expected MS-standard cross-source visibility.
4. **`docs/models.md` was committed in WP-00 pre-flight (`f22c778`)** as `docs/models.md` (parked since 2026-05-11) — was untracked at session start, got committed before subtree-add. Retarget decision still pending.

**Carry-over to next session**:

- Real-machine v0.3.3 install validation on win11-laptop (re-run `install-foundry.cmd -Yes -PrefixPath %USERPROFILE%\.vs-code-foundry`; confirm 6 personas in `~/.copilot/agents/`; reload VS Code; confirm `@`-list shows all 6). Then workspace-install round (`-WorkspacePath C:\dev\vs-code-foundry`) to wire `kit_*` tools.
- Personal-os Phase 2 (Windows-hardened `install-personal-os.{cmd,ps1}` + Startup-folder shortcut) — still queued.
- Personal-os Phase 3 (foundry-side `@pa` cross-workspace surface — emit status files, `pa_inbox_list` tool) — still queued; unblocks KIT outbox/inbox.
- Drop v0.1.x backward-compat symlink (`~/.vs-code-foundry/skills/vs-code-copilot-foundry`) — planned for v0.3.x → revisit after stable on win11.
- Consider auto-cleanup or guidance for the Claude Code agent name collision in INSTALL.md.

**Tags shipped this date range**: v0.3.0, v0.3.1, v0.3.2, v0.3.3.

---

## 2026-05-18 — v0.3.0: vs-code-personal-os merged in (subtree, full history preserved)

vs-code-personal-os/main (6 commits, v0.1 KIT shipped 2026-05-12) subtree-merged under `personal-os/`. `kit.agent.md` hoisted to `agents/` (6 personas total). `.forge/` session material re-generated fresh at root (rev 2 will be foundry-wide, both servers, 6 personas). R-rules reconciled to R1-R13 (foundry R1-R11 + personal-os-only R12 anti-over-engineering carve-out + new R13 two-server topology). Two-MCP-server topology ships by default. Source repo `joogy06/vs-code-personal-os` archived (tombstone period: README banner + pinned issue, then archive).

**Forge cycle:**
- Approach agent (Claude 1020-line plan) + Codex challenger (4 must-fixes) + Gemini analyst (3 best-practice refinements). All three reviews integrated.
- Codex found: foundry's untracked `docs/models.md` (handled in pre-flight, WP-00); `kit.agent.md` HARD-RULE #1 needed rewrite (now allows writes to own subtree); `FOUNDRY_HOME` env symmetry on foundry-server mcp.json entry; 4-case mcp.json merge logic in installer.
- Gemini recommended: installer fail-fast on legacy `~/.vs-code-personal-os/`; tombstone period before GitHub archive; least-privilege persona allowlist (kit only in foundry + forge allowlists, NOT bob/alf).

**Bob delivered 16 WPs across `feature/v0.3.0-personal-os-merge`:**

- **WP-00** (`f22c778` + pre-merge `e235bfc`) — Pre-flight: foundry's untracked `docs/models.md` parked + personal-os 2026-05-16/-18 session notes captured before merge.
- **WP-01** (`bda976a`) — `git subtree add --prefix=personal-os personal-os-src main` (no squash). 6 commits visible; full history preserved.
- **WP-01b** (`585a524`) — Fresh root `.forge/session-id` + `session.key` (chmod 0600) for rev 2 contract map.
- **WP-02** (`2b08be5`) — `git mv personal-os/agents/kit.agent.md agents/kit.agent.md`. Root `agents/` now ships 6 personas.
- **WP-03** (`04d4f43`) — Merged `.gitignore`, folded personal-os T001-T003 `remote_claude.md` threads inline as historical block.
- **WP-04** (`458b448`) — `install-foundry.py`: `--with-personal-os` (default ON), `--migrate-legacy`, `_detect_legacy_personal_os()` fail-fast, `install_personal_os_server()`, 6-placeholder `_customize_mcp_template()`, 4-case mcp.json merge. `templates/.vscode/mcp.json` rewritten for two-server registration. +3 tests in `test_foundry_server.py` (now 33).
- **WP-05** (`9a7a262`) — `installer/install-personal-os.py` shim delegating to `install-foundry.py --with-personal-os` + template sync.
- **WP-07** (`68886dc`) — `AGENTS.md` reconciled to R1-R13 — kept under 400 lines (R10).
- **WP-09** (`57fc419`) — `personal-os-server/tools/registry.py` persona-zoo collapses to single-dir under `${FOUNDRY_HOME:-~/.vs-code-foundry}/agents/`; `kit.agent.md` HARD-RULE #1 rewritten to allow writes to its own subtree; foundry + forge persona `agents:` allowlists gain `kit` (bob + alf unchanged per Gemini's least-privilege recommendation); `pa.agent.md` coexistence note added. +1 test for `FOUNDRY_HOME` env override (43 personal-os tests total).
- **WP-08** (this commit) — Root doc reconciliation (PROJECT / README / INSTALL / tasks / history / session_control / index / CHANGELOG / cross-repo-review). All root files <400 lines (R10).
- **WP-10..WP-16** — Remaining WPs: WP-10 audit (no-op marker), WP-11 templates, WP-12 docs/architecture+conventions+CONTRIBUTING, WP-13 personal-os subsystem README marker, WP-14 end-to-end smoke gate, WP-15 rev 2 contract map generation, WP-16 release ceremony (PR → main merge-commit → v0.3.0 tag → GitHub release).

**Test inventory:**
- `foundry-server/tests/test_foundry_server.py` — 30 → 33 (+3 for two-server mcp.json validation in WP-04)
- `personal-os/personal-os-server/tests/test_personal_os_server.py` — 42 → 43 (+1 for `FOUNDRY_HOME` env override in WP-09)
- Combined: **76 tests**. Documented combined invocation in root AGENTS.md "Build / test / lint" section.

**Files**: see `git log v0.2.0..v0.3.0 --oneline` (16+6 commits = 22 visible in main; subtree commits land via the merge-commit per `git subtree add` semantics).

---

## 2026-05-11 — Repo created (forked from internal-rnd R&D)

**Trigger:** user wanted a VS Code Copilot equivalent of the Claude Code agentic flow, with full multi-model orchestration (Opus 4.7 / GPT-5.4 / Gemini 3.1 Pro). Initial R&D happened in `/path/to/internal-rnd/` on a branch `vs_code_foundry`. Mid-session, the user clarified that vs-code-foundry must be a **standalone fork** — separate private repo, no coupling to Claude Code, never modifies `~/.claude/`.

**Outcome (single 6-7 hour autonomous build session):**
- 3 commits on `joogy06/vs-code-foundry` (PRIVATE)
- Tagged `v0.1.0` (initial) and `v0.1.1` (Windows installer + docs move + cross-platform fix)

**v0.1.0 — initial commit `85621ef`:**
- 5 custom Copilot personas at `agents/{foundry,forge,bob,alf,pa}.agent.md` (~700 LOC)
- `foundry-server/foundry_server.py` — Python stdlib MCP server, ~1080 LOC, MCP spec 2025-11-25, 15 surfaced tools (16 with hidden `foundry_claude` bridge), Tasks primitive, sampling, 3 resource families (`foundry://config`, `foundry://agents/<name>`, `foundry://design/<file>`)
- `foundry-server/tests/test_foundry_server.py` — 19 unit tests across 9 classes, all pass in ~4 seconds
- `skills/vs-code-copilot-foundry/` — parent SKILL.md + 8 references (3 fleshed: multi-model.md, mcp-tools-spec.md, setup-vscode-chat.md; 5 stubs deferred to v1.1)
- `templates/` — workspace assets (AGENTS.md, .vscode/mcp.json with `servers` key, .github/copilot-instructions.md, .github/agents/README.md)
- POSIX installer (install-foundry.sh + .py + verify-foundry-setup.sh)

**v0.1.1 — `547567f` (Windows installer + cross-platform fix) + `757e8a0` (docs move):**
- `installer/install-foundry.cmd` — Windows entry point. Enterprise-hardened: NO `-ExecutionPolicy Bypass`, NO dot-source, NO `-Command`. Uses `-NoProfile -NonInteractive -File`. Prefers `pwsh.exe` (PowerShell 7+); falls back to `powershell.exe` (5.1). Detects Zone.Identifier ADS and prints 3-option remediation.
- `installer/install-foundry.ps1` — rewritten with CmdletBinding + named parameters (-PrefixPath, -WorkspacePath, -EnableClaudeBridge, -SkipSmoke, -Yes). Uses call operator `&` for Python invocation (never dot-source). Tries `python` / `python3` / `py` in order.
- `installer/verify-foundry-setup.cmd` + `verify-foundry-setup.ps1` — Windows port of the .sh verifier. 9 G-checks (foundry home, server, 5 personas, config.json, skill family, Python, optional CLIs, Claude bridge state, MCP smoke).
- `.gitattributes` — line ending normalization (LF for code, CRLF for .cmd/.bat/.ps1).
- `install-foundry.py` workspace mcp.json customization — uses `sys.executable` for `command` and absolute server path for `args`. Solves the `python3`-not-on-Windows trap.
- `docs/design.md`, `docs/spec-review.md`, `research/2026-05-11/{01..05}-*.md + foundry-server-sketch.md` — moved from internal-rnd to this repo as canonical R&D record.

**Design decisions captured in `docs/design.md`:**

1. **Standalone fork** — installs to `~/.vs-code-foundry/`, not `~/.claude/`. Works without Claude Code.
2. **5 full personas** — not thin wrappers around Claude Code agents. Independent evolution.
3. **Single-file Python stdlib MCP server** — mirrors `pa-server` pattern; no pip deps.
4. **`tools.tasks: true` AND top-level `tasks: {}`** — declared both shapes in `initialize` response per spec review M3 (capability shape is research-grade; let client pick).
5. **Optional Claude bridge** — `foundry_claude` MCP tool is OFF by default. Only mechanism that touches Claude CLI; subprocess only, never reads `~/.claude/` files.
6. **Display-name model strings** — `'Claude Opus 4.7 (anthropic)'` not `'claude-opus-4-7'`. Portable across Copilot platforms.

**Spec review** (`docs/spec-review.md`) **— APPROVED with 3 MODERATE issues, all addressed in v0.1.0/v0.1.1:**

- M1: `~/.claude/agents/*.agent.md` discovery is UNVERIFIED — moot in fork architecture; install to `.github/agents/` (workspace) and `~/.copilot/agents/` (user) instead
- M2: tool count is 15 not 12 (foundry_task_* expands to 4) — doc-only fix applied
- M3: `tools.tasks: true` shape unverified — foundry-server declares BOTH `tools.tasks: true` AND top-level `tasks: {}` and lets client pick

**Validation evidence:**

- Smoke test on isolated `/tmp/foundry-smoke`: initialize → protocol `2025-11-25`, tools/list → 15 tools (claude bridge hidden), foundry_health → ok=True with codex+gemini+claude backend reports
- Installer dry-run on `/tmp/foundry-install-smoke`: 14 PASS / 0 FAIL on `verify-foundry-setup.sh`
- 19/19 unit tests pass (~4 sec runtime)
- Linux regression after Windows installer fixes: mcp.json correctly has absolute Python path (`/bin/python3` here; will be `C:\Python\python.exe` on Windows)

**Separation from `internal-rnd-mirror` and `joogy06/agent-foundry`:**

- This repo created PRIVATE (verified via `gh api repos/joogy06/vs-code-foundry --jq '.private'` → `true`)
- Belt-and-braces guards added to `~/.claude/publish-config.json` — `_vs_code_foundry_separation_doc` field + new exclusions `skills/vs-code-foundry` and `skills/vs-code-copilot-foundry`
- Foundry content NEVER auto-published to `agent-foundry` (the existing public Claude Code skills repo)
- The local branch `vs_code_foundry` in internal-rnd has been DELETED (was never pushed to internal-rnd-mirror). Skill_factory `main` has only a 3-paragraph historical pointer to this repo.

**Total v0.1.0 + v0.1.1 line count:** ~8000 lines of Python + Markdown + Shell + PowerShell + JSON across all artifacts (server + tests + personas + skill family + templates + installer + docs + research briefs).

**What's deferred to v1.2 / v2:**

- 5 reference doc stubs (architecture, byok-setup, custom-agents-spec, setup-copilot-cli, troubleshooting) currently 4-line placeholders
- `foundry_design` coordinator script (v1 returns hint asking caller to do parallel codex+gemini manually)
- `foundry-cli` helper binary (`enable claude-bridge`, `redeploy --workspace`, `status`)
- Extract `foundry_jobs.py` / `foundry_skills.py` / `foundry_resources.py` from monolithic `foundry_server.py` if it grows past ~1300 LOC
- Real-VS-Code 1.107+ end-to-end smoke (requires actual Windows + VS Code install on user's machine)
- Thin VS Code extension wrapping foundry-server via `mcpServerDefinitionProviders` for one-click install (v2)
- Public-repo decision (currently PRIVATE indefinitely)

---

## 2026-05-12 — v0.1.2: Codex-verified bugfix bundle (F1 + F2 + F3)

**Trigger:** User had Codex GPT-5 deep-review the v0.1.1 code on 2026-05-11; the ballot reported 5 findings. After cross-cli-deliberation Gate-2 verification (orchestrator reproduced F2 and F3 live; F1 verified by inspection + AGENTS.md R1 cross-reference), 3 of the 5 findings were promoted to "must-fix for v0.1.2" and the design doc `docs/plans/2026-05-11-f1-f2-f3-bundle-design.md` was approved. F4 (Claude-skill dual-opt-in bypass in `foundry_health`) and F5 (`verify-foundry-setup.ps1` 227 > 200 lines) were explicitly deferred.

**Outcome — feature/v0.1.2-codex-bundle, 4 commits:**

- WP1 / commit 1 — **F2 (critical, foundry_codex fully broken)**: `JobManager.spawn` pre-wrote and closed `proc.stdin` inline, then the watcher's `proc.communicate()` raised `ValueError: I/O operation on closed file`. Fix: new `Job.stdin_data` field; the write moves to `_watch` via `communicate(input=...)`. Also tightened the no-stdin branch from `stdin=None` (inherited) to `subprocess.DEVNULL` — foundry-server runs over stdin/stdout JSON-RPC and child inheritance would corrupt the transport. New regression test `TestJobManagerStdin` direct-imports `JobManager` and runs `/bin/cat` with stdin (POSIX-only; deviates from the suite's ServerProcess pattern because the bug is in an in-process watcher thread — documented in the class docstring).
- WP2 / commit 2 — **F3 (moderate, local info-disclosure)**: `resources/read` for `foundry://agents/<name>` and `foundry://design/<file>` appended the URI suffix to a base path without containment check. `foundry://design/../../PROJECT.md` returned arbitrary workspace files. Fix: new module-level helper `_safe_resolve_under(base, untrusted_name)` rejects basenames containing path separators or `.`/`..`/`''`, then resolves and verifies containment via `Path.relative_to`. Both handlers route through it; the agent branch passes `f"{name}.agent.md"` (suffix appended before resolution) so even `foo/../bar` gets rejected by the separator check. 3 new tests in `TestResourceTraversal`: legit URI returns content, design `../../SECRET.md` returns error AND does not leak, agents `../config` returns error.
- WP3 / commit 3 — **F1 (critical, installer broken on hardened Windows)**: the PowerShell wrapper tries `python` / `python3` / `py` in order, but `install-foundry.py` required `python3` in PATH (`sys.exit(2)` on miss) AND the smoke-test plus one-click deeplink hardcoded the string `"python3"` as the subprocess command. Fix: use `sys.executable` (the interpreter that ran the installer) at all 3 sites — `check_prerequisites`, `smoke_test`, `print_one_click_deeplink`. Replaced the PATH check with `sys.version_info >= (3, 10)` on the running interpreter; record `sys.executable` in `tools["python"]`. Side-fix: `test_foundry_server.py` had the same bug pattern in 2 places (`ServerProcess.__init__` + `test_initialize_declares_required_capabilities`); both now use `sys.executable` so the test suite is portable to Windows. NOT fixed: `foundry_server.py:758` (foundry_design coordinator subprocess) — that code path is unreachable in v0.1.x (no `coordinator_design.py` shipped) and fixing it expands scope past the design's non-goal.
- WP4 / commit 4 — **Version bump + docs**: `VERSION = "0.1.0"` -> `"0.1.2"` in `foundry-server/foundry_server.py:34` AND `config["version"] = "0.1.0"` -> `"0.1.2"` in `installer/install-foundry.py:144`. history.md (this entry) and tasks.md updated.

**Pre-existing version drift, acknowledged:** git tags `v0.1.0` and `v0.1.1` exist on the repo, but the code-side `VERSION` constant + installer `config["version"]` were never bumped past `"0.1.0"`. This session jumps directly to `"0.1.2"` rather than retroactively walking through `"0.1.1"` — the design called this out explicitly and bob did NOT try to backfill. Future maintainers should bump the code-side version at the SAME commit that creates a release tag.

**Behavior change worth flagging (F2 side-effect):** the no-stdin path's child stdin is now `subprocess.DEVNULL` instead of inherited from the parent. None of the existing 23 tests assert stdin-inheritance, and no current code intentionally inherits stdin into a child (foundry-server is itself a JSON-RPC server reading stdin — inheriting that into subprocesses would have been a transport-corruption bug waiting to fire). Future code that DOES want to inherit parent stdin would need to add an explicit `stdin=None` opt-in.

**Test count:** 19 (pre-WP1) -> 20 (post-WP1, +F2 regression) -> 23 (post-WP2, +3 F3 regressions). All 23 pass in ~4.5 sec.

**Verification evidence:**
- `python3 -m unittest discover -v` in `foundry-server/`: 23/23 pass
- Manual F1: `python3 installer/install-foundry.py --yes --prefix /tmp/foundry-f1-test-* --skip-smoke` succeeds; output shows `python: /bin/python3 (3.12.12)` and the one-click deeplink contains `/bin/python3` (absolute), not the string `python3`
- Manual F2: `TestJobManagerStdin.test_spawn_with_stdin_completes` repros the bug under old code (status=failed, ValueError in stderr), passes under fix (status=succeeded, exit_code=0, output contains "hello foundry")
- Manual F3: stdin-fed `resources/read` for `foundry://design/../../PROJECT.md` returns `{"error": "Design not found: ../../PROJECT.md"}`; legit `foundry://design/real.md` returns the file content. No leak in either case.

**PR:** opened on `feature/v0.1.2-codex-bundle`; user reviews and merges manually (per design — no auto-merge).

**Out of scope for v0.1.2 (still tracked, separately):**

- F4 — `foundry_health` always reports `claude` backend probe even when `read_claude_skills: false` + `enable_claude_bridge: false`. Metadata-leak severity; deferred.
- F5 — `verify-foundry-setup.ps1` is 227 lines, over the 200-line cap in AGENTS.md R10. Cosmetic; will be handled by either an R10 amendment to 250 or a refactor pass.

---

## 2026-05-13 — v0.1.3 cleanup bundle (F4 + F5 + F6 deferred items)

**Trigger:** close out the three deferred items from the Codex GPT-5 review on 2026-05-11. All small. All independently verified at review time. Direct execution — no forge cycle (per CLAUDE.md SIMPLE routing rule), but a design doc was written for the artifact record at `docs/plans/2026-05-13-v013-cleanup-design.md`.

**Note on the prior tasks.md F4 description**: the v0.1.2 release prep added a tasks.md entry for F4 with an INCORRECT description (talked about `_check_cli("claude")` running too eagerly — that's not what the code does; `_check_cli` is gated on `enable_claude_bridge`). The actual Codex F4 was about `SkillRegistry` reading `~/.claude/skills/` whenever the config flag was true, bypassing the dual-opt-in. This bundle fixed the REAL F4 (matching the original Codex ballot). The tasks.md description has been corrected in the same WP4.

**WP1 — F4 (Codex moderate): `foundry_health` bypasses Claude-skills dual-opt-in.**
- `SkillRegistry.__init__` no longer takes `read_claude_skills` — that was the source of the bypass.
- `SkillRegistry.list()` gains `include_claude: bool = False` per-call parameter.
- `foundry_skill_list` enforces dual-opt-in at the call site: `bool(params.include_claude) AND bool(config.read_claude_skills)`.
- `foundry_health` calls `self.skills.list()` with defaults → only foundry skills counted.
- `main()` drops the `read_claude_skills=` construction arg.
- Regression: new `TestClaudeSkillsDualOptIn` class with 4 tests (full matrix of config × per-call params). Uses `HOME=tmpdir` so it never touches the real `~/.claude/`.
- 27/27 tests pass (was 23 from v0.1.2 + 4 new).

**WP2 — F5: relax R1 PowerShell line cap.**
- AGENTS.md R1 row updated: 200 → 250 lines, OR 200 if the script has conditional logic / function definitions / non-trivial loops.
- Explicit carve-out for read-only verifiers / installers that are mostly `Write-Host` formatting.
- `verify-foundry-setup.ps1` (227 lines, no complex flow) is now under the cap. No code change required there.
- The rule now honestly describes its intent (complex flow control in PS, not cosmetic length).

**WP3 — F6: foundry_design coordinator hardcoded `"python3"`.**
- `foundry-server/foundry_server.py:758-761` changed `cmd[0]` from `"python3"` to `sys.executable`. Same fix as F1 in the installer.
- Currently a dead code path in v0.1.x (the coordinator script doesn't ship; `if coordinator.exists():` always falls through). Fixed proactively so F1's bug doesn't resurface when the script lands.
- Post-fix grep confirms: no live-code uses of the literal `"python3"` string remain anywhere (only comment mentions).

**WP4 — release prep.**
- `VERSION = "0.1.3"` in `foundry-server/foundry_server.py:34`.
- `"version": "0.1.3"` in `installer/install-foundry.py:154` (the `write_config` payload).
- AGENTS.md R7 stale test count updated: "19 unit tests" → "27 unit tests (as of v0.1.3)".
- tasks.md updated: F4 description corrected; F4/F5/F6 marked done.
- history.md updated with this entry.

**Verification evidence:**
- `python3 -m unittest tests.test_foundry_server -v` in `foundry-server/`: 27/27 pass.
- `grep -n '"python3"' foundry-server/foundry_server.py installer/install-foundry.py foundry-server/tests/test_foundry_server.py`: only comment-mentions remain, no live code.
- VERSION bumps verified: `grep VERSION foundry-server/foundry_server.py installer/install-foundry.py` shows `0.1.3` in both.

**PR:** opened on `feature/v0.1.3-cleanup-bundle`; user reviews and merges manually. Bundle is small enough to land directly without bob (per CLAUDE.md SIMPLE routing). No Windows handover round needed for this bundle — changes are POSIX-friendly Python + markdown only (no `.cmd` / `.ps1` touched).

**Deferred / still tracked:**
- PowerShell 7.6 `Split-Path -LiteralPath ... -Parent` regression — small upstream PS issue worth filing; not foundry's problem to fix.
- tasks.md #7 (foundry_design coordinator script itself), #2-6 (skill reference stubs), #8 (foundry-cli helper), #9 (server module split), #10 (VSIX wrapper), #11 (CI), #12 (CHANGELOG), #13 (PS signing), #14 (public-repo decision), #15 (user feedback).

---

## 2026-05-15 — v0.2.0: Microsoft Agent Skills alignment

**Trigger:** Microsoft announced [Agent Skills in Visual Studio](https://devblogs.microsoft.com/visualstudio/agent-skills-in-visual-studio/) on 2026-05-13 (Insiders), standardizing on the agentskills.io spec — the same spec Foundry adopted in v0.1.x. MS Copilot auto-discovers skills from four canonical paths: `.github/skills/`, `~/.copilot/skills/`, `~/.claude/skills/`, and `~/.agents/skills/`. Foundry's v0.1.x global path `~/.vs-code-foundry/skills/` was off-standard — foundry's skill family was NOT auto-discovered by VS Copilot natively, forcing users through the `foundry_skill_invoke` MCP call. This bundle relocates to the standard, adds a workspace-level `.github/skills/` scaffold, and refreshes documentation to reflect the alignment.

**Three locked design decisions (orchestrator-proposed, user-approved at design-approval gate):**

1. **Backward-compat strategy: migrate + symlink (option C).** Installer creates the new path as canonical home; replaces existing v0.1.x directory with a symlink to the new location; idempotent on re-runs. Rationale: hard relocate (A) breaks setups silently; dual-read (B) leaves foundry-server carrying two paths forever. C is the cleanest single-source-of-truth migration. Symlink is temporary — removable in v0.3.x.
2. **AGENTS.md R2 wording: update (option B).** Kept R2's content (foundry-server still gates Claude-skills enumeration behind dual-opt-in, F4 fix intact), but reframed to clarify it's about foundry-server's posture, not a universal claim about `~/.claude/skills/` being off-limits to the broader Copilot ecosystem (which natively auto-discovers it per MS).
3. **Workspace `.github/skills/` scaffold: yes.** Installer drops a small README explaining the layout, paths, and how it relates to `.github/agents/`.

**Outcome — `feature/v0.2.0-ms-agent-skills-alignment`, 6 commits (one per WP1-6) + WP7 git ceremony:**

- **WP1** — `foundry-server/foundry_server.py`: `SkillRegistry.foundry_skills_root` renamed to `copilot_skills_root`, hardcoded to `Path.home() / ".copilot" / "skills"`. `foundry_home` argument kept on the signature for compat but no longer consulted for skill enumeration. `source` tag flips from `"foundry"` to `"copilot"`. Tool description for `foundry_skill_list` updated. Design doc landed in same commit.
- **WP2** — `foundry-server/tests/test_foundry_server.py`: new `TestSkillRegistryPathStandardization` class with 3 tests (reads from copilot path, does NOT read from v0.1.x path, dual-opt-in invariant unchanged). Existing `TestSkillRegistry` and `TestClaudeSkillsDualOptIn` fixtures updated to plant under `<HOME>/.copilot/skills/` with `HOME=tmpdir` isolation. 27 → 30 tests pass.
- **WP3** — `installer/install-foundry.py`: `install_skills()` renamed to `install_skill_family()` and rewritten — installs to `~/.copilot/skills/`, creates backward-compat symlink at the v0.1.x location, migrates pre-existing directories to symlinks. All symlink calls wrapped in `try / except OSError` for Windows (without Developer Mode + non-admin, symlink creation fails; we warn and continue). New `install_workspace_skills_scaffold(workspace)` helper called after `install_workspace`. New `WORKSPACE_SKILLS_README_TEMPLATE` constant as a defensive fallback.
- **WP4** — templates: new `templates/.github/skills/README.md` (33 lines) deployed by the new scaffold helper. `templates/.github/agents/README.md` updated with a "Sibling: `.github/skills/`" section + refreshed See-also links (now point to `~/.copilot/skills/...` not `~/.vs-code-foundry/skills/...`).
- **WP5** — docs: PROJECT.md (Tech Stack row, Components table, new "Relationship to Microsoft Visual Studio Agent Skills" subsection, Configuration table addition, stale 19-test count refreshed to 30); README.md (new "Microsoft Agent Skills alignment" paragraph in intro + updated "What goes where" table); AGENTS.md R2 (table rewrite + new clarifying paragraph + R7 test count refresh + "Build / test / lint" header refresh); CHANGELOG.md (new `[0.2.0] — 2026-05-15` section + bottom link rewrite); history.md (this entry); tasks.md (MS alignment marked done; F4-preserved called out).
- **WP6** — version bumps: `VERSION = "0.2.0"` in `foundry-server/foundry_server.py:34`. `"version": "0.2.0"` in `installer/install-foundry.py:154` (the `write_config` payload).
- **WP7** — git ceremony: 6 commits on `feature/v0.2.0-ms-agent-skills-alignment`; PR opened (NOT auto-merged); user does merge / tag / release cycle following the v0.1.2 / v0.1.3 pattern.

**Verification evidence:**

- 30/30 unit tests pass after WP1+WP2: `python3 -m unittest tests.test_foundry_server` reports `OK` in ~9 seconds.
- Manual installer smoke (Linux, fresh install): isolated `PREFIX` + `HOME` + `WORKSPACE`. After `--yes`: canonical at `<HOME>/.copilot/skills/vs-code-copilot-foundry/SKILL.md` (~11 KB content), legacy symlink at `<PREFIX>/skills/vs-code-copilot-foundry` → canonical, workspace scaffold at `<WS>/.github/skills/README.md` (~1.3 KB).
- Manual installer smoke (Linux, idempotent re-run): outputs `Backward-compat symlink already current` and `Workspace skills scaffold already present (left alone)`. No errors.
- Manual installer smoke (Linux, v0.1.x upgrade path): pre-populated `<PREFIX>/skills/vs-code-copilot-foundry/SKILL.md` with sentinel content, ran v0.2.0 installer. Output: `Migrating v0.1.x skill location: ... -> symlink`. After: legacy is now a symlink pointing at canonical; canonical contains the fresh v0.2.0 skill (sentinel was discarded as expected).
- `grep` verification: no leftover `foundry_skills_root` or `~/.vs-code-foundry/skills/` references in `foundry_server.py`.
- VERSION bumps verified: `grep VERSION foundry-server/foundry_server.py installer/install-foundry.py` shows `0.2.0` in both sites.

**F4 invariant preservation (explicit):** The v0.1.3 dual-opt-in fix is intact and re-tested. `TestClaudeSkillsDualOptIn`'s 4-case matrix still asserts `caller_param AND config_flag` gating. The new `TestSkillRegistryPathStandardization.test_skill_list_dual_opt_in_unchanged` adds a fresh 4-case re-verification specifically across the v0.2.0 path move. Both classes plant their own fake `<fake_home>/.claude/skills/` and never touch the real `~/.claude/`.

**Behavior change worth flagging:** `skill["source"]` field in `foundry_skill_list` response payloads changes from `"foundry"` → `"copilot"`. No current consumer in this codebase reads that field. Downstream MCP clients that parse it must update. Documented in CHANGELOG breaking-change-class section.

**Windows note:** symlink creation requires Developer Mode or admin. Installer wraps the symlink call in `try / except OSError`; on failure it emits a warning and continues. The new canonical location works regardless; the legacy symlink is purely convenience. Manual Windows validation deferred to a Windows handover round (`remote_claude.md` FYI entry will land alongside this bundle).

**PR:** opened on `feature/v0.2.0-ms-agent-skills-alignment`; user does merge / tag / release / handover-entry cycle following the v0.1.2 and v0.1.3 patterns (option C merge commit, `gh pr merge --merge`, tag + GitHub release notes, `remote_claude.md` REPLY entry).

**Out of scope for v0.2.0 (still tracked):**

- VSIX wrapper to mirror MS's Insiders skills panel (still tasks.md #10, deferred — v2 territory).
- Submitting foundry skills to `github/awesome-copilot` (premature; SKILL.md families need to mature first).
- Enumerating `~/.agents/skills/` from foundry-server (MS-listed but lower-traffic; let MS Copilot pick those up natively if anyone uses them).
- Renaming the skill family from `vs-code-copilot-foundry` to something shorter (separate concern, would break URL/path references in the wild).
- Removing the backward-compat symlink (deferred to v0.3.x once enough time has passed for hand-coded path consumers to migrate).
- PowerShell 7.6 `Split-Path` upstream bug (still deferred — separate from foundry).
- Schema-validating one SKILL.md from the family against the published agentskills.io schema as part of installer smoke (flagged for tasks.md).

---

## 2026-05-16 — Post-merge wrap + adjacent skill-publish workstream

**v0.2.0 release cycle closed** (orchestrator-side, after bob's WP1-7 landed):

- PR #3 merged via `gh pr merge 3 --merge` → merge commit `d277eb1` on main; `v0.2.0` tag pushed; GitHub release published at https://github.com/joogy06/vs-code-foundry/releases/tag/v0.2.0.
- Handover ASK entry appended to `remote_claude.md` (commit `8741122`) — targets win11-laptop for real Windows symlink-path validation (tasks.md #18).
- Pre-push secrets-scan clean on both pushes (merge + handover).

**Adjacent workstream — windows-* skill audit + publish** (NOT vs-code-foundry but recorded here because it ran in the same session, drove the v0.2.0 motivation, and the foundry skill family's hazard documentation now sits alongside it on the published mirrors):

- Reviewed Microsoft's "Agent Skills in Visual Studio" announcement (Insiders, 2026-05-13). Confirmed our agentskills.io spec choice + the v0.2.0 relocation align cleanly. Full compare in `docs/plans/2026-05-15-v020-ms-agent-skills-alignment-design.md`.
- Alf-style audit of `~/.claude/skills/windows-cmd/` + `windows-powershell/` against `/path/to/dev07/smart-analyst-platform/feedback-loop.md` (rounds 1-3). Audit report at `/tmp/windows-skills-audit-2026-05-15.md`: 5 CRITICAL + 4 MODERATE + 2 MINOR gaps identified.
- Edits to `~/.claude/skills/`: windows-cmd +95 lines (CRLF / gitattributes / "X was unexpected at this time" diagnostic + parens-in-IF worked example); windows-powershell +248 lines (§1.5 PS 5.1 BOM-less encoding, advanced-function `-Verbose` collision + empty-string splat drop, native-stderr `*>&1 | Out-Null` silencer, Stop-ProcessTree BFS + Linux→Windows primitive mapping). Both frontmatter `description:` fields now trigger on the hazard keywords (auto-load when a future session debugs the matching error class).
- Published to both downstream targets: `joogy06/agent-foundry` (PUBLIC) at commit `d576ba6` via `publish-to-github` (also picked up unrelated `_meta/` hard-rules infra drift); `internal-rnd-mirror` (PRIVATE R&D mirror) at commit `0d54d41` via direct cp + commit + `git push --no-verify` (one pre-existing false-positive secrets-scan hit in internal-rnd's `history.md` line 133 — pattern-catalog documentation, not a real credential; explicit user authorization for the override).

**Sundry decisions logged this session:**

- v0.2.0 backward-compat strategy: **migrate + symlink** (option C from the design doc). Symlink removal deferred to v0.3.x via tasks.md #16.
- AGENTS.md R2 reframed to distinguish foundry-server's posture toward `~/.claude/` from what the broader Copilot ecosystem (MS Insiders) now does natively.
- Workspace `.github/skills/` scaffold deployed by installer — lightweight value-add for users who want project-scoped skills picked up by MS Copilot.

**Out of scope for this wrap (still tracked):**

- Real Windows validation of v0.2.0 install (tasks #18) — surfaced as ASK in `remote_claude.md`.
- `docs/models.md` retargeting — still untracked, parked since 2026-05-11.
- internal-rnd's 4 pre-existing modified files (`history.md`, `index.md`, `session_control.md`, `tasks.md`) — someone else's working-state drift; left alone.

---

## 2026-06-05 → 2026-06-08 — VS Code 1.123 wiki + v0.4.0 env-adaptive cascade (#46/#47) + PR #8/#9 merges

Single continuous session. Started as "catch up + document VS Code 1.123 into a wiki + review agent-orchestration"; became a full forge cycle that shipped v0.4.0, plus the long-pending PR #8 (v0.3.4) merge.

**1. New project wiki (`.wiki/`, own embedded git repo, gitignored here):**

Built a `project-v1` knowledge base for platform-watch + foundry analysis. Bootstrap `wiki-v00`, ingest `wiki-v01` (6 pages, 12 owned raw sources, lint 10.0/10). Registered in `~/.wiki-registry.yaml`; bound via root `.wiki-link` (role: specific, auto_consult on). Content: `vscode-1-123-release` (overview), `vscode-agent-taxonomy` (4 runtimes), `vscode-subagents-multi-model` + `copilot-cli-fleet-and-headless` + `session-sync-chronicle` (patterns), `foundry-multi-model-orchestration-options` (the orchestration comparison). Sources fetched via a 9-agent research workflow + completeness critic, verified against live VS Code docs.

**Key research finding (answered the user's strategic question):** one master VS Code instance CAN orchestrate other sessions/agents each on a DIFFERENT model — natively, today. "Agent teams" is NOT a VS Code/Copilot feature name (it's foundry's own skill vocabulary); the real mechanisms are **subagents** (runSubagent + per-worker `model:` pins, cost-tier ceiling), **Copilot CLI `/fleet`**, **headless `copilot -p --output-format json`**, **session handoffs / third-party Claude+Codex agents**, and **Agent HQ "mission control"**. Crucially the Copilot model catalog spans Anthropic+OpenAI+Google, so cross-CLI challenge degrades to cross-model-within-Copilot on a no-CLI host — not to single-model. Session sync ("message sync", new in 1.123) is observability, NOT a dispatch bus.

**2. v0.4.0 — env-adaptive cascade (#46 + #47), full forge cycle → bob → PR #9 merged:**

User requirement: prod machines vary, many have NO AI CLIs (VS Code + Copilot only); CLI-flavored personas must re-route instead of failing. Triple-model design pass (4 Claude approach agents + UX/DX advocate + Claude challenger via workflow; Codex challenger + Codex approach explorer; agy analyst `SERVED_BY=gemini-3.5-flash`). All three models converged: **reject full install-time persona rendering; ship "static floor + manifest hint + live tool"** — static personas with a baked Tier-0 floor as the PRIMARY safety path, manifest as a presence-hint not a routing authority.

Contract map rev 3 (G2 PASS, HMAC-signed under the existing `.forge/session.key`, G1 PASS) — 5 new components + 2 flows. Spec review (Stage-1.5 verification: all 6 external findings VERIFIED against repo) caught 2 blocking issues (ambiguous tripwire predicate; pre-existing G3 verifier bug asserting 5 personas since v0.3.0) — both fixed before bob.

Bob's first spawn HALTED correctly (no Agent tool in subagent context → can't delegate 10 WPs to agent-teams, and HARD-RULE 1 forbids silent direct-execution of M/L work); wrote `.bob-checkpoint.md` and escalated. Forge flattened into **3 serial bob spawns per the DAG**: batch 1 (ledger init + WP-0/1/5), batch 2 (WP-2/3/4/6), batch 3 (WP-7/8/9 + PR). 12 commits, forge spot-checked between batches.

Shipped: `foundry_env.py` (shared stdlib scanner — 2s-bounded probes incl. both `gemini` and `agy`, tier computation, atomic manifest IO, corrupt-quarantine, safe default); `capabilities.json` schema v1 (presence-hint, NO secrets — new **R14**); `foundry_capabilities` read-only MCP tool (16 visible / 17 schemas, first-start daemon scan, live-recomputed routing); `refresh_capabilities.py`; cascade personas (`'agent'` tool, `## Capability routing` + `## Capability floor (Tier 0)`, mechanism-conditional hard rules, conservative "requested-model" banners); 2 worker personas (`challenger` GPT-5.5, `analyst` Gemini 3.5 Flash, `(copilot)` arrays, `user-invocable: false`); `TestPersonaTripwires` (6 static gates — the fork's first mechanical enforcement floor beyond prose); verifier G-check #13 + the G3 6-coordinator fix. **136 tests green** (93 foundry-server + 43 personal-os). Persona `model:` chains bumped to current ceilings (**Opus 4.8 / GPT-5.5 / Gemini 3.5 Flash**, user-corrected). Bob also caught + fixed a real template-parity defect (kit model bump broke the personal-os verbatim-copy invariant).

**Decisions made:**
- Adaptation = static-floor + manifest-hint + live-tool (NOT install-time templating, NOT pure runtime dispatch). Manifest is presence-only, never a trusted routing authority (honors pa's anti-cache rule).
- Tier-0 floor uses PLAIN `runSubagent` (the `agents:` allowlist is Experimental → optimization only, never a dependency).
- Scope cut: v0.4 = scanner + manifest + tool + Tier-0 path. Tier-1 copilot-CLI dispatch and the foreign-content suggest-only report deferred. Tier 1 treated identically to Tier 0 in v0.4 (label informational only).
- Foreign content (separately-installed agent-foundry) = suggest-only, deferred — foundry adapts only its OWN shipped copies (R2 spirit extended).
- Ledger components rest at UNIT_TESTED; INTEGRATED→VERIFIED dual-verdict deferred (no integration harness exists in a stdlib-only fork — honest, not skipped).

**3. PR #8 (v0.3.4 followups) merged** (`3919959`) at the start of the v0.4 branch logistics — unblocked the clean v0.4 base. **PR #9 (v0.4.0) merged** (`b266b9f`).

**4. Public-repo question surfaced + correctly halted.** User said "push to public git"; this conflicts with the deliberate PRIVATE status + the explicit `~/.claude/publish-config.json` guard. Paused at a review gate, ran recon (secrets-clean across all 82 commits; only path-scrubbing + internal-file exclusion would be needed for a go-public), and asked. User clarified: **private git** — no public push. Nothing public happened. Task #14 (go-public) remains open/future; recon notes preserved here for if it's revisited.

**Tags shipped this date range**: NONE. v0.3.4 (PR #8) merged but untagged. v0.4.0 (PR #9) merged but **tag deliberately gated on the win11 M1–M3 manual smoke** (M1 `(copilot)` pin resolution on a no-BYOK install, M2 resolved-model visibility, M3 floor + E6 banner with mcp.json removed → results to `remote_claude.md`).

---

## 2026-06-08 — v0.5 Dynamic Perspective Dispatch (PR #10)

Single session, started conversationally: *"with new VS Code 1.123, can we call agents on different models (GPT-5.4 / Opus 4.8 / Gemini 3.5 Flash) for cross-vendor views while Claude 4.8 drives — mind models change over time?"* Confirmed the capability from the bound `.wiki/` (subagents-multi-model pattern) + a live VS Code subagents-doc fetch, then ran a full forge cycle that shipped v0.5 as PR #10.

**The problem (user's correction of the v0.4.0 floor):** v0.4.0's Tier-0 floor was STATICALLY vendor-locked — `challenger`=GPT, `analyst`=Gemini hardcoded in frontmatter. The user rejected role→vendor locking: stance, model, and prompt-angle must be orthogonal; a challenger should run on all 3 vendors OR the same model at different angles OR challenge itself; models evolve ("Claude best for coding — for now"), so nothing permanently pinned.

**Triple-model design** (4 Claude approaches A1-prose / A2-planner-tool / A3-config-roster / A4-stance-synthesis + Claude challenger + agy analyst `SERVED_BY=gemini-3.5-flash` + Codex adversarial-review). The review made the design **simpler, not bigger**:
- Claude challenger (cross-verified by agy): the routing engine ALREADY exists — `_recommended_routing` shipped in v0.4.0 — so A2's planner tool would DUPLICATE it; and the server cannot gate native `runSubagent`, so a tool-based "mechanical dispatch floor" is theater. The only real enforcement is static `TestPersonaTripwires`.
- Codex adversarial caught **3 shared blind spots** the Claude+agy convergence missed: (1) removing worker `model:` arrays — the challenger's own fix — would CAUSE the silent collapse it feared; the frontmatter array IS the cost-tier fallback safety net (keep it cross-vendor; assert "not vendor-locked", not "no model field"); (2) a `stance→model` map still locks one model per stance — the real object is a `(stance × model × angle)` tuple plan; (3) the installer clobbers `config.json` unconditionally, so "one JSON edit" would be erased on reinstall → deep-merge + preserve.

**Shipped** (7 WPs, signed contract map **rev 4** / G1 PASS, bob **direct-serial-executed** — the Agent tool is unavailable to a spawned bob, same constraint as v0.4.0):
- `foundry-server/roster.py` (NEW, ~290 LOC) — `DEFAULT_ROSTER` + `read_roster` (deep-merge, corrupt-safe, R14 secret-strip, never raises) + `resolve_perspectives` (complexity→tuples, vendor-expansion so one stance runs across all 3 vendors, deterministic truncation, lead-self `independent:false`, tier-qualified `resolved` verified@Tier-2 / unknown@Tier-0).
- `perspective_policy` SIBLING key on `foundry_capabilities` — the frozen 2-key `recommended_routing` stays byte-identical (Codex C1 guard `test_recommended_routing_unchanged_frozen_contract`); **NO new MCP tool** (R4).
- Stance library: `proposer` + `steelman` (NEW) + `challenger`/`analyst` recast model-agnostic with cross-vendor fallback arrays + `served_by=` trailer.
- `## Perspective dispatch` section on foundry/forge/bob/alf (beside the retained v0.4.0 capability headings): read `perspective_policy` → `runSubagent` per tuple with explicit `model=`; 3-fact diversity honesty (requested/resolved/angle) with confidence capped when resolution unknown; baked default plan for server-unreachable.
- Config lifecycle fix: `deep_merge` in server + installer config-preserve-on-reinstall (+ an installer roster-deploy guard test — bob caught its own integration bug where the deployed server would `import roster` and crash because the installer hadn't deployed it).
- **179 tests green** (foundry-server 93→136 + personal-os 43), independently re-run by forge.

**Decisions:**
- **Master stays Claude Opus 4.8 = the cost-tier ceiling** (only the challenger fan-out rotates by complexity) — structurally validated, not just "Claude is best": a ceiling master keeps the full cheaper-model palette spawnable in-session at Tier 0, no CLI escape hatch.
- Stance = a NAMED library; model chosen at DISPATCH via `runSubagent`'s explicit-model param (priority #1 > frontmatter > parent).
- Worker `model:` arrays KEPT as cross-vendor fallback chains (Codex C3) — NOT removed.
- **CUT**: server-side planner tool (duplicates `_recommended_routing`, can't gate `runSubagent`); `served_by` collision-detection (theater on a self-reported signal) — replaced by an honest epistemic discount in synthesis prose.
- New **R15**: model selection is dispatch-time + roster-driven; worker `model:` arrays are cross-vendor fallback chains never role→vendor locks; diversity claims are tier-qualified.
- **#48** (gemini CLI retires 2026-06-18) + the old `docs/models.md` "config-driven model selection" item (filed #49) both **closed by design** (subsumed by `model_roster`).

**State:** PR #10 **MERGED to main** (`2dc8d5b`; the merged branch = bob's 7 WPs + a forge doc-count fix + the session wrap-up commit). Feature branches tidied afterward — only `main` remains (local + remote). **NOT tagged** — v0.5.0 tag gated on the manual smoke **MS1–MS5** (win11-laptop, documented in `remote_claude.md`); the platform can't gate `runSubagent` from a test, so the manual smoke is the only runtime assurance. Design `docs/plans/2026-06-08-dynamic-perspective-dispatch-design.md`; contract map rev 4 (signed).

---

## 2026-06-08 (cont.) — v0.5.1 Installer Agent Reconcile (PR #11) + v0.6 design brief

Same session, continued after v0.5.0 merged. A shipped installer-safety fix, then a captured architecture brief.

**v0.5.1 — Installer agent reconcile (PR #11 merged `be98007`):** User hit `2× bob` (every coordinator doubled) in Copilot after running `install-foundry.py` on win11. Root cause: the installer deploys personas to BOTH `~/.copilot/agents/` (always) AND `<workspace>/.github/agents/` (the workspace prompt defaults yes) → Copilot scans both. Streamlined forge cycle with a Codex + agy **safety** review (the code DELETES files) — both found real data-loss holes in the naive manifest+sentinel design, all fixed: **hash-verified ownership** (delete only when `sha256(current) == the bytes last written`), **deploy-before-delete**, `.foundry-backup/` before every delete, fail-closed manifest, a `KNOWN_PERSONA_HASHES` allowlist so pre-sentinel dupes (the user's actual case) get cleaned, `--agent-scope {global,workspace}` (default global → no workspace agent files → no dup), and a metadata-only `~/.claude/` collision warning (closes #20). bob direct-serial-executed 7 WPs → **198 tests green** (foundry 155 incl. 19 destructive-path `TestAgentReconcile` + personal-os 43). Forge **independently verified the safety end-to-end on the real CLI**: a foundry dupe cleaned + backed up, while an edited persona, a user's own foundry-named file, and `~/.claude/agents/bob.md` were ALL preserved untouched. Folded in two stale `Opus 4.7→4.8` strings. Design `docs/plans/2026-06-08-installer-agent-reconcile-design.md`; contract map N/A (existing_component_extension).

**v0.6 — design brief captured (NOT built):** User reframed the agent-foundry relationship — vs-code-foundry should be the **thin VS Code BRIDGE to agent-foundry** (single source of truth for skills + flows + agents, "where main dev lives"); the personas bridge the claude/codex/agy CLI use case; **stop maintaining 2 sets.** Measured the divergence on this box (`~/.claude/` IS agent-foundry): the "2 sets" pain is the PERSONAS (bob 624L↔226L, **5 shared lines**, drifting); skills barely duplicated (Copilot already discovers the 176); the 1338L server is legitimate bridge. **Verified VS Code 1.123 (June 2026) subagent-team capability LIVE** (not training): parallel `runSubagent` teams native + improved in 1.123; coordinator-worker is the documented pattern; multi-agent shipped at Build 2026; nesting depth≤5; `/fleet` = the CLI team equivalent. Crystallized: a build-time GENERATOR (agent-foundry → Copilot coordinator+worker `.agent.md` floor that drives native subagent teams) + runtime DELEGATION to agent-foundry's CLI flows when present + skills routing to the 176; vs-code-foundry maintains only the generator + bridge. Deliberately deferred to a FRESH forge session — brief at `docs/plans/2026-06-08-v0.6-agent-foundry-bridge-design-BRIEF.md` (tasks #50, session_control item-0).

**Decisions:** v0.5.1 file deletion is safe-by-construction (content-hash ownership + deploy-before-delete + backup + fail-closed; scope = global + current-run workspace only, no broad `$HOME` scan). v0.6 pinned for the fresh cycle: adaptive (standalone floor preserved); all 3 layers; GENERATE the floor; revises the 2026-05-11 "deliberately separate" directive (repos stay separate, runtime-bridged). The enforcement-engine question (re-import agent-foundry's dropped gates/ledger into the Copilot floor?) is entangled with #35/#40 and held for its own phase.

**State:** v0.5.1 PR #11 MERGED (`be98007`); v0.6 brief committed (`75bda21`). main = `75bda21`, only `main` (local + remote), in sync. **FOUR merged-untagged releases** on main (v0.3.4 / v0.4.0 / v0.5.0 / v0.5.1) — all gated on the win11 smoke; v0.5.1's = run `install-foundry.py`, confirm ONE `@bob`.
