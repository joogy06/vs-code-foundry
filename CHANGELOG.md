# Changelog

All notable changes to vs-code-foundry are documented here.

This file follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). The repo uses semantic versioning; tags are the source of truth, this file is the human-readable summary. See [`history.md`](history.md) for the full session-level repo history with rationale, and [`docs/plans/`](docs/plans/) for per-bundle design docs.

## [Unreleased]

(No unreleased changes.)

## [0.5.1] — 2026-06-08

Installer agent reconcile — safe dedup & cleanup-on-run. `install-foundry.py` now **reconciles** persona deployments on every run so there is exactly one non-duplicated set per workspace — fixing the `2× bob` (every coordinator doubled) the user hit on win11 after a workspace install. The cleanup is provably safe: it removes a file **only** if it can prove the file is an unmodified foundry-shipped persona (content SHA-256 match), in a foundry-managed dir, a plain regular file, never under `~/.claude/`. Deploy-before-delete (a crash leaves duplicates, never missing personas), backup-before-delete, fail-closed on every guard. Closes the open half of `tasks.md #20` (Claude-agent name collision → a metadata-only warning). Design: [`docs/plans/2026-06-08-installer-agent-reconcile-design.md`](docs/plans/2026-06-08-installer-agent-reconcile-design.md).

