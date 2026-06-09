# Design: v0.1.3 Cleanup Bundle

> **Provenance**: Three items deferred from the 2026-05-11 Codex GPT-5 review. All already verified during that review (code inspection / `wc -l`). This is the cleanup pass before more substantive feature work. Bundle scope intentionally small — no architectural decisions.

## Goal

Close out the three minor items deferred from v0.1.2 and ship as v0.1.3:

| ID | Severity | Item | Why we're doing it now |
|---|---|---|---|
| **F4** | moderate | `foundry_health` reads `~/.claude/skills/` count without per-call opt-in (single-key, not the documented dual-key) | Constraint drift between AGENTS.md R2 and `foundry_server.py`. Small fix, real correctness issue, easy to leave bit-rotting if not addressed. |
| **F5** | minor | `verify-foundry-setup.ps1` is 227 lines vs AGENTS.md R1's 200-line cap | Pre-decided strategy (option **a**): relax R1 from 200 → 250 with explicit rationale. The 227-line file is read-only `Write-Host` formatting with no complex flow — the rule's intent is about complex logic in PS, which this isn't. |
| **F6** | minor | `foundry_server.py:758` foundry_design coordinator subprocess hardcodes `"python3"` (same bug pattern as F1; currently dead code) | Same fix as F1 for consistency. 3 LOC. Prevents the bug from surfacing when the coordinator script eventually lands. |

## Non-goals

- New tools, new tools, new tools surfaces, persona changes, installer features
- Filing the upstream PowerShell 7.6 `Split-Path` bug (out of repo scope; can happen separately)
- The `foundry_design` coordinator script itself (`tasks.md` #7 — still deferred)
- Refactoring `verify-foundry-setup.ps1` to Python (rejected in favor of relaxing R1)
- Anything in `docs/models.md` (separate retargeting workstream; not part of this bundle)

## Approach

Three small commits on `feature/v0.1.3-cleanup-bundle`, one PR. Each fix is independently small.

### F4 — Structural fix (clean per-call opt-in)

The current `SkillRegistry` stores `read_claude_skills` as an instance flag set at construction from config. `foundry_health` calls `self.skills.list()` which uses that flag → leaks count when config flag is true.

The fix:

1. **`SkillRegistry`**: drop the `read_claude_skills` instance attribute. Make `list()` accept `include_claude: bool = False` per call.
2. **`SkillRegistry.__init__`**: signature becomes `(self, foundry_home: Path)` — no flag. The config-flag check moves entirely into the caller.
3. **`foundry_skill_list`**: replaces the swap-and-restore pattern with `include_claude = bool(params.get("include_claude")) and config.get("read_claude_skills", False)`, then `self.skills.list(family_filter=family, include_claude=include_claude)`. Same dual-opt-in semantics, expressed as a per-call AND.
4. **`foundry_health`**: `self.skills.list()` with no args → only foundry skills counted.
5. **`main()`**: drop the `read_claude_skills=config.get("read_claude_skills", False)` arg from the `SkillRegistry()` call site (around line 1067). The config key is still read; it's just not stored on the instance.

Total diff: ~20 LOC modified, no new files.

**Regression test** (in `TestSkillRegistry` class): plant a fake skill at the foundry path + a fake skill at `~/.claude/skills/` (use a temp `HOME` to avoid touching the real one). Call `foundry_health` with config `read_claude_skills=true`; assert `skill_count` does NOT include the Claude skill. Call `foundry_skill_list({include_claude: true})`; assert it DOES include both. Same in reverse with `include_claude=false`.

Note: the existing `TestSkillRegistry` only plants one skill and asserts the `foundry_skill_list` default case works. We extend it to cover the dual-opt-in matrix.

### F5 — Relax R1 line cap, add rationale

**File**: `AGENTS.md` §R1, single table row at line 50.

**Current**:
```
| **No PowerShell scripts >200 lines without modules** | Keep wrappers thin; complex logic stays in Python |
```

**New**:
```
| **No PowerShell scripts >250 lines** (200 lines if the script contains conditional logic flow control, function definitions, or non-trivial loop bodies) | Keep wrappers thin; complex logic stays in Python. Read-only verifiers that are mostly `Write-Host` formatting are exempt up to 250. |
```

That's it. The verifier-side file (`installer/verify-foundry-setup.ps1`) is untouched. The rule now honestly describes what it's protecting against (complex flow control) vs cosmetic length.

No test (doc-only).

### F6 — `sys.executable` for foundry_design coordinator

**File**: `foundry-server/foundry_server.py:758`.

**Current**:
```python
cmd = ["python3", "-u", str(coordinator), ...]
```

**Fix**:
```python
cmd = [sys.executable, "-u", str(coordinator), ...]
```

That's it. The surrounding `if coordinator.exists():` block is unreachable in v0.1.x (the script doesn't ship), but fixing now prevents F1 regression when it eventually lands.

