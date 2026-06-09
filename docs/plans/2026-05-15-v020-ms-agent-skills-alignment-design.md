# Design: v0.2.0 — Microsoft Agent Skills Alignment

> **Provenance**: Microsoft announced "Agent Skills in Visual Studio" (Insiders) on 2026-05-13 — see https://devblogs.microsoft.com/visualstudio/agent-skills-in-visual-studio/. MS standardized on `agentskills.io` spec (same one we adopted) + auto-discovery from `.github/skills/`, `~/.copilot/skills/`, `~/.claude/skills/`, `~/.agents/skills/`. Our v0.1.x global path `~/.vs-code-foundry/skills/` is now off-standard — foundry's skill family is NOT auto-discovered by VS Copilot or VS Code Copilot natively, forcing users to invoke through foundry-server. This bundle relocates to the standard, updates documentation to acknowledge the alignment, and adds a workspace-level `.github/skills/` scaffold so user-authored project skills get the same auto-discovery.

## Goal

Align vs-code-foundry's skill installation path with the Microsoft-standardized auto-discovery set so:

1. Foundry's `vs-code-copilot-foundry` skill family is auto-discovered by VS Copilot, VS Code Copilot, and any agentskills.io-conformant client — without requiring a `foundry_skill_invoke` MCP call.
2. The installer scaffolds a workspace-level `.github/skills/` directory with a small README so users can drop project-specific skills there and have MS Copilot pick them up.
3. The documentation (PROJECT.md, README.md, AGENTS.md R2) honestly reflects the new world state — foundry sits *alongside* the new MS-standard discovery rather than parallel-inventing.

Ships as **v0.2.0** (minor bump — small behavior change in default install path; backward-compat handled).

## Non-goals

- New MCP tools, persona changes, or runtime behavior changes beyond the skill path
- A VSIX wrapper to mirror MS's Insiders skills panel (still tasks.md #10, deferred — v2 territory)
- Submitting foundry skills to `github/awesome-copilot` (premature; SKILL.md families need to mature first)
- Enumerating `~/.agents/skills/` from foundry-server (MS-listed but lower-traffic; let MS Copilot pick those up natively if anyone uses them)
- Renaming the skill family from `vs-code-copilot-foundry` to something shorter (separate concern, would break URL/path references in the wild)
- Touching the foundry_codex / foundry_gemini / foundry_claude cross-CLI bridge or any cross-CLI semantics
- The PowerShell 7.6 `Split-Path` upstream bug (still deferred — separate from foundry)

## Approach

