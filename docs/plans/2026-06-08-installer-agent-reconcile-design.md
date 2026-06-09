# Installer Agent Reconcile — Safe Dedup & Cleanup-on-Run (v0.5.1)

**Date**: 2026-06-08
**Trigger**: User hit `2× bob` (and every coordinator doubled) in VS Code Copilot after running `install-foundry.py` on win11.
**Closes**: the open half of `tasks.md #20` (Claude-agent name collision — now a warning); the unbounded-duplication wart in the installer.
**Status**: DESIGN — scope decision approved by user 2026-06-08 ("Global + current workspace"); pending spec-review approval before build.
**Cycle**: streamlined MEDIUM forge cycle. Synthesis + a Codex + agy **safety** review (focused on "can the cleanup delete a non-foundry file"). Both found real data-loss holes in the naive design; this doc is the hardened result.

---

## 0. Decision record (frozen)

| Decision | Answer | Why |
|---|---|---|
| Root cause | `install_agents()` writes to `~/.copilot/agents/` (always) AND `install_workspace()` writes to `<ws>/.github/agents/` (workspace prompt defaults **yes**); Copilot scans both → dupes | Verified in code (`install-foundry.py:454-463`, `:812`, `:1015`) |
| Cleanup scope | **Global + the current-run workspace only** (user-approved). NO auto-discovery of past workspaces (no registry ever existed — a broad `$HOME` scan is unsafe) | Codex/agy: old installers recorded no workspace registry |
| Ownership proof | **Content SHA-256 match**, not path/name/sentinel alone | Codex Critical #1: a path+sentinel file may have been edited/committed by the user → deleting it = data loss |
| Canonical location | `~/.copilot/agents/` (default `--agent-scope global`); workspace install writes **no agent files** by default (still writes `mcp.json` + copilot-instructions) | Global already surfaces personas in *every* workspace → the workspace agent copy is pure duplication |
| Workspace-committed personas | `--agent-scope workspace` opt-in; **never auto-deletes global** (would break other workspaces) | Codex Critical #4 / agy Q2 |
| Transaction order | **Deploy desired set first, delete obsolete last** | A crash must leave *duplicates*, never *missing* personas |
| First-upgrade migration | **`KNOWN_PERSONA_HASHES` allowlist** of bytes shipped in prior releases | The sentinel is new → pre-sentinel v0.3–0.5 personas (the current dupes) need a hash allowlist to be safely cleaned |
| Destructive insurance | **Back up to `.foundry-backup/<ts>/` before any delete** | agy Q3; cheap recoverability on a destructive op |

### Safety review verdict (Codex + agy, both "needs rework" of the naive design)
Critical holes caught & fixed here: (1) manifest/sentinel ≠ current ownership → **hash-verify**; (2) `shutil.copy2` overwrites/follows symlinks with no backup → **safe-write**; (3) sentinel migration can't clean pre-sentinel dupes → **prior-release hash allowlist**; (4) "one physical location" wrongly removes global → **scope policy, current-workspace-only**. Moderate: deploy-before-delete, fail-closed manifest, symlink/reparse rejection, track failed deletes, include the `${foundry_home}/agents/` bookkeeping root, Windows case-folding, `.ps1`/`.cmd` flag forwarding, metadata-only Claude warning.

---

## 1. Goal

Make `install-foundry.py` **reconcile** foundry's persona deployments on every run so there is exactly one non-duplicated set per workspace — and do it **without ever deleting a non-foundry file or a user-modified file**. The cleanup is provably safe: it only removes files it can prove are unmodified foundry-shipped personas (by content hash), in foundry-managed directories, that are plain files, never under `~/.claude/`.