### Added
- **`agent_reconcile` section in `installer/install-foundry.py`** (stdlib only): `read_manifest()` / `write_manifest_atomic()` (hash-bearing `installed-agents.json` schema 1; corrupt/truncated/unknown-schema → quarantine + zero deletions), `safe_write()` (atomic tmp+`os.replace`; never writes through a symlink; backs up an unmanaged/hash-unknown dest first — replaces the v0.5.0 unconditional `shutil.copy2`), `safe_delete_candidate()` (6-condition fail-closed delete gate per design §3.A), `migrate_candidate()` / `_first_run_migrate()` (first-run cleanup of pre-sentinel dupes via `KNOWN_PERSONA_HASHES`), `reconcile_and_deploy()`, `warn_claude_collision()` (#20 metadata-only `exists()` on `~/.claude/agents/{bob,alf,pa}.md` — no read/write/delete), `FOUNDRY_SENTINEL`, `KNOWN_PERSONA_HASHES` (v0.3.x/v0.4.0/v0.5.0 + v0.5.1 bytes per persona).
- **`--agent-scope {global,workspace}`** (default `global`) + **`--no-workspace-agents`** alias. Global scope deploys personas to `~/.copilot/agents/` (+ the `${FOUNDRY_HOME}/agents/` bookkeeping root) and writes **no** workspace agent files (the dedup fix); workspace scope is opt-in for committed personas and **never** auto-deletes global. Forwarded by `install-foundry.ps1` (`-AgentScope` / `-NoWorkspaceAgents`) + `install-foundry.cmd` (R1-compliant `-File`-only translation).
- **`FOUNDRY_SENTINEL`** (an HTML comment after the frontmatter close) in all 10 `agents/*.agent.md` — invisible in Copilot rendering, does not perturb the tripwire-gated frontmatter.
- **Verifier G14** (`verify-foundry-setup.{sh,ps1,cmd}`) — no duplicate personas across the Copilot-scanned roots (global vs workspace); the `2× bob` dedup gate. PASS on a clean global-scope install.
- **`TestAgentReconcile`** (`foundry-server/tests/test_foundry_server.py`) — 19 isolated-HOME destructive-path tests (§6): unmanaged/edited file survives, historical-hash dupe cleaned, manifest forgery/traversal rejected, symlink file+root never followed, corrupt manifest = zero deletions, locked file → "dedup incomplete", deploy-before-delete crash leaves dupes, `~/.claude/bob.md` never opened/written, the exact `2× bob` fix, backup-before-delete, bookkeeping root reconciled.

### Changed
- **`install_agents()` + `install_workspace()`** now route persona deployment through the safe reconcile engine; `install_workspace()` still writes `.vscode/mcp.json` + `.github/copilot-instructions.md` (agent files gated on scope).
- **`VERSION` bumped `0.5.0` → `0.5.1`** in `install-foundry.py` (×2 install-stamps) and `foundry_server.py`. `personal_os_server.py` keeps its own `0.1.0`.
- **`personal-os/templates/.github/agents/kit.agent.md`** re-synced to the now-sentinel-bearing canonical `agents/kit.agent.md` (verbatim-copy invariant).
- Test total 179 → 198 (155 foundry + 43 personal-os).

### Fixed
- **`tasks.md #20`** (open half) — Claude Code agent name collision is now a metadata-only install-time warning (no `~/.claude/` content read/write/delete; R2).
- The unbounded-duplication wart: re-running the installer (or running a workspace install on top of a global one) no longer accumulates duplicate personas.

### Security / safety
- Data-loss holes caught by the Codex + agy safety review and fixed here: hash-verified ownership (a path+sentinel file may have been user-edited → never trusted by path/name/sentinel alone); `safe_write` (no overwrite-through-symlink, backup-before-clobber); prior-release hash allowlist (cleans pre-sentinel dupes safely); scope policy (workspace scope never removes global); deploy-before-delete; fail-closed manifest; symlink/reparse rejection (file **and** root); tracked failed deletes ("dedup incomplete"); Windows case-folding; `.foundry-backup/` before every delete.

## [0.5.0] — 2026-06-08

Dynamic perspective dispatch. The cascade's challenge/review fan-out is now **dynamic and non-locked** — stance, model, and prompt-angle are three orthogonal axes. A coordinator self-classifies task complexity, reads a perspective plan (a list of `(stance, model, angle, independent)` tuples sized by complexity), dispatches each tuple via `runSubagent` with an explicit `model=`, and synthesizes with tier-qualified, mechanically-bounded diversity claims. Challengers can be all three vendors *or* the same model on different angles *or* a lead-self perspective (never counted as independent corroboration); models swap via one `config.json` edit. The master stays Opus 4.8 (the cost-tier ceiling) so the full cheaper-model palette is spawnable in-session at Tier 0. Closes #48 + the dormant "config-driven model selection" item by design. Design: [`docs/plans/2026-06-08-dynamic-perspective-dispatch-design.md`](docs/plans/2026-06-08-dynamic-perspective-dispatch-design.md).

### Added
- **`foundry-server/roster.py`** — shared stdlib roster + perspective-plan resolver: `DEFAULT_ROSTER` (baked safe default mirroring `DEFAULT_SAFE_MANIFEST`), `ROSTER_SCHEMA_VERSION` / `POLICY_SCHEMA_VERSION`, `read_roster(home)` (deep-merge user `config.json` `model_roster` over the default; corrupt/missing/schema-mismatch → default; never raises; strips credential-shaped keys per R14), `resolve_perspectives(complexity, roster, live_probes)` → a perspective plan (vendor-expansion, deterministic truncation under `max_parallel`, lead-self `independent:false`, tier-qualified `resolved` verified@Tier-2 / unknown@Tier-0). Imported by both the server and the installer.
- **`perspective_policy` sibling key** on `foundry_capabilities` — projects the perspective plan from the roster + live probes, sized by an optional `complexity` arg (default `medium`). The frozen 2-key `recommended_routing` contract is byte-identical (Codex C1). **No new MCP tool** (R4: still 16 visible / 17 schemas / ≤25).
- **Stance worker personas** `agents/proposer.agent.md` (find-options → 2–4 distinct options + cheapest test each) + `agents/steelman.agent.md` (defend-leading-option → strongest case + 2 failure conditions). `user-invocable: false`, cross-vendor fallback array, `served_by=` trailer.
- **`## Perspective dispatch` section** on each cascade coordinator (`foundry`, `forge`, `bob`, `alf`) — reads `perspective_policy` → `runSubagent` per tuple with explicit `model=`; two-gate synthesis (null-hypothesis ballot + burden-of-falsification); 3-fact diversity honesty (requested / resolved / angle); lead-self non-independent; a baked default plan for when the MCP server is unreachable (preserves v0.4 E6). Added BESIDE the retained `## Capability routing` / `## Capability floor (Tier 0)` headings (not a rename).
- **AGENTS.md R15** — model selection is dispatch-time + roster-driven; worker `model:` arrays are cross-vendor fallback chains (never role→vendor locks); diversity claims are tier-qualified.
- **Tests** — `TestRoster` (22), `TestPerspectivePolicy` (8), `TestConfigDeepMerge` (6), `TestPersonaTripwires` +5 Layer-2 gates (workers span ≥2 vendor families + `served_by=`; coordinators carry `## Perspective dispatch` + forward `model=`; coordinators cite fan-out caps; no stale `4.7`).

### Changed
- **`challenger` + `analyst` recast model-agnostic** — their `model:` arrays now span **≥2 distinct vendor families** (challenger openai+google, analyst google+anthropic) instead of being vendor-locked (the load-bearing Codex C3 fix — keep the array as the fallback safety net but span vendors, so an over-tier request never silently collapses to the master = self-review). Each gains a `served_by=` trailer + an explicit-dispatch note + an angle line. E8 caveat retained.
- **`foundry_server.deep_merge()`** — `load_config` now deep-merges `config.json` over the defaults (replaced the shallow `dict.update`), so a nested user `model_roster` survives a partial config.
- **Installer preserves `config.json` on reinstall** — `write_config` reads the existing config and deep-merges install defaults under it (user leaves win; `model_roster` survives; `version` + `installed_at` always re-stamped) instead of clobbering unconditionally. So editing `model_roster` to swap models is durable across upgrades.
- **`docs/models.md` → thin pointer** — model selection is now roster-driven (one config block), not a manual multi-layer edit; its `served_by`-reliability note is retained.
- **`VERSION` → `0.5.0`** in `foundry_server.py`, `foundry_env.py` (`FOUNDRY_VERSION`), and both `install-foundry.py` config writes.

### Fixed
- **Stale `Claude Opus 4.7` pin** at `forge.agent.md:109` (a `//` comment inside a `runSubagent` code-fence example; v0.4.0 WP-0 miss) → 4.8. A `TestPersonaTripwires` gate now fails on any `4.7` under `agents/`.
- **Tool-count statements** in AGENTS.md (R4) + PROJECT.md reconciled to the verified real number — **16 visible / 17 distinct schemas** incl. the hidden `foundry_claude` bridge (was a stale "15"; the design's "≈18" estimate was high).

### Tests
- foundry-server suite **93 → 136**; personal-os-server **43** unchanged; combined **136 → 179**, both green. Acceptance is "full suite green", never a hardcoded number; counts re-verified at ship.

### Deferred (NOT in v0.5.0)
- Server-side planner/executor tool (cut — the server can't gate native `runSubagent`); behavioral model-family probes (agy "context-shibboleth"); recursive lead-self nesting; converting *all* top-level coordinator `model:` chains to `(copilot)` (#27); `served_by` collision-detection (cut — theater on an unreliable signal).
- **Manual smoke gate (MS1–MS5) on a win11 laptop** — explicit-model honored / over-tier→different-vendor fallback / unavailable-model→fallback chain / server-unreachable→baked default plan / invalid-model→graceful. Validated post-merge; **the v0.5.0 tag waits for MS1** (see `remote_claude.md`).

## [0.4.0] — 2026-06-07

Env-adaptive cascade. The foundry cascade now detects available capabilities once (first run), records them in a presence manifest, and re-routes its multi-model work instead of failing. On a locked-down box with nothing but VS Code + Copilot (Tier 0), the cascade keeps genuine cross-model challenge via native VS Code subagents pinning different Copilot-catalog models. Tasks #46 (first-run scan + manifest) and #47 (capability-adaptive cascade content). Design: [`docs/plans/2026-06-06-env-adaptive-cascade-design.md`](docs/plans/2026-06-06-env-adaptive-cascade-design.md).

### Added
- **`foundry-server/foundry_env.py`** — shared stdlib capability scanner: bounded `probe_binary()` (2s/binary), `probe_all()` (code, copilot, codex, gemini, agy, claude, git), `compute_tier()`, `build_manifest()` (schema v1), atomic `write_manifest_atomic()` (tmp + `os.replace`), corrupt-quarantine `read_manifest()`, `DEFAULT_SAFE_MANIFEST`. Imported by both the server and the installer so there is exactly one manifest schema.
- **`foundry_capabilities` MCP tool** (16 visible tools, 17 schemas incl. hidden bridge; under the R4 cap of 25; `readOnlyHint: true`) — returns `{manifest_hint, live_probes, recommended_routing, refresh_command}`. `recommended_routing` is recomputed from LIVE probes so an installed-but-logged-out CLI correctly falls to the floor.
- **`foundry-server/refresh_capabilities.py`** — standalone manual refresh: re-probe → atomic rewrite → print old→new tier delta. Deployed beside the server file. Also reachable via `install-foundry.py --refresh-capabilities` (surgical — touches only the manifest).
- **Tier-0 worker personas** `agents/challenger.agent.md` + `agents/analyst.agent.md` — `user-invocable: false`, subagent-only. challenger pins a GPT-family Copilot array, analyst a Gemini-family Copilot array. `install_agents()` picks them up by glob (8 personas total).
- **Verifier G-check #13** (`verify-foundry-setup.{sh,cmd,ps1}`): capabilities.json exists + parses + schema v1. 12 → 13 G-checks.
- **AGENTS.md R14** — capability adaptation rewrites only foundry-shipped copies (never foreign files, never `~/.claude/`); `capabilities.json` is a presence hint, not a routing authority, and never contains secrets/auth state.
- **`skills/vs-code-copilot-foundry/references/capability-tiers.md`** — tier model, manifest schema, routing semantics, floor mechanics, refresh affordance, cost-tier ceiling guidance.
- **`TestPersonaTripwires`** (6 static persona gates) + new Python units (`TestFoundryEnv`, `TestManifestIO`, `TestCapabilitiesTool`, `TestRefreshCapabilities`, `TestInstallerCapabilities`).

### Changed
- **Cascade persona routing** (`foundry`, `forge`, `bob`, `alf`): added the `'agent'` tool (the Tier-0 `runSubagent` floor was previously unreachable), a compact `## Capability routing` section, a baked `## Capability floor (Tier 0)` section (plain parallel `runSubagent` to the workers), and mechanism-conditional hard rules (the old "NEVER skip the parallel Codex+Gemini step" became a dead-end on Tier 0 and is now capability-gated). Once-per-session tier banner uses conservative "requested: <model> — resolution unverified" wording (E8). `pa` gets a one-line health-vs-capabilities note; `kit` unchanged.
- **Persona model-name currency bump** — Opus 4.7 → **Opus 4.8** across the persona model chains; verified GPT-5.5 / Sonnet 4.6 current. (Top-level chains stay in BYOK form; converting them to `(copilot)` is #27, out of scope. Floor pins use `(copilot)` form.)
- **Verifier G3 semantics** — the **6 coordinator personas** (foundry, forge, bob, alf, pa, kit) are now required by name; worker personas (challenger, analyst) are present-if-globbed, never name-asserted.
- **Installer** writes the capability manifest at install end (via `foundry_env` for one schema), deploys `foundry_env.py` + `refresh_capabilities.py` beside the server, prints a tier-verdict banner, and reframes the old "no CLIs" warning into positive Tier-0 wording.

### Fixed
- **Verifier G3 5-name bug** (pre-existing since v0.3.0): G3 hardcoded 5 persona names and silently omitted `kit`. Now asserts the 6 coordinators and tolerates the 2 globbed workers — passes on a fresh 8-persona install.
- **Stale test counts** in AGENTS.md / PROJECT.md / INSTALL.md (the old "33 unit tests" and "12 G-checks" strings) corrected. Acceptance is "full suite green", never a hardcoded number; exact counts re-verified at ship.

### Tests
- foundry-server suite grew (TestFoundryEnv, TestManifestIO, TestCapabilitiesTool, TestRefreshCapabilities, TestInstallerCapabilities, TestPersonaTripwires); personal-os-server suite (43) unchanged. Final counts re-verified at ship — see the v0.4.0 PR for the exact `Ran N tests` figures.

### Deferred (NOT in v0.4.0)
- Tier-1 copilot-CLI dispatch; suggest-only report for foreign agent-foundry content; converting top-level persona `model:` chains to `(copilot)` form (#27).
- **Manual smoke gate (M1–M3) on a win11 laptop** — `(copilot)` pin resolution, runSubagent resolved-model exposure, and the no-mcp.json floor banner are validated post-merge; **the v0.4.0 tag waits for M1** (see `remote_claude.md`).
- Tier-2 analyst lane re-point after the gemini CLI retires 2026-06-18 (filed as task #48; the manifest already probes both `gemini` and `agy`).

## [0.3.3] — 2026-05-18

User-level-only install discovery fix. Before v0.3.3, when a user answered `Install to current workspace? n` during install, persona files were deployed only to `${foundry_home}/agents/` — a path VS Code Copilot Chat does NOT scan. Net effect: `@foundry`, `@forge`, `@bob`, `@alf`, `@pa`, `@kit` never appeared in Copilot Chat's `@` autocomplete unless the user also opted into a workspace install.

### Fixed
- **Agent persona files now deployed to `~/.copilot/agents/` too** — `install_agents()` in `installer/install-foundry.py` copies to BOTH `${foundry_home}/agents/` (foundry's own bookkeeping; read by `personal-os-server`'s persona-zoo enumerator) AND `~/.copilot/agents/` (MS-standardized user-level path that VS Code Copilot Chat auto-discovers natively, parallel to the v0.2.0 skill family at `~/.copilot/skills/`).
- `~/.copilot/agents/` is mkdir'd with `parents=True, exist_ok=True` so first-time installs work; idempotent on re-runs.
- Workspace installs (`<workspace>/.github/agents/`) unchanged — that path was always correct.

### Tests
- New `TestAgentsCopilotDiscoveryPath` class in `foundry-server/tests/test_foundry_server.py` — 3 spec tests covering both destination paths, the `shutil.copy2` call to `copilot_dest`, and the `mkdir` on `copilot_dest`.
- Combined: **98 tests** (55 foundry-server + 43 personal-os-server).

### Migration

Users who installed v0.3.0 / v0.3.1 / v0.3.2 user-level-only and didn't see personas in Copilot Chat have two options:

1. **Re-run the v0.3.3 installer** (idempotent — won't corrupt existing state):
   ```
   python3 installer/install-foundry.py --yes        # POSIX
   installer\install-foundry.cmd -Yes                :: Windows
   ```
2. **Manually copy** the personas to `~/.copilot/agents/`:
   ```powershell
   $dest = "$env:USERPROFILE\.copilot\agents"
   New-Item -ItemType Directory -Path $dest -Force | Out-Null
   Copy-Item "$env:USERPROFILE\.vs-code-foundry\agents\*.agent.md" $dest -Force
   ```

Reload VS Code (`Ctrl+Shift+P` → "Developer: Reload Window") after either path.

### Notes
- `@kit` requires `personal-os-server` to be registered in some workspace's `.vscode/mcp.json` for the `kit_*` tools to function — the v0.3.3 fix only addresses persona-file discovery. To get `@kit` fully functional, also run the installer with a `WorkspacePath` set.

## [0.3.2] — 2026-05-18

Python 3.14 + Windows console compatibility fixes uncovered during the v0.3.1 win11-laptop install smoke. Install was functionally correct in v0.3.1 (all 7 KIT smoke assertions passed); v0.3.2 fixes the report-printing crash and the deprecation warning so the run is clean end-to-end.

### Fixed
- **`smoke_runner.py` Windows `UnicodeEncodeError`** — the Windows console default encoding (`cp1252`) cannot encode some UTF-8 chars (em-dashes, smart quotes) that appear in log lines. `personal-os/personal-os-server/smoke_runner.py` now reconfigures `sys.stdout` / `sys.stderr` to UTF-8 with `errors="replace"` at startup, guarded by `try / except (AttributeError, OSError)` for Python < 3.7 and non-reconfigurable streams. `install-foundry.py` additionally sets `PYTHONIOENCODING=utf-8` in the env it passes to the smoke subprocess (defense-in-depth — either mechanism alone is sufficient).
- **`datetime.utcnow()` deprecation in Python 3.12+** — replaced all 3 call sites in `installer/install-foundry.py` (backup-dir timestamp, config `installed_at` field, workspace backup-dir timestamp) with timezone-aware `datetime.now(timezone.utc)`. `timezone` now imported alongside `datetime`. Eliminates the `DeprecationWarning` users on Python 3.14 see during install.

### Tests
- New `TestPython314Compat` class in `foundry-server/tests/test_foundry_server.py` — 6 tests covering both fixes (no `utcnow()` usage / `timezone` imported / `datetime.now(timezone.utc)` at >=3 sites / smoke runner UTF-8 reconfigure with guard / installer `PYTHONIOENCODING=utf-8` in smoke env).
- Combined: **95 tests** (52 foundry-server + 43 personal-os-server). Smoke runner standalone PASS confirmed on Linux.

### Notes
- The v0.3.1 `WinError 1314` symlink message ("backward-compat symlink: A required privilege is not held by the client") is **expected and not a fix target** — it's the documented Windows Developer-Mode-required path. The installer's existing `try / except OSError` correctly catches it, emits the warning, and continues. Foundry works via the new `~/.copilot/skills/` path regardless.
- Real Windows runtime smoke of v0.3.2 queued via `remote_claude.md`.

## [0.3.1] — 2026-05-18

Windows installer hardening — `install-foundry.cmd` now automatically falls back to invoking `install-foundry.py` directly when the `install-foundry.ps1` wrapper can't run (ExecutionPolicy / AppLocker / WDAC / Constrained Language Mode / Group Policy / Zone.Identifier blocks). No-op on machines where PowerShell runs cleanly.

### Added
- **Sentinel-based fallback** in `installer/install-foundry.cmd`. The `.cmd` sets `%FOUNDRY_PS1_SENTINEL%` to a unique `%TEMP%` path before launching the `.ps1`; the `.ps1`'s first executable statement writes a sentinel file at that path via `Set-Content -ErrorAction SilentlyContinue` (CLM-tolerant). Sentinel absence after the `.ps1` returns => PS1 never started => auto-fall back to direct Python invocation.
- **`-NoPowerShell` flag** on `install-foundry.cmd` — user opt-out for environments known to block PowerShell scripts. Routes directly to `:try_python_direct`.
- **PowerShell-to-Python arg translation** in the `:try_python_direct` branch. Case-insensitive batch substitution; preserves quoted path args with spaces. Covers all 8 `.ps1` flags: `-Yes`, `-PrefixPath`, `-WorkspacePath`, `-EnableClaudeBridge`, `-SkipSmoke`, `-WithPersonalOs`, `-NoPersonalOs`, `-MigrateLegacy`.

### Changed
- **Zone.Identifier remediation hint** extended with a 4th option: re-run with `-NoPowerShell` to bypass the `.ps1` entirely.

### Tests
- `foundry-server/tests/test_foundry_server.py`: 33 -> **46** tests (+13 for new `TestWindowsFallback` class). Validates R1 hardening preservation, sentinel setup/check pattern, the 8 PS-to-Python arg translations, all 3 fallback-reachable code paths, and the `.ps1`'s sentinel-write placement (before `$ErrorActionPreference` and before the Python invocation).
- Combined post-v0.3.1: **89 tests** (46 foundry + 43 personal-os).

### Notes
- The fallback is reachable from 3 code paths: (1) `-NoPowerShell` flag, (2) neither PS executable in PATH, (3) PS1 invoked but sentinel absent. Real install failures (PS1 ran, Python failed) are NOT auto-retried — the sentinel correctly distinguishes "PS1 didn't start" from "PS1 ran and Python failed."
- R1 hardening preserved: NO `-ExecutionPolicy Bypass`, NO dot-source, NO `-Command`, `-NoProfile -NonInteractive -File` only. `pwsh.exe` preferred over `powershell.exe`. Python detection still tries `python.exe -> python3.exe -> py.exe`.

## [0.3.0] — 2026-05-18

Personal-os merge. `joogy06/vs-code-personal-os` (the v0.1 KIT release shipped 2026-05-12) is subtree-merged into vs-code-foundry under `personal-os/` with full history preserved. KIT (`@kit` universal-altitude persona) now ships alongside the forge/bob/alf/pa cascade. Two MCP servers ship by default. The source repo is archived as of 2026-05-18 with a README banner pointing here.

### Added
- **Subtree merge of `joogy06/vs-code-personal-os`** under `personal-os/` (6 commits, no squash, full v0.1 KIT history preserved). `kit.agent.md` hoisted from `personal-os/agents/` to root `agents/` — 6 personas total now.
- **`personal-os-server`** — second Python stdlib MCP server registered alongside `foundry-server` in the workspace `.vscode/mcp.json`. 14 tools (`kit_health`, `kit_status`, `kit_refresh`, `kit_task_{create,update,list}`, `kit_scaffold_project`, `kit_queue_prompt`, `kit_outbox_show`, `kit_inbox_{list,resolve}`, `kit_note_preference`, `kit_resume`, `kit_register_workspace`). State subtree at `~/.vs-code-foundry/personal-os/` (kit.db, events.jsonl, state/, outbox/<ws>/, inbox/<ws>/).
- **`installer/install-foundry.py` v0.3.0 flags**: `--with-personal-os` (default ON; installs second server + state subtree + double-registers in mcp.json), `--migrate-legacy` (opt-in migration of a pre-existing `~/.vs-code-personal-os/` v0.1 state directory).
- **`installer/install-personal-os.py` shim** — delegates to `install-foundry.py --with-personal-os`. Provides a discoverable entry point for users migrating from the pre-merge v0.1 personal-os installer.
- **AGENTS.md R12** (anti-over-engineering — personal-os subsystem only) and **R13** (two-server topology + state isolation) — defines strict boundaries: namespaced tools (`foundry_*` vs `personal_os_*`), `~/.vs-code-foundry/personal-os/` subtree, read-only access to foundry state via `sqlite3 mode=ro` URI, one-way information flow.
- **Personal-os subsystem section** in `PROJECT.md` pointing at `personal-os/PROJECT.md` for the deep dive. `INSTALL.md` gains a "Personal-os subsystem layout" subsection documenting the tree under `~/.vs-code-foundry/personal-os/`. `index.md` gains pointers to `personal-os/docs/kit-functional-spec.md`, `personal-os/docs/kit-deliberation-2026-05-12.md`, and the rev 1 (historical) + rev 2 (current) contract maps.

### Changed
- **Installer fail-fast on legacy state**: if `~/.vs-code-personal-os/` (the pre-merge v0.1 location) exists, the installer stops with a clear 3-option remediation message (migrate via `--migrate-legacy` / preserve via `PERSONAL_OS_HOME` env var / delete). No silent overwrite or merge of legacy state.
- **`.vscode/mcp.json` template** rewritten to register BOTH `foundry-server` and `personal-os-server` with absolute Python paths (R5). 4-case merge logic in the installer covers fresh / foundry-only-present / personal-os-only-present / both-present scenarios.
- **`verify-foundry-setup.{sh,cmd,ps1}`** extended from 9 to **12 G-checks** (added: personal-os server file, personal-os state subtree, two-server mcp.json double-registration).
- **AGENTS.md** reconciled to R1-R13 (foundry's original R1-R11 + personal-os's R11 anti-over-engineering renamed to R12 with subsystem-scope carve-out + new R13).
- **`personal-os/AGENTS.md`** marked HISTORICAL — superseded by the root AGENTS.md.

### Tests
- `foundry-server/tests/test_foundry_server.py`: 30 → **33** (+3 for two-server mcp.json validation in WP-04 — covers the 4-case merge plus absolute-path check on both `command` values plus `args[1]` `.py` check on both).
- `personal-os/personal-os-server/tests/test_personal_os_server.py`: 42 → **43** (+1 for `FOUNDRY_HOME` env override on the persona-zoo enumerator in WP-09 — confirms the persona registry reads from `${FOUNDRY_HOME:-~/.vs-code-foundry}/agents/`, the single canonical dir post-collapse).
- Combined: **76 tests**. Documented combined invocation in root `AGENTS.md` "Build / test / lint" section.

### Notes
- Source repo `joogy06/vs-code-personal-os` enters a tombstone period (README banner + pinned issue pointing here) before being archived. Subtree merge keeps the full 6-commit history queryable via `git log -- personal-os/`.
- Cross-CLI deliberation log: design phase ran Claude (1020-line plan) + Codex challenger (4 must-fixes integrated) + Gemini analyst (3 best-practice refinements integrated). All three reviews shaped the final 16-WP decomposition.
- Design doc: [`docs/plans/2026-05-18-personal-os-merge-design.md`](docs/plans/2026-05-18-personal-os-merge-design.md).

## [0.2.0] — 2026-05-15

Microsoft Agent Skills alignment. Minor version bump because the default skill install path changes; backward-compat symlink keeps v0.1.x consumers working through v0.2.x.

### Provenance
On 2026-05-13 Microsoft announced [Agent Skills in Visual Studio](https://devblogs.microsoft.com/visualstudio/agent-skills-in-visual-studio/) (Insiders), standardizing on the [agentskills.io](https://agentskills.io/specification) spec — the same spec Foundry adopted in v0.1.x. MS Copilot auto-discovers skills from `.github/skills/`, `~/.copilot/skills/`, `~/.claude/skills/`, and `~/.agents/skills/`. This release aligns Foundry's install path with that standard so the skill family is auto-discovered natively — no `foundry_skill_invoke` MCP call required.

### Changed
- **Default skill install path**: foundry's `vs-code-copilot-foundry` family now installs to `~/.copilot/skills/vs-code-copilot-foundry/` (the MS-standardized global path), not `~/.vs-code-foundry/skills/vs-code-copilot-foundry/` as in v0.1.x. `foundry-server`'s `SkillRegistry` reads from the new path; `foundry_home` is no longer consulted for skill enumeration (still used for state files: config, tasks.db, actions.jsonl).
- **`skill["source"]` field**: the value flips from `"foundry"` to `"copilot"` for skills returned from the MS-standardized path. The Claude side still reads `"claude"`. **Breaking-change-class** for any downstream client parsing `skill["source"] == "foundry"` — no current consumer in this codebase reads that field, but downstream MCP clients may need updates.
- **`AGENTS.md` R2**: reframed to clarify the rule is about foundry-server's posture toward Claude state, not a universal claim about `~/.claude/skills/` being off-limits to the broader ecosystem. Adds an explicit note that VS Copilot's native auto-read of `~/.claude/skills/` is out-of-scope for R2.
- **`templates/.github/agents/README.md`**: "See also" links and a new "Sibling: `.github/skills/`" section reflect the four-path MS-standardized discovery set.

### Added
- **`install_workspace_skills_scaffold()`** in the installer: creates `<workspace>/.github/skills/` with a small README pointing users to the MS-standardized workspace-level skill discovery path. Idempotent.
- **`templates/.github/skills/README.md`**: the deployed scaffold README (33 lines). Documents the layout, how `.github/skills/` relates to `.github/agents/` / `~/.copilot/skills/` / `~/.claude/skills/`, and links to the Microsoft announcement and agentskills.io spec.
- **Backward-compat symlink**: `~/.vs-code-foundry/skills/vs-code-copilot-foundry` → canonical path. Created on every install (fresh OR upgrade). Wrapped in try/except so Windows hosts without Developer Mode get a warning and continue. Documented as removable in v0.3.x.
- **`PROJECT.md` "Relationship to Microsoft Visual Studio Agent Skills"** section explaining the alignment, where Foundry installs, and what value Foundry's orchestration layer adds beyond MS's native discovery.

### Tests
- 27 → 30. New `TestSkillRegistryPathStandardization` class with 3 tests:
  - `test_skill_list_reads_from_copilot_path` — asserts the new canonical path is in the discovery set and `source` reads `"copilot"`.
  - `test_skill_list_does_not_read_vs_code_foundry_skills_path` — asserts the v0.1.x path AND `FOUNDRY_HOME/skills/` are NOT in the discovery set.
  - `test_skill_list_dual_opt_in_unchanged` — re-verifies the v0.1.3 F4 dual-opt-in matrix (config × per-call) across the path move.
- Existing `TestSkillRegistry` and `TestClaudeSkillsDualOptIn` fixtures updated to plant their skills under `<HOME>/.copilot/skills/` with `HOME=tmpdir` isolation.

### Notes
- The backward-compat symlink is **temporary**. v0.3.x will document its removal once enough time has passed for hand-coded path consumers to migrate. Single-source-of-truth migration; no dual-read knob added to foundry-server.
- Windows symlink creation requires Developer Mode or admin. The installer wraps the symlink call in `try / except OSError` and continues on failure — the new canonical location works regardless; the legacy symlink is purely convenience.
- Design doc: [`docs/plans/2026-05-15-v020-ms-agent-skills-alignment-design.md`](docs/plans/2026-05-15-v020-ms-agent-skills-alignment-design.md).

## [0.1.3] — 2026-05-13

Cleanup bundle. Three minor items deferred from the v0.1.2 Codex review.

### Fixed
- **F4 (moderate)**: `foundry_health` bypassed the documented Claude-skills dual-opt-in. `SkillRegistry` stored `read_claude_skills` as a constructor flag set from config → any health call leaked the `~/.claude/skills/` count when config opted in, even if the caller never asked. Refactored to per-call `include_claude` parameter, dual-opt-in enforced at the tool layer (`caller_param AND config_flag`).
- **F6 (minor)**: `foundry-server/foundry_server.py:758` (foundry_design coordinator subprocess) hardcoded `"python3"` — same bug pattern as F1 in the installer. Now uses `sys.executable`. Dead code path in v0.1.x, fixed proactively.

### Changed
- **F5 (minor)**: Relaxed AGENTS.md R1 PowerShell line cap. New two-tier rule — 250 lines for read-only verifiers / installers with no complex flow; 200 lines if the script has conditional logic, function definitions, or non-trivial loop bodies. The rule now describes what it actually protects against.
- AGENTS.md R7 stale test count refreshed: 19 → 27 unit tests.

### Tests
- 23 → 27. New `TestClaudeSkillsDualOptIn` class with 4 tests covering the full F4 matrix (config × per-call); uses `HOME=tmpdir` to avoid touching the real `~/.claude/`.

### Notes
- No `.cmd` / `.ps1` files were touched, so no Windows handover round was needed for this bundle.
- Design doc: [`docs/plans/2026-05-13-v013-cleanup-design.md`](docs/plans/2026-05-13-v013-cleanup-design.md).
- Corrected a misdescription in `tasks.md` that was added during v0.1.2 release-prep (the original F4 task entry described a non-existent `_check_cli` bug instead of the real `SkillRegistry` issue).

## [0.1.2] — 2026-05-12

Three Codex GPT-5 verified bugfixes. All findings reproduced live before patches were written under the `cross-cli-deliberation` Gate-2 protocol — zero false positives.

### Fixed
- **F1 (critical) — Windows installer**: `installer/install-foundry.py` hardcoded `python3` for prerequisite check, smoke test, and one-click MCP deeplink. Replaced with `sys.executable` + `sys.version_info` check on the running interpreter. Fixes hardened Windows where only `python.exe` or `py.exe` is on PATH.
- **F2 (critical) — `JobManager.spawn`**: pre-closed `stdin` before `_watch` called `proc.communicate()`, raising `ValueError: I/O operation on closed file` on every stdin-backed job. This silently broke `foundry_codex` — the marquee cross-model challenger tool. Refactored to carry stdin on the `Job` dataclass and pass via `communicate(input=...)`. No-stdin path also tightened to `subprocess.DEVNULL` to prevent the child from inheriting the JSON-RPC server's stdin.
- **F3 (moderate) — path traversal**: `_handle_resources_read` for both `foundry://design/<name>` and `foundry://agents/<name>` appended the URI suffix directly to the base path without normalization, allowing `foundry://design/../../PROJECT.md` to read arbitrary files under the workspace. Added `_safe_resolve_under` helper that rejects path separators + verifies containment via `Path.resolve().relative_to()`.
- **Windows installer post-merge fixes** (caught during PR #1 validation on Windows 11 + pwsh 7.6.1):
  - `install-foundry.cmd`: escaped parens in an echo inside an `if (...)` block (cmd parser was closing the block early).
  - `install-foundry.ps1`: replaced `Split-Path -LiteralPath X -Parent` (which throws on PowerShell 7.6.1) with `$PSScriptRoot` directly.

### Tests
- 19 → 23. New `TestJobManagerStdin` (1 test, direct `JobManager` import for the in-process thread) and `TestResourceTraversal` (3 tests, via `ServerProcess` JSON-RPC).
- Side-fix to `ServerProcess` subprocess invocation: `["python3", ...]` → `[sys.executable, ...]` so the test suite is portable to Windows (same F1 pattern).

### Notes
- Cross-machine handover protocol introduced: `remote_claude.md` (git-synced bridge for Claude sessions across Linux dev box ↔ Windows laptop).
- Design doc: [`docs/plans/2026-05-11-f1-f2-f3-bundle-design.md`](docs/plans/2026-05-11-f1-f2-f3-bundle-design.md).

## [0.1.1] — 2026-05-11

Windows installer hardening + cross-platform Python fix + R&D documentation moved into the repo.

### Added
- Windows-hardened installer wrappers: `installer/install-foundry.cmd` and `installer/install-foundry.ps1`. **No `-ExecutionPolicy Bypass`, no dot-source, no `-Command`** — uses `-NoProfile -NonInteractive -File`. Prefers PowerShell 7+ (`pwsh.exe`), falls back to 5.1 (`powershell.exe`). Detects Zone Identifier ADS and prints 3-option remediation.
- Windows post-install verifiers: `installer/verify-foundry-setup.cmd` + `installer/verify-foundry-setup.ps1`. Nine G-checks (foundry home, server file, 5 personas, config.json, skill family, Python, optional CLIs, Claude bridge state, MCP smoke).
- `.gitattributes` for line-ending normalization (LF for code/markdown, CRLF for `.cmd`/`.bat`/`.ps1`).
- Documentation moved into the repo from internal-rnd: `docs/design.md`, `docs/spec-review.md`, `research/2026-05-11/01..05-*.md`, `research/2026-05-11/foundry-server-sketch.md`.

### Fixed
- Workspace `.vscode/mcp.json` written by the installer now uses `sys.executable` (the absolute Python path) instead of the string `"python3"` — fixes the "no `python3` on PATH" trap on Windows.

## [0.1.0] — 2026-05-11

Initial release.

### Added
- 5 custom Copilot personas at `agents/{foundry,forge,bob,alf,pa}.agent.md` — full bodies, not thin wrappers around Claude Code agents.
- `foundry-server/foundry_server.py` — Python stdlib MCP server, ~1080 LOC, MCP spec 2025-11-25, 15 surfaced tools (16 with hidden `foundry_claude` bridge), Tasks primitive, sampling, 3 resource families (`foundry://config`, `foundry://agents/<name>`, `foundry://design/<file>`).
- `foundry-server/tests/test_foundry_server.py` — 19 unit tests across 9 classes, all pass in ~4 seconds (stdlib `unittest`, no external deps).
- `skills/vs-code-copilot-foundry/` — parent SKILL.md + 8 references (3 fleshed, 5 stubs).
- `templates/` — workspace assets (AGENTS.md, `.vscode/mcp.json` with `servers` key, `.github/copilot-instructions.md`, `.github/agents/README.md`).
- POSIX installer: `install-foundry.sh` + `install-foundry.py` + `verify-foundry-setup.sh`.
- MIT LICENSE.

### Architecture decisions
- **Standalone fork**: installs to `~/.vs-code-foundry/`, NOT `~/.claude/`. Works without Claude Code.
- **Display-name model strings** in persona frontmatter (`'Claude Opus 4.7 (anthropic)'`), not IDs. Portable across VS Code / Copilot CLI / JetBrains / Visual Studio.
- **Optional Claude bridge** (`foundry_claude` MCP tool) — OFF by default. Only mechanism that touches Claude CLI; subprocess only, never reads `~/.claude/` files directly.
- **Both `tools.tasks: true` AND top-level `tasks: {}`** declared in `initialize` — let the client pick whichever shape it parses.

[unreleased]: https://github.com/joogy06/vs-code-foundry/compare/v0.3.3...HEAD
[0.3.3]: https://github.com/joogy06/vs-code-foundry/releases/tag/v0.3.3
[0.3.2]: https://github.com/joogy06/vs-code-foundry/releases/tag/v0.3.2
[0.3.1]: https://github.com/joogy06/vs-code-foundry/releases/tag/v0.3.1
[0.3.0]: https://github.com/joogy06/vs-code-foundry/releases/tag/v0.3.0
[0.2.0]: https://github.com/joogy06/vs-code-foundry/releases/tag/v0.2.0
[0.1.3]: https://github.com/joogy06/vs-code-foundry/releases/tag/v0.1.3
[0.1.2]: https://github.com/joogy06/vs-code-foundry/releases/tag/v0.1.2
[0.1.1]: https://github.com/joogy06/vs-code-foundry/releases/tag/v0.1.1
[0.1.0]: https://github.com/joogy06/vs-code-foundry/releases/tag/v0.1.0
