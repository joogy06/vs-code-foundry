# Design — Installer auto-clean of stale workspace personas (option b)

**Date**: 2026-06-09
**Status**: approved (triple-model safety-reviewed)
**Scope**: `installer/install-foundry.py` (+ `.ps1`/`.cmd` flag forwarding) — `existing_component_extension`, no new components → contract map N/A.
**Cycle**: forge MEDIUM→COMPLEX (destructive-path; Claude + Codex GPT-5 + agy gemini-3.5-flash adversarial safety review — all three NEEDS-REWORK on the initial brief; this doc is the reworked design).

## 1. Problem

`reconcile_and_deploy` only sweeps a workspace's `.github/agents/` when a deploy-workspace is given. When the user answers *"Install to current workspace? n"* (`workspace=None`, default `--agent-scope global`), stale **hash-proven** foundry personas left in the user's repo `.github/agents/` are never cleaned. Confirmed on a real win11 install log (2026-06-08): `C:\dev\vs-code-foundry\.github\agents\` held six **v0.3.x** personas (sha256 ∈ `KNOWN_PERSONA_HASHES`) from old workspace installs; VS Code Copilot scans `<workspace>/.github/agents/` and surfaces them as stale/duplicate agents. Reconcile reported `0 cleaned` — blind to that dir (`_managed_roots_for_scope` only adds the workspace root `if current_workspace is not None`, `install-foundry.py:640`).

## 2. The safety problem the review exposed

The initial brief proposed "detect hash-proven foundry dupes in cwd-ancestors and delete them." **All three models rejected it** because **a known hash proves the bytes are unmodified foundry, NOT that the file is a deletable leftover.** An *intentionally committed* unmodified foundry persona (exactly what a `--agent-scope workspace` user produces) is byte-identical to a stale leftover, so the naive design would delete deliberately-vendored files — including, under `--yes` in CI, this repo's own committed personas.

Converged fix: a file is eligible for cleanup only when it is **provably a leftover, not an intent** — discriminated by **git-tracking status** (the leftover signal) on top of the hash gate, with non-interactive cleanup behind an explicit opt-in.

## 3. Design

### 3.1 Eligibility (a file may be cleaned only if ALL hold)
1. basename is a known persona (`persona_name_for_basename`)
2. plain regular file — not a symlink/reparse/junction (`_is_plain_regular_file`). OneDrive Files-On-Demand reparse tags fail this → **preserved + warned** (agy finding; fail-closed, never force-delete a reparse-tagged file).
3. `sha256(current bytes)` ∈ `KNOWN_PERSONA_HASHES[persona]` (provably-unmodified foundry bytes)
4. **NOT git-tracked** — `git -C <repo> ls-files --error-unmatch <file>` non-zero ⇒ untracked leftover. Git-tracked ⇒ **never auto-delete** (preserve + report). Git unavailable / not a repo ⇒ indeterminate ⇒ still gated by the prompt/flag below (hash + explicit consent), never silent.

### 3.2 Where to look (ownership boundary, not a sweep)
- Runs **only** when `scope == ROOT_KIND_GLOBAL` (hard-assert; never under `--agent-scope workspace`).
- Resolve **one** target: the **nearest repo root** containing cwd (nearest ancestor with `.git/`), then its `.github/agents/`. NOT the 5-level `_cwd_ancestors_with_agents` sweep (that stays read-only-logging only). Caps the blast radius to the single current checkout.
- **Exclude** if it resolves (os.path.normcase + realpath) to the deploy-target `workspace` or any canonical root (no double-process / never clean the deploy target).
- **Junction/symlink confinement** (Codex): `lstat` every path component from the repo root through `.github` → `agents`; if any is a symlink/reparse → skip + warn. **Deny-guard**: refuse if the resolved path is under `~/.claude/` or `SOURCE_ROOT`. `_backup_file` must not follow a `.foundry-backup` symlink (lstat the backup dir too).

### 3.3 Decision gate (user-approved posture)
- **No candidates** → one info line, done.
- **Interactive** (`sys.stdin.isatty()` and not `--yes`) → **aggregate** prompt (single, lists the resolved foreign path + persona names), default **N**:
  `Found N stale foundry persona(s) in <resolved path>: <names>. Unmodified old foundry copies (untracked; backed up before removal). Remove them? [y/N]`
- **Non-interactive** → clean **only** if `--clean-stale-workspaces` is explicitly passed. Otherwise skip with a one-line pointer ("re-run with --clean-stale-workspaces or remove manually"). `--yes` alone never cleans an untargeted workspace (unanimous CI-footgun finding).
- `sys.stdin.isatty()` interactivity detection is **new** (the installer currently keys only off `--yes`).

### 3.4 Execution — dedicated phase (NOT the first-run gate)
The briefed "reuse `migrate_candidate` via `_first_run_migrate`" is structurally wrong: that path is gated `if prior is None` (`:1164`) so it never fires on upgrades, and `safe_delete_candidate` is manifest-entry-driven (an untracked ancestor file has no entry). Implement a **dedicated** `clean_stale_personas(approved, foundry_home, ts, summary)`:
- For each approved candidate carry the **detected hash + path identity**; at delete time **re-verify exact hash equality** (not just set-membership — closes the OneDrive/replace TOCTOU, Codex #5), re-check untracked + plain-file + containment + deny-guards.
- Backup-before-delete to a **collision-resistant** `.foundry-backup/<ts>-<counter>/`; **verify backup bytes == expected hash** before `unlink`. Fail-closed: any error/mismatch/lock → PRESERVE + warn.
- Windows lock / OneDrive → `cleanup_failed`, routed through the existing "close VS Code/OneDrive and re-run" channel.

### 3.5 Corrupt-manifest latent-bug fix (Codex #6 — in scope, protects existing path too)
`read_manifest()` returns `None` for both **missing** and **corrupt** manifests, and `reconcile_and_deploy` runs hash-only first-run migration whenever `prior is None` (`:1164`) → a *corrupt* manifest silently enables deletions, contradicting the "corrupt manifest ⇒ zero deletions" guarantee. Fix: distinguish `MISSING` / `VALID` / `INVALID`; run first-run migration only on `MISSING`; **zero deletions on `INVALID`** (+ warn). Add an assertion test that a seeded known-hash file survives a corrupt manifest.

### 3.6 Reporting + flag
- Honest post-action summary: actual removed set, any preserved-due-to-change/lock, backup location (not only a buried warn).
- New `--clean-stale-workspaces` (default `False`). `.ps1`/`.cmd` wrappers forward it (R1 — thin pass-through, mirror the existing `--agent-scope` forwarding; no new PS logic/flow).

## 4. What is intentionally NOT changed
- `--agent-scope workspace` path (the dir is the canonical deploy target; existing logic).
- The 5-level `_cwd_ancestors_with_agents` read-only **logging** snapshot (unchanged; only the *delete* path is bounded to the nearest repo root).
- The canonical-root reconcile (`~/.copilot/agents/` + bookkeeping) — untouched except the corrupt-manifest state split (which only makes it safer).
- Atomic quarantine-rename of backups + sub-second backup-dir uniqueness beyond the counter (Codex #8) → **deferred** to a follow-up engine-hardening task (applies to all delete paths, out of scope here); this design adds the counter + byte-verify, not a full backup rewrite.

## 5. Test plan (R7 — extend `foundry-server/tests/`, `TestAgentReconcile` + new `TestStaleWorkspaceCleanup`)
1. untracked + hash-proven in nearest repo root, interactive-approved (or flag) → **cleaned + backed up**
2. **git-tracked** hash-proven → **PRESERVED** (never deleted)
3. `--yes` WITHOUT `--clean-stale-workspaces` → **NOT cleaned** (CI safety)
4. `--yes` WITH `--clean-stale-workspaces` → cleaned
5. edited / unknown-hash → preserved
6. `.github` (or `agents`) junction/symlink redirect → **skipped**, no out-of-bounds delete; deny-guard `~/.claude/` + `SOURCE_ROOT`
7. exact-hash changes between detect and delete (TOCTOU) → **preserved**
8. **corrupt manifest** → ZERO deletions (canonical first-run AND ancestor)
9. `scope == workspace` → ancestor cleanup never runs
10. ancestor == deploy target (`--workspace` passed under global) → deduped, not double-processed
11. backup created + bytes verified before unlink; collision-resistant dir
12. nearest-repo-root bound: a hash-match file 3 levels up is NOT reached (only the cwd repo root)
13. **indeterminate git** (git not on PATH / not a repo) + hash-proven + `--clean-stale-workspaces` → cleaned; same without the flag (non-interactive) → **preserved** (never silent)
14. **cwd inside `SOURCE_ROOT`** (running the installer from the foundry checkout itself — the §2 CI footgun) → cleanup **refused** even with `--clean-stale-workspaces` (deny-guard, standalone test)
15. file becomes **git-tracked between detect and delete** → preserved (git-flip TOCTOU, alongside the hash-flip in test 7)

Acceptance: full suite green (currently foundry-server 160 + personal-os 45 = 205; this adds ~15 to foundry-server).

## 7. Implementation contract (resolves spec-review implementability gaps)

### 7.1 git-tracking decision (§3.1 #4 made exact)
Mirror the installer's existing probe shape (`subprocess.run([...], capture_output=True, text=True, timeout=5)`):
`git -C <repo_root> ls-files --error-unmatch -- <relpath>`
- `returncode == 0` → **TRACKED** → preserve (never delete), report.
- `returncode == 1` (inside a repo, not tracked) → **UNTRACKED** → eligible.
- `FileNotFoundError` (no git) OR `returncode == 128` (not a repo) OR `TimeoutExpired` → **INDETERMINATE** → eligible ONLY through the explicit gate (interactive prompt default-N, or `--clean-stale-workspaces`); never auto/silent.
- Re-checked at delete time: a file that became TRACKED between detect and delete → preserve (TOCTOU).

### 7.2 nearest-repo-root resolver (§3.2 made exact)
New `_nearest_repo_root_agents_dir() -> Path | None`: from `Path.cwd().resolve()` walk up (inclusive); the root is the first ancestor where `.git` exists (**file OR dir** — supports worktrees/submodules). Target = `<root>/.github/agents/`. If no `.git` ancestor OR that dir is absent → `None` (no candidates). This single dir is the ONLY delete target — never multi-ancestor (the 5-level `_cwd_ancestors_with_agents` remains read-only-logging).

### 7.3 call-site wiring (separate phase, engine untouched)
- `--clean-stale-workspaces` parsed in `main()` (default `False`).
- In `main()`, AFTER `install_agents(...)`, gated on `scope == global`: call a new `maybe_clean_stale_workspace(foundry_home, scope, workspace, clean_flag, assume_yes)`. It: resolve target (§7.2) → dedup vs resolved `workspace`/canonical roots → `detect_stale_personas` (§3.1) → gate (§7.4) → `clean_stale_personas`. `reconcile_and_deploy`/`install_agents` signatures are UNCHANGED; stale-cleanup is its own phase, not threaded into the reconcile engine. (The §3.5 corrupt-manifest fix is the one in-engine change — it lives in `read_manifest`/`reconcile_and_deploy`.)

### 7.4 flag / TTY precedence (§3.3 made exact)
- `--clean-stale-workspaces` present → clean WITHOUT prompting, regardless of TTY (the flag IS the consent).
- else if interactive (`sys.stdin.isatty()` and not `--yes`) → aggregate prompt, default **N**.
- else (non-interactive, no flag) → skip + one-line pointer. `--yes` alone never cleans.

### 7.5 summary keys (separately auditable)
Distinct keys, never mixed with the reconcile counters: `stale_scanned_dir`, `stale_cleaned` (names), `stale_preserved` (list of `(name, reason)`), `stale_backup_dir`, `stale_failed`. Printed as its own block.

## 6. Triple-model review record
- **Claude challenger**: NEEDS-REWORK — hash≠provenance (#1), first-run-gate structural mismatch (#2), `--yes` CI (#3), TOCTOU UX, symlink reach, Windows-lock happy-path-is-failure-path, scope dedup, breadth, aggregate-default-N.
- **Codex (GPT-5)**: Needs Rework — hash≠ownership + git-tracked-never-delete + `--yes` needs explicit flag (#1/#2), ancestor≠boundary (#3), `.github` junction + `_backup_file` symlink follow + deny-guards (#4), detect/backup/unlink not atomic + exact-hash re-verify (#5), **corrupt-manifest MISSING/VALID/INVALID** (#6), extra-roots don't fit reconcile model (#7), backup uniqueness (#8).
- **agy (gemini-3.5-flash)**: NEEDS-REWORK — intentionally-committed personas → `git ls-files`; OneDrive reparse-point handling; disable auto-cleanup under `--yes`.
- **Convergence**: unanimous on (1) hash≠ownership → git-tracked + opt-in, (2) `--yes` must not auto-clean, (3) bound to nearest repo root. All folded into §3.