No test (dead code).

## Components

Only existing components touched:

- `foundry-server/foundry_server.py` — F4 (SkillRegistry + foundry_health + foundry_skill_list + main), F6 (line 758)
- `foundry-server/tests/test_foundry_server.py` — F4 regression in `TestSkillRegistry`
- `AGENTS.md` — F5 single row edit
- `history.md` + `tasks.md` — v0.1.3 session entry + mark F4/F5/F6 done

## Testing

`cd foundry-server && python3 -m unittest tests.test_foundry_server -v` should report **24 tests pass** (23 from v0.1.2 + 1 new from F4).

## Work-package plan for direct execution

This bundle is small enough to execute directly without bob (per CLAUDE.md SIMPLE routing rule). Three commits + one release-prep commit, identical pattern to v0.1.2 but without the spec-reviewer step (no architectural decisions remain).

| WP | Title | Files | LOC | Verification |
|---|---|---|---|---|
| **WP1** | F4 — per-call `include_claude` + dual-opt-in test | `foundry_server.py`, `tests/test_foundry_server.py` | ~20 prod + ~30 test | 24/24 tests pass; `foundry_health.skill_count` excludes Claude skills when `read_claude_skills=true` in config |
| **WP2** | F5 — relax R1 cap to 250 with rationale | `AGENTS.md` | ~2 docs | `wc -l verify-foundry-setup.ps1` still 227, now under the new cap |
| **WP3** | F6 — `sys.executable` for foundry_design coordinator | `foundry_server.py` | ~1 prod | `grep -n '"python3"' foundry_server.py` returns no live-code matches |
| **WP4** | Release prep — VERSION bump in both sites + history.md + tasks.md | 4 files | ~30 docs + 2 prod | `grep VERSION foundry_server.py install-foundry.py` shows `0.1.3` in both |

Branch: `feature/v0.1.3-cleanup-bundle`. Commit messages per R6 (no `Co-Authored-By: Claude`, < ~80 char subject):

```
WP1: Fix foundry_health bypassing Claude-skills dual-opt-in (Codex F4)
WP2: Relax R1 PowerShell line cap from 200 to 250 with rationale (F5)
WP3: Fix foundry_design coordinator hardcoding python3 (Codex F6)
WP4: Bump VERSION to 0.1.3 + history + tasks (v0.1.3 release prep)
```

## Exit criteria

- [ ] 24/24 tests pass
- [ ] `foundry_health.skill_count` excludes `~/.claude/skills/` when caller passes no `include_claude` (verified live + via test)
- [ ] `foundry_skill_list({include_claude: true})` still returns Claude skills when config opts in (semantics preserved)
- [ ] AGENTS.md R1 row updated; `wc -l installer/verify-foundry-setup.ps1` shows 227 (under new 250 cap)
- [ ] `grep '"python3"' foundry-server/foundry_server.py installer/install-foundry.py` returns 0 live-code matches (only comments)
- [ ] VERSION = `"0.1.3"` in both `foundry_server.py:34` and `install-foundry.py:144`
- [ ] history.md updated with v0.1.3 session entry
- [ ] tasks.md updated: mark F4/F5/F6 done
- [ ] PR opened (NOT auto-merged) — same pattern as v0.1.2 PR #1

## Provenance

- Original Codex GPT-5 review ballot from 2026-05-11 (`/tmp/codex-foundry-ballot.txt`)
- v0.1.2 design doc (`docs/plans/2026-05-11-f1-f2-f3-bundle-design.md`) — deferred F4/F5 to this bundle
- Cross-machine handover (`remote_claude.md`) — Linux→Windows→Linux cycle for v0.1.2 closed; this v0.1.3 cycle is Linux-only

## See also

- AGENTS.md R1, R2, R6 — the rules being honored (and relaxed, in R1's case)
- `docs/plans/2026-05-11-f1-f2-f3-bundle-design.md` — the v0.1.2 design that produced these deferred items
- `tasks.md` — backlog