**Non-goals (v0.5.1)**: auto-discovering/cleaning past workspaces (no registry — out of scope per the approved decision); touching, reading the content of, or deleting anything under `~/.claude/` (R2 — metadata `exists()` only, for the #20 warning); a GUI/uninstaller.

---

## 2. Approach

A new **`agent_reconcile`** module-section inside `install-foundry.py` (stdlib only), plus a hash-bearing **manifest** and a **`KNOWN_PERSONA_HASHES`** table. The install flow becomes:

```
reconcile_and_deploy(scope, current_workspace):
  1. roots = managed roots in scope:
       - global:    ~/.copilot/agents/
       - bookkeeping: ${FOUNDRY_HOME}/agents/        # persona-zoo reads this (Codex)
       - workspace: <current_workspace>/.github/agents/   # only if this run targets a workspace
  2. desired = the current source persona set (agents/*.agent.md), per scope:
       - global scope:    desired lives in {global, bookkeeping}; workspace agent files NOT deployed
       - workspace scope: desired lives in {workspace, bookkeeping}; global left as-is + WARN if it also has them
  3. DEPLOY desired set first  (safe-write: §3.B) — atomic, no symlink follow, backup-unmanaged
  4. WRITE manifest (records every deployed file + sha256; includes pending-cleanup entries)
  5. RECONCILE/DELETE last (safe-delete: §3.A) — only manifest-known, hash-matching, foundry-owned files
       that are now obsolete (persona removed) OR duplicates of the canonical location for this scope
  6. RE-WRITE manifest (drop cleaned entries; keep any that failed deletion → report "dedup incomplete")
  7. If ~/.claude/agents/{bob,alf,pa}.md exist → print a metadata-only WARNING (no read, no write)
```

---

## 3. The safety algorithms (load-bearing — implement exactly)

### 3.A `safe_delete_candidate(path, entry)` — returns DELETE | PRESERVE+reason

Delete **only if ALL** are true (fail-closed: any error/uncertainty → PRESERVE):

1. `entry` exists in the manifest for this `(root_kind, basename)`; `path` is recomputed as `managed_root / basename` (NEVER a raw stored path — recompute + containment-check).
2. `path` resolves **inside** the managed root, AND the managed root itself is not a symlink/junction/reparse point (check the root, not just the leaf — Codex moderate).
3. `path` is a **regular file**, `not path.is_symlink()` and not a Windows reparse point (`os.lstat` + `stat.S_ISREG`; reject `FILE_ATTRIBUTE_REPARSE_POINT`).
4. basename matches a **known foundry persona name** (`{foundry,forge,bob,alf,pa,kit,challenger,analyst,proposer,steelman}`) + the exact extension `.agent.md` (case-folded via `os.path.normcase`; an *unmanaged* case variant like `Bob.Agent.MD` that isn't the recorded entry → PRESERVE).
5. file content bears the **foundry sentinel** marker.
6. **`sha256(current bytes) == entry.sha256`** (the bytes we last wrote). Any mismatch (user edited/committed/repurposed it) → **PRESERVE + warn + keep the manifest entry**.

On DELETE: copy to a backup **outside any managed root** first — `${FOUNDRY_HOME}/.foundry-backup/<iso-ts>/<root_kind>/<basename>` for `global`+`bookkeeping`, `<workspace>/.foundry-backup/<iso-ts>/workspace/<basename>` for `workspace` — then `unlink`. (Never anchor the backup under a managed agents dir.) If `unlink` fails (lock/OneDrive/UNC/perms) → keep the entry, mark `cleanup_failed`, report "dedup incomplete" (never silently forget — Codex moderate).

### 3.B `safe_write(src, dest, entry_for_dest)` — atomic, ownership-aware

1. If `dest` exists and is a **symlink/reparse point** → refuse to follow; back it up + replace with a regular file (never write *through* a symlink outside the root — Codex Critical #2).
2. If `dest` exists, is a regular file, but is **NOT** a hash-known foundry file (no entry, or hash ∉ {prior-release hashes ∪ manifest hash}) → it's user/unmanaged → back it up to `.foundry-backup/` before overwriting (don't silently clobber).
3. Write atomically: write to `dest.tmp` then `os.replace` (atomic same-volume on POSIX + NTFS).
4. Record `sha256(bytes written)` in the manifest entry.

### 3.C First-run migration (no manifest yet)

A pre-existing file in a managed root is **eligible for cleanup** only if `sha256(its bytes) ∈ KNOWN_PERSONA_HASHES` (exact bytes shipped by foundry in *some* release — computed at build time from `git show <rev>:agents/<p>.agent.md` across v0.3.x–v0.5.0 + the new sentinel-bearing v0.5.1). This proves it's an **unmodified** foundry persona safely. Anything else (edited, user-authored, unknown) → reported for manual review, never auto-deleted. This is what makes the fix actually clean the user's *current* (pre-sentinel) dupes.

---

## 4. Components / changes (all in `installer/` + tests + docs)

| # | File | Change |
|---|---|---|
| C1 | `installer/install-foundry.py` | NEW `agent_reconcile` section: `read_manifest()`/`write_manifest_atomic()` (hash-bearing, fail-closed, quarantine corrupt), `safe_delete_candidate()`, `safe_write()`, `reconcile_and_deploy()`, `KNOWN_PERSONA_HASHES`, `FOUNDRY_SENTINEL`. Rewire `install_agents()` + `install_workspace()` to route through it. New `--agent-scope {global,workspace}` (default `global`) + `--no-workspace-agents` alias. `install_workspace()` keeps writing `mcp.json` + copilot-instructions; agent files gated on scope. Metadata-only `~/.claude/agents/` collision warning |
| C2 | `agents/*.agent.md` (×10) | Add the `FOUNDRY_SENTINEL` marker (an HTML comment line, e.g. `<!-- vs-code-foundry-persona: managed by install-foundry.py; do not hand-edit in ~/.copilot/agents -->`). Tripwire already enforces frontmatter; sentinel is body. **This changes their bytes → recompute the v0.5.1 hashes for KNOWN_PERSONA_HASHES** |
| C3 | `installer/install-foundry.ps1` + `.cmd` | Forward `-AgentScope` / `--agent-scope` (R1: `-File` only, no new exec shapes; PS switch + `:try_python_direct` arg translation) |
| C4 | `installer/verify-foundry-setup.{sh,ps1,cmd}` | New G-check: no duplicate foundry personas across the active roots (global + the workspace being verified). R1 for the `.ps1` |
| C5 | `foundry-server/tests/test_foundry_server.py` | `TestAgentReconcile` (~14 tests, §6) — isolated HOME/prefix, Windows-skip where needed |
| C6 | Docs | INSTALL.md ("Agent scopes & dedup" + the #20 collision note), AGENTS.md (R2 clarification, exact wording: the installer may do a **metadata `exists()` only** on `~/.claude/agents/{bob,alf,pa}.md` for the #20 warning — **no content read, no write, no delete**; R2's "never touch" for foundry-server content/state is unchanged), PROJECT.md (manifest + reconcile mention), `tasks.md` (#20 → closed: warning shipped), CHANGELOG `[0.5.1]`, cross-repo-review.md (R11 — installer feature), `VERSION="0.5.1"` both sites |

**Manifest schema** (`~/.vs-code-foundry/installed-agents.json`):
```json
{
  "schema_version": 1,
  "foundry_version": "0.5.1",
  "updated_at": "<iso>",
  "agent_scope": "global",
  "entries": [
    {"root_kind": "global",      "basename": "bob.agent.md", "persona": "bob", "sha256": "<hex>"},
    {"root_kind": "bookkeeping", "basename": "bob.agent.md", "persona": "bob", "sha256": "<hex>"}
  ],
  "cleanup_failed": []
}
```
`root_kind ∈ {global, bookkeeping, workspace}`; for `workspace`, also store the **normalized absolute workspace path**. Paths are always **recomputed** from `(root_kind[, workspace_path], basename)` — never trusted from the file. Corrupt/unknown-schema/truncated → fail closed (zero deletions) + quarantine to `installed-agents.json.corrupt-<ts>`.

---

## 5. Error handling (fail-closed)

| # | Condition | Behavior |
|---|---|---|
| E1 | Manifest missing | First-run migration via `KNOWN_PERSONA_HASHES` (§3.C); deploy + write manifest |
| E2 | Manifest corrupt/truncated/unknown schema | **Zero deletions**; quarantine; rebuild from current deploy |
| E3 | Hash mismatch (edited/committed file) | PRESERVE + warn + keep entry; never delete |
| E4 | Symlink/junction/reparse (file OR root) | Refuse to follow; never delete/overwrite-through; warn |
| E5 | `unlink` fails (lock/OneDrive/UNC/perms) | Keep entry, `cleanup_failed += path`, report "dedup incomplete" |
| E6 | Unmanaged file at a managed dest (user's own `bob.agent.md`, or hash ∉ known) | Back up before any overwrite; never delete it |
| E7 | Case-only collision on Windows (`Bob.Agent.MD`) | `os.path.normcase` compare; unmanaged case variant → PRESERVE |
| E8 | Crash mid-run | Deploy-before-delete ⇒ worst case = duplicates remain (re-run fixes); never missing personas |
| E9 | `~/.claude/agents/{bob,alf,pa}.md` present | Metadata-only `exists()`; print warning; **never** read content or write (R2) |
| E10 | `--agent-scope workspace` while global has personas | Deploy workspace; WARN of the in-this-workspace dup; do **not** auto-delete global |

Deliberate non-behaviors: no broad `$HOME` scan; no deletion of any non-hash-verified file; no deletion outside the in-scope managed roots; no touching `~/.claude/`.

---

## 6. Testing (`TestAgentReconcile`, ~14, isolated HOME/prefix, Windows-aware)

Derived from Codex's required-tests list:
1. Unmanaged hand-written `bob.agent.md` in `~/.copilot/agents/` **survives** install + reconcile.
2. Sentinel-bearing but **edited** (hash-mismatch) file survives.
3. Exact **historical-hash** duplicate is adopted + cleaned (the real-world fix).
4. Forged manifest root / path-traversal basename → rejected, no delete.
5. File symlink, directory-symlink root, Windows reparse point → never followed/deleted (`skipIf` non-nt where needed).
6. Corrupt / half-written manifest → **zero deletions** + quarantine.
7. Case-only filename collision preserved.
8. Locked/undeletable file → stays in manifest, "dedup incomplete" reported.
9. Workspace (committed) persona not auto-deleted in `global` scope; `workspace` scope warns, doesn't nuke global.
10. Deploy-before-delete: simulated crash after deploy / before delete leaves duplicates, not missing.
11. `~/.claude/agents/bob.md` is never opened/written; warning emitted; (assert no write/sentinel-injection).
12. Global-scope reconcile removes a hash-verified workspace dup from the **current** workspace (the user's exact bug).
13. Backup created in `.foundry-backup/` before a delete.
14. Bookkeeping root (`${FOUNDRY_HOME}/agents/`) reconciled (stale persona removed there too).

Plus: both Windows wrappers forward `--agent-scope` (static-string assertion in the wrapper-content test). Acceptance: full combined suite green (~179 → ~193).

---

## 7. Open questions — dispositions

| # | Q | Disposition |
|---|---|---|
| O1 | Compute `KNOWN_PERSONA_HASHES` how? | Build-time: `git show <rev>:agents/<p>.agent.md \| sha256` across v0.3.x tags + v0.4.0(`b266b9f`)+v0.5.0(`2dc8d5b`) + the new v0.5.1 bytes. Bob generates the table; a test asserts it's non-empty + covers all 10 personas' current bytes |
| O2 | Sentinel placement | An HTML comment after the frontmatter close — invisible in Copilot rendering, doesn't touch the tripwire-gated frontmatter |
| O3 | `--agent-scope workspace` removing global? | **No** (Codex #4). Workspace scope adds workspace, warns about global dup, leaves global intact |
| O4 | Version | **v0.5.1** (installer-hardening patch; v0.5.0 still merged-untagged-gated-on-smoke) |

---

## 8. Work packages (serial-safe; bob direct-executes)

`WP-0 → WP-1 → WP-2 → WP-3 → WP-4 → WP-5 → WP-6` (WP-4 wrappers + WP-5 docs can follow WP-2/3).

| WP | Scope | Acceptance |
|---|---|---|
| WP-0 | C2 sentinel into all 10 `agents/*.agent.md`; generate `KNOWN_PERSONA_HASHES` (prior-release + current bytes). The generator MUST **skip personas absent in a given rev** — a `git show <rev>:agents/<p>.agent.md` / `git cat-file -e` miss = skip, NOT an error (proposer/steelman exist only ≥ v0.5.0; challenger/analyst ≥ v0.4.0; the 6 coordinators ≥ v0.3.x) | grep shows sentinel in all 10; hash table covers all 10 current bytes + the v0.4.0 (`b266b9f`) / v0.5.0 (`2dc8d5b`) bytes for each persona that existed in that rev; generator does NOT crash on absent paths; tripwires still green |
| WP-1 | C1 manifest read/write (hash-bearing, fail-closed, quarantine) + `safe_write` + `safe_delete_candidate` pure helpers | `TestAgentReconcile` units for §3.A/§3.B/manifest green; no deletion on any guard failure |
| WP-2 | C1 `reconcile_and_deploy` + `--agent-scope` + rewire `install_agents`/`install_workspace` (deploy-before-delete; bookkeeping root; `.foundry-backup`) | isolated-HOME smoke: global-scope run removes a seeded hash-verified workspace dup, preserves an edited one + a user file; `mcp.json` still written in workspace install |
| WP-3 | C1 first-run migration via `KNOWN_PERSONA_HASHES` | seeded pre-sentinel dupe (historical hash) cleaned; edited/unknown preserved |
| WP-4 | C1 #20 metadata-only warning; C3 `.ps1`/`.cmd` `--agent-scope` forwarding (R1); C4 verifier dup-check | warning fires on seeded `~/.claude/agents/bob.md` (no read/write); wrappers forward the flag; verifier G-check passes on a clean install |
| WP-5 | C6 docs + bump `0.5.0`→`0.5.1` in `install-foundry.py` (×2: ~`:406`, `:596`) AND `foundry_server.py` (×1: `:54`) — leave `personal_os_server.py` at its own version + tasks.md #20 closed + CHANGELOG + cross-repo-review | docs build; R10 caps respected (push detail to `docs/` if a top-level file nears 400 lines); `grep -rn '0\.5\.0'` shows only intended bumps; counts accurate |
| WP-6 | C5 full `TestAgentReconcile` (~14) green; full combined suite green | suite output in report; Windows-skips justified |

Per-WP commits. Branch `feature/v0.5.1-installer-agent-reconcile` off main. No push/PR/merge — user does it. **Manual win11 smoke** (real `install-foundry.py` run → confirm one bob) is post-merge, added to `remote_claude.md`.

## Component Contract Map
**Contract map: N/A** — `existing_component_extension`. This extends the existing `installer-foundry` component (adds internal helpers + a manifest data file + a hashes table); it introduces no new service/module/persona/MCP-tool. Bob's `G_CLASSIFY` pre-flight corroborates.