Three locked decisions baked in (orchestrator's leans accepted; surface to user at design-approval gate):

### Decision 1 — Backward-compat strategy: **migrate + symlink (option C)**

Installer creates the new path `~/.copilot/skills/vs-code-copilot-foundry/` as the canonical home. Server reads from `~/.copilot/skills/` by default. For users upgrading from v0.1.x where `~/.vs-code-foundry/skills/vs-code-copilot-foundry/` already exists with content:

- If the existing dir is a regular directory with content → migrate (copy to new location, replace the old dir with a symlink to the new one).
- If it's already a symlink → idempotent; leave as-is.
- If it doesn't exist → no migration; just create the new path fresh.

The symlink is **temporary** and documented as removable in a future v0.3.x. v0.2.x retains it for one minor version so anyone with hand-coded absolute paths or custom MCP clients pointing at the old location keeps working.

Rationale: hard relocate (option A) breaks existing setups silently; dual-read (option B) leaves foundry-server carrying two paths forever, adding a config knob that nobody'll ever flip. C is the cleanest single-source-of-truth migration.

### Decision 2 — AGENTS.md R2 wording: **update (option B)**

Current R2 says "Foundry NEVER touches `~/.claude/`" — accurate for foundry-server. But the broader Copilot ecosystem (VS Copilot Insiders today, VS Code Copilot probably later) now natively reads `~/.claude/skills/`. Keeping the current wording without context implies foundry-server is alone in *refusing* to read `~/.claude/` for some safety reason — actually it's just a defensive posture about *our* server's behavior, not a universal claim.

The fix: keep R2's content (foundry-server still gates Claude-skills enumeration behind dual-opt-in — the F4 fix protects it), but add a clarifying paragraph noting that MS Copilot's native auto-discovery of `~/.claude/skills/` is out of foundry's scope. Distinguishes "foundry-server's posture toward Claude state" from "the user's broader Copilot ecosystem's behavior."

### Decision 3 — Workspace `.github/skills/` scaffold: **yes**

Installer creates an empty `.github/skills/` directory in the workspace with a small `README.md` explaining:
- Drop project-specific skills here as `SKILL.md` files
- MS Copilot (VS + VS Code) auto-discovers from this path
- Foundry's persona files live in `.github/agents/` — different layer

Lightweight value-add. Installer already deploys `.github/agents/`; adding `.github/skills/` parallel is one extra `mkdir + write README`.

## Components

### `foundry-server/foundry_server.py`

**Single-line behavior change**:

```python
# Was (line 308):
self.foundry_skills_root = foundry_home / "skills"

# Becomes:
# The foundry-installed family lives in the MS-standardized global path,
# alongside any other Copilot skills the user may have. The `foundry_home`
# arg is now used only for state files (tasks.db, actions.jsonl, config.json).
self.foundry_skills_root = Path.home() / ".copilot" / "skills"
```

**Rename internal attribute** (cosmetic, single search/replace): `foundry_skills_root` → `copilot_skills_root`. The "source" tag in the response payload also flips from `"foundry"` → `"copilot"`. **Note**: this is a tiny external behavior change — any client parsing `skill["source"] == "foundry"` will need to update. Currently no consumer in our codebase does; safe.

**VERSION** at line 34 bumps from `"0.1.3"` → `"0.2.0"`.

### `installer/install-foundry.py`

**`install_skill_family()` rewrite** (lines 138-148):

Currently:
```python
def install_skill_family(foundry_home: Path):
    """Copy the skill family to ~/.vs-code-foundry/skills/."""
    skills_dest = foundry_home / "skills"
    skills_dest.mkdir(parents=True, exist_ok=True)
    src = SOURCE_ROOT / "skills" / "vs-code-copilot-foundry"
    dst = skills_dest / "vs-code-copilot-foundry"
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    info(f"Installed skill family: {dst}")
```

Becomes:
```python
def install_skill_family(foundry_home: Path):
    """Copy the skill family to ~/.copilot/skills/ (Microsoft Agent Skills
    standardized global path). Handle backward-compat for users upgrading
    from v0.1.x where the family lived under ~/.vs-code-foundry/skills/."""
    copilot_skills_dir = Path.home() / ".copilot" / "skills"
    copilot_skills_dir.mkdir(parents=True, exist_ok=True)
    new_dst = copilot_skills_dir / "vs-code-copilot-foundry"
    src = SOURCE_ROOT / "skills" / "vs-code-copilot-foundry"

    # Always install fresh content at the new canonical location
    if new_dst.exists() and not new_dst.is_symlink():
        shutil.rmtree(new_dst)
    elif new_dst.is_symlink():
        new_dst.unlink()
    shutil.copytree(src, new_dst)
    info(f"Installed skill family: {new_dst}")

    # Backward-compat: if v0.1.x location exists as a regular dir, replace
    # with a symlink to the new canonical location. Skip if already a symlink
    # (idempotent). Document removal in v0.3.x.
    legacy = foundry_home / "skills" / "vs-code-copilot-foundry"
    legacy_parent = foundry_home / "skills"
    if legacy.exists() and not legacy.is_symlink():
        info(f"Migrating v0.1.x skill location: {legacy} -> symlink")
        shutil.rmtree(legacy)
        legacy.symlink_to(new_dst)
    elif not legacy.exists():
        # Fresh install: create the symlink so any user with hardcoded
        # paths into ~/.vs-code-foundry/skills/ keeps working through v0.2.x
        legacy_parent.mkdir(parents=True, exist_ok=True)
        legacy.symlink_to(new_dst)
        info(f"Created backward-compat symlink: {legacy} -> {new_dst}")
    # Else: already a symlink (idempotent re-install) — leave as-is
```

**New helper `install_workspace_skills_scaffold()`** (called from the workspace-install path, sibling to `install_workspace_agents()`):

```python
def install_workspace_skills_scaffold(workspace: Path):
    """Create .github/skills/ with a README pointing users to the
    MS-standardized workspace-level skill discovery path."""
    skills_dir = workspace / ".github" / "skills"
    skills_dir.mkdir(parents=True, exist_ok=True)
    readme = skills_dir / "README.md"
    if not readme.exists():
        readme.write_text(WORKSPACE_SKILLS_README_TEMPLATE)
        info(f"Created workspace skills scaffold: {skills_dir}")
    else:
        info(f"Workspace skills scaffold already present: {skills_dir} (left alone)")
```

`WORKSPACE_SKILLS_README_TEMPLATE` is a module-level string constant (~30 lines of markdown — see "Templates" below).

**`write_config()` version bump** at line 154: `"version": "0.1.3"` → `"version": "0.2.0"`.

### `templates/.github/skills/README.md` (NEW)

Per-workspace skills directory README. Deployed by the new `install_workspace_skills_scaffold()` helper. Content:

```markdown
# Workspace Agent Skills

Drop project-specific `SKILL.md` files here. Microsoft Visual Studio Copilot
(Insiders, 2026-05-13+) and GitHub Copilot CLI auto-discover skills from this
path. The agentskills.io specification is the canonical format.

## Layout

    .github/skills/
      my-skill-name/
        SKILL.md           # the skill definition (frontmatter + body)
        templates/         # optional supporting files
        examples/          # optional supporting files
      another-skill/
        SKILL.md

## What goes here vs. elsewhere

- `.github/skills/` (this directory) — **workspace-level skills** scoped to
  this project. Auto-discovered by MS Copilot per the agentskills.io spec.
- `.github/agents/` (sibling) — **personas / agents**, e.g., `@foundry`,
  `@forge`, `@bob`, `@alf`, `@pa`. Different layer; agents orchestrate work
  and may invoke skills.
- `~/.copilot/skills/` — **global skills** available across all workspaces.
  Foundry's `vs-code-copilot-foundry` family installs here.
- `~/.claude/skills/` — Claude Code's global skills; also auto-read by VS
  Copilot Insiders per the MS announcement.

## See also

- https://devblogs.microsoft.com/visualstudio/agent-skills-in-visual-studio/
- https://agentskills.io/specification
- https://github.com/github/awesome-copilot — curated community skills
```

### `templates/.github/agents/README.md` (UPDATE)

Add a section pointing out the sibling `.github/skills/` scaffold and the MS-standardized paths. Current file is 1 file; add ~15 lines.

### `PROJECT.md` (UPDATE)

In the "Tech Stack" table (currently around line 14), update the skill stack row from "agentskills.io spec" to "agentskills.io spec (Microsoft-standardized as of 2026-05-13)".

Add a new short subsection after the Components table titled "Relationship to Microsoft Visual Studio Agent Skills" explaining:
- We use the same spec MS standardized on
- Our skill family installs to the MS-standardized global path `~/.copilot/skills/`
- Foundry adds the *orchestration layer* MS doesn't: cross-CLI delegation, multi-phase workflow cascade, async MCP-Tasks-primitive jobs

Estimated ~30 lines of additions.

### `README.md` (UPDATE)

Add a short "Microsoft Agent Skills alignment" paragraph in the existing intro or features section. ~5 lines. Acknowledges the standard and points to PROJECT.md for the detailed comparison.

### `AGENTS.md` R2 (UPDATE)

Current R2 table row 2 ("Skill enumeration"): preserve the content but reframe slightly to clarify it's about foundry-server's posture, not a universal claim about `~/.claude/skills/` being off-limits. Add an explicit note about MS Copilot's native auto-read. ~10 lines of additions.

### `CHANGELOG.md` (UPDATE)

New `## [0.2.0] — 2026-05-15` section above the v0.1.3 entry. Documents the relocation, the workspace scaffold, the documentation refresh.

### `history.md` (UPDATE)

New session entry for v0.2.0. Standard pattern matching the v0.1.3 entry — trigger, WPs, verification evidence, deferred items.

### `tasks.md` (UPDATE)

Mark the "MS Agent Skills standardization" item as done (it doesn't exist yet — add the entry to the Done table directly).

## Data flow

No change. Skill enumeration still goes:
- Caller invokes `foundry_skill_list` MCP tool with optional `family=` filter and `include_claude=` flag.
- Server's `SkillRegistry.list()` reads `~/.copilot/skills/` always; reads `~/.claude/skills/` only when both `include_claude=True` AND `config.read_claude_skills=True` (F4 dual-opt-in, unchanged).
- Response payload shape unchanged except `"source"` field on each skill changes from `"foundry"` → `"copilot"` (cosmetic; no current consumer).

## Error handling

No new error paths. Backward-compat migration in `install_skill_family()`:

- Race condition: if another process touches `~/.copilot/skills/vs-code-copilot-foundry/` mid-install, `shutil.copytree` will raise. Acceptable — installer is a one-shot, not concurrent.
- Permission errors: if `~/.copilot/` is not writable (very unusual on POSIX/Windows user profiles), surface the exception with the existing installer's `err()` + `sys.exit(2)` pattern. No new handling needed.
- Symlink creation on Windows: `Path.symlink_to()` requires either Developer Mode or admin. If symlink creation fails, log a warning and fall through — the new location is the source of truth; the legacy symlink is purely convenience. `try / except OSError` around the symlink calls.

## Testing

### Unit-test additions (`foundry-server/tests/test_foundry_server.py`)

Three new test cases in `TestSkillRegistry` (or a new `TestSkillRegistryPathStandardization` class — bob can choose what fits):

1. **`test_skill_list_reads_from_copilot_path`** — plant a skill at `<tmp>/.copilot/skills/foo/SKILL.md` with frontmatter `name: foo`; assert `foundry_skill_list` returns it with `source: "copilot"`.
2. **`test_skill_list_does_not_read_vs_code_foundry_skills_path`** — plant a skill at `<tmp>/.vs-code-foundry/skills/foo/SKILL.md`; assert it's NOT returned (path is no longer in the discovery set).
3. **`test_skill_list_dual_opt_in_unchanged`** — re-uses the F4 dual-opt-in matrix to confirm Claude-skills enumeration still requires both config flag AND per-call param (regression coverage for the v0.1.3 fix).

Uses `HOME=tmpdir` so tests don't touch the real `~/.copilot/`.

### Installer smoke test (manual, documented)

Run:
```bash
python3 installer/install-foundry.py --yes --prefix /tmp/foundry-v020-test-$(date +%s) --skip-smoke
```

Verify:
- `~/.copilot/skills/vs-code-copilot-foundry/SKILL.md` exists with current content
- `<prefix>/skills/vs-code-copilot-foundry` is a symlink to the above
- Test idempotent re-run: install again with same args; no errors; symlink unchanged
- (If `--workspace` flag used) `.github/skills/README.md` exists in the target workspace

### Expected test count

24 → 27 (matches: 27 existing + 3 new). All green on CI matrix (ubuntu-latest + macos-latest × Python 3.10/3.11/3.12).

## Performance

No measurable impact. `Path.home() / ".copilot" / "skills"` is the same syscall cost as `foundry_home / "skills"`. Symlink creation adds one `symlink(2)` call per install — negligible.

## Open questions / risks

| Risk | Likelihood | Mitigation |
|---|---|---|
| User has an existing `~/.copilot/skills/` with their own `vs-code-copilot-foundry` family (unrelated) | Very low — this name is foundry-specific | Installer's `shutil.rmtree` warns / proceeds. Document the namespace in PROJECT.md so future skill-family authors avoid the name. |
| Windows symlink creation fails (no Developer Mode, not admin) | Moderate on hardened-enterprise Windows | Wrap in try/except OSError; emit a warning + continue. The new canonical location works regardless; the legacy symlink is convenience only. |
| Downstream client parses `skill["source"] == "foundry"` | Very low — no current consumer | Document in CHANGELOG breaking-change-class section: `source` value changed from "foundry" to "copilot". |
| Schema drift between foundry's installed skills and MS Copilot's parser expectations | Low — both use agentskills.io spec | Validate one SKILL.md from the family against the published agentskills.io schema as part of installer smoke. (NOT in this bundle — flagged for tasks.md.) |
| User installed foundry into a custom `--prefix` (not default `~/.vs-code-foundry/`) and the legacy symlink at `<prefix>/skills/vs-code-copilot-foundry` collides with something | Very low | Installer already handles this by replacing on conflict; backward-compat symlink also handled the same way. |

## Work-package plan for @bob

| WP | Title | Files | LOC | Verification |
|---|---|---|---|---|
| **WP1** | Server: relocate `foundry_skills_root` to `~/.copilot/skills/`, rename internal attribute, update `"source"` tag | `foundry-server/foundry_server.py` | ~6 prod | `grep -n 'copilot_skills_root\|".copilot"' foundry_server.py` shows the new path; 27/27 existing tests still pass (the v0.1.3 dual-opt-in tests should NOT need changes — they plant their own paths via `HOME=tmpdir`). |
| **WP2** | Server: add 3 regression tests for new path semantics | `foundry-server/tests/test_foundry_server.py` | ~80 test | `python3 -m unittest tests.test_foundry_server -v` reports 30/30 pass. |
| **WP3** | Installer: rewrite `install_skill_family()` for new path + backward-compat symlink; add `install_workspace_skills_scaffold()`; add `WORKSPACE_SKILLS_README_TEMPLATE` constant | `installer/install-foundry.py` | ~50 prod | Smoke test as documented above. Manual verification: fresh install on a clean prefix; upgrade install on a directory pre-populated at the v0.1.x location. |
| **WP4** | Templates: new `templates/.github/skills/README.md`; update `templates/.github/agents/README.md` with sibling section | `templates/.github/skills/README.md`, `templates/.github/agents/README.md` | ~50 lines new + ~15 lines update | Files exist; content matches the spec above. |
| **WP5** | Documentation: PROJECT.md + README.md + AGENTS.md R2 + CHANGELOG.md + history.md + tasks.md | 6 files | ~120 docs | Spot-read each; ensure cross-refs are coherent. |
| **WP6** | Release prep: bump VERSION to `"0.2.0"` in both `foundry_server.py:34` and `install-foundry.py:154` | 2 files | 2 prod | `grep VERSION foundry_server.py install-foundry.py` shows `0.2.0`. |
| **WP7** | Branch + commits + PR | (git only) | n/a | 6 commits on `feature/v0.2.0-ms-agent-skills-alignment` (one per WP1-6); PR opened (no auto-merge); follows the v0.1.2 / v0.1.3 landing pattern (merge-commit strategy `gh pr merge --merge`). |

Branch name: `feature/v0.2.0-ms-agent-skills-alignment`.

Commit messages (per R6: no `Co-Authored-By: Claude`, < ~80 char subject):

```
WP1: Relocate foundry_skills_root to ~/.copilot/skills/ (MS Agent Skills standard)
WP2: Add regression tests for v0.2.0 skill path standardization
WP3: Installer migrates to ~/.copilot/skills/ + backward-compat symlink + workspace scaffold
WP4: Add templates/.github/skills/README; update .github/agents/README sibling section
WP5: Documentation refresh for MS Agent Skills alignment (PROJECT/README/AGENTS/CHANGELOG/history/tasks)
WP6: Bump VERSION to 0.2.0 in foundry_server.py and install-foundry.py
```

## Exit criteria (bob must verify all before claiming COMPLETE)

- [ ] 30/30 tests pass (`cd foundry-server && python3 -m unittest tests.test_foundry_server -v`)
- [ ] `grep -n '"foundry"' foundry-server/foundry_server.py` returns no live-code matches in the SkillRegistry response (only comments/test data); the `"source"` field for foundry's family now reads `"copilot"`.
- [ ] Manual install smoke (Linux): `python3 installer/install-foundry.py --yes --prefix /tmp/foundry-v020-test-$(date +%s) --skip-smoke` → exits 0; `~/.copilot/skills/vs-code-copilot-foundry/SKILL.md` exists; `<prefix>/skills/vs-code-copilot-foundry` is a symlink.
- [ ] Manual install smoke (workspace): `--workspace <path>` produces `.github/skills/README.md` in the target.
- [ ] `grep VERSION foundry-server/foundry_server.py install-foundry.py` shows `0.2.0` in both.
- [ ] PROJECT.md, README.md, AGENTS.md R2, CHANGELOG.md, history.md, tasks.md updated with internally-consistent cross-references.
- [ ] 6 commits on `feature/v0.2.0-ms-agent-skills-alignment`; PR opened (NOT auto-merged); branch pushed; CI green if the new GitHub Actions workflow fires.
- [ ] `remote_claude.md` handover entry written for Windows (FYI — bundle is Linux-only smoke-tested; Windows users will see the new path on next install).

## Provenance

- Microsoft announcement (2026-05-13): https://devblogs.microsoft.com/visualstudio/agent-skills-in-visual-studio/
- Compare/contrast write-up: this session's analysis of MS auto-discovery paths vs. foundry's `~/.vs-code-foundry/skills/` location
- F4 dual-opt-in fix in v0.1.3: `docs/plans/2026-05-13-v013-cleanup-design.md` — keeps the SkillRegistry's per-call `include_claude` mechanism intact; this v0.2.0 work doesn't undo it
- agentskills.io specification: https://agentskills.io/specification (canonical SKILL.md format; unchanged)

## See also

- `PROJECT.md` (will be updated by WP5)
- `AGENTS.md` R2 (will be updated by WP5)
- `CHANGELOG.md` (will be updated by WP5)
- `tasks.md` — v0.1.x backlog still has #2-6 (skill reference stubs), #7 (foundry_design coordinator), #8 (foundry-cli helper), #9 (module split), #10 (VSIX wrapper), #13-15 (strategic). NONE of these are touched by v0.2.0.
- `remote_claude.md` — cross-machine handover; will get a v0.2.0 FYI entry as part of WP5
