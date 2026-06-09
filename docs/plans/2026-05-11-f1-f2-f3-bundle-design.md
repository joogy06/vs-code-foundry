# Design: F1 + F2 + F3 Bundle (v0.1.2 patch)

> **Provenance**: Findings from a Codex GPT-5 deep code review on 2026-05-11, verified live by the orchestrator under the `cross-cli-deliberation` Gate-2 protocol. All three findings reproduced or were confirmed by direct inspection. Zero false positives. The remedies below adopt Codex's drafted patches with one expansion (F3 also covers the `foundry://agents/` URI).

## Goal

Fix three verified bugs in `vs-code-foundry` v0.1.1 and ship as v0.1.2:

| ID | Severity | Bug | Why it matters |
|---|---|---|---|
| F1 | critical | Python installer hardcodes `python3` despite the PowerShell wrapper supporting `python` / `py` | Installer fails on hardened-Windows machines where only `python.exe` or `py.exe` is on PATH |
| F2 | critical | `JobManager.spawn()` pre-closes `stdin`; the watcher's `proc.communicate()` then raises `ValueError: I/O operation on closed file` | **`foundry_codex` is fully broken** — every stdin-backed call fails. The 19-test suite doesn't catch it. |
| F3 | moderate | `_handle_resources_read` for `foundry://design/` (AND `foundry://agents/`) appends the URI suffix directly to a base path without containment check | Local information disclosure — `foundry://design/../../PROJECT.md` returns workspace files outside the docs/plans namespace |

## Non-goals

- F4 (Claude skill dual-opt-in bypass in `foundry_health`) — deferred; impact is metadata leak only
- F5 (`verify-foundry-setup.ps1` 227 > 200 lines) — deferred; cosmetic; will be handled by a separate "relax R1 line limit to 250" amendment OR a refactor pass later
- New features, new tools, new tests beyond regression coverage for F1/F2/F3
- Refactoring beyond the minimum needed for the fix
- Touching the persona files, skill family, or templates

## Approach

Three independent fixes on a single feature branch, three separate commits, one PR. Each fix is small (≤ 20 LOC change + a regression test). Each test was deliberately missing in the 19-test suite — the bugs ship precisely because nothing exercised those code paths.

**Why one branch / three commits:**

- Clean blame per fix
- Easy revert if one of them surfaces an unexpected regression in the wild
- One PR = one review pass for the user (lower overhead than three PRs)

## Components

### F1 — `installer/install-foundry.py` + `foundry-server/tests/test_foundry_server.py`

**Files touched**: `installer/install-foundry.py` (3 sites) + `foundry-server/tests/test_foundry_server.py` (1 site — same bug pattern in `ServerProcess`).

**Site 1 — `check_prerequisites()` lines 65-92:**

Current:
```python
for name in ["python3", "code", "copilot", "codex", "gemini"]:
    path = shutil.which(name)
    ...
if not tools.get("python3"):
    err("python3 is required. Install Python 3.10+.")
    sys.exit(2)
```

Fix: remove `"python3"` from the discovery loop (it's the running interpreter — already known). Replace the post-loop check with an explicit version assertion:

```python
# Drop "python3" from the loop:
for name in ["code", "copilot", "codex", "gemini"]:
    ...

# Replace the python3 PATH check with a version check on the running interpreter:
if sys.version_info < (3, 10):
    err(f"Python 3.10+ required; running under {sys.version_info.major}.{sys.version_info.minor}")
    sys.exit(2)
tools["python"] = sys.executable  # record what we'll actually use
```

**Site 2 — `smoke_test()` line 284:**

Current:
```python
result = subprocess.run(
    ["python3", "-u", str(server)],
    ...
)
```

Fix:
```python
result = subprocess.run(
    [sys.executable, "-u", str(server)],
    ...
)
```

**Site 3 — `print_one_click_deeplink()` lines 316-329:**

Current:
```python
config = {
    "name": "foundry",
    "type": "stdio",
    "command": "python3",
    "args": ["-u", str(server)],
}
```

Fix:
```python
config = {
    "name": "foundry",
    "type": "stdio",
    "command": sys.executable,
    "args": ["-u", str(server)],
}
```

This makes the one-click deeplink portable. The deployed-workspace `mcp.json` already uses `sys.executable` (per `_customize_mcp_template`); only the deeplink and smoke test were hardcoded.

**Site 4 — `foundry-server/tests/test_foundry_server.py` `ServerProcess.__init__` line 36:**

Current:
```python
self.proc = subprocess.Popen(
    ["python3", "-u", str(SERVER)],
    ...
)
```

Fix:
```python
self.proc = subprocess.Popen(
    [sys.executable, "-u", str(SERVER)],
    ...
)
```

Same bug pattern — the test suite runs under `python3 -m unittest` today, but on Windows it would run under `python` and the subprocess call would fail.

### F2 — `foundry-server/foundry_server.py`

**Files touched**: `foundry-server/foundry_server.py` (2 sites: Job dataclass + JobManager methods).

**Site 1 — `Job` dataclass (line 156):** add `stdin_data` field.

```python
@dataclass
class Job:
    ...
    stdin_data: Optional[str] = None  # NEW — passed to communicate(input=...) by _watch
```

**Site 2 — `JobManager.spawn()` (lines 199-242):**

Current — closes stdin inline, then starts watcher:
```python
proc = subprocess.Popen(
    cmd, cwd=cwd,
    stdin=subprocess.PIPE if stdin else None,
    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    text=True, env=env,
)
...
if stdin:
    try:
        proc.stdin.write(stdin)
        proc.stdin.close()
    except BrokenPipeError:
        pass

threading.Thread(target=self._watch, args=(job,), daemon=True).start()
```

Fix — store stdin on the Job, defer writing to `_watch` via `communicate(input=...)`:
```python
proc = subprocess.Popen(
    cmd, cwd=cwd,
    stdin=subprocess.PIPE if stdin else subprocess.DEVNULL,
    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    text=True, env=env,
)
...
job.stdin_data = stdin  # may be None — communicate() handles None correctly
# (Do NOT pre-write/close stdin here — communicate() in _watch does that atomically)

threading.Thread(target=self._watch, args=(job,), daemon=True).start()
```

Note: also tighten `stdin=subprocess.PIPE if stdin else None` → `subprocess.DEVNULL` for the no-stdin case (prevents the child from inheriting the server's stdin, which is a real concern since foundry-server itself runs over stdin/stdout JSON-RPC).

**Side-effect note for history.md**: this F2 fix changes the no-stdin path's child stdin from "inherited" to `/dev/null`. The existing test suite has 18 no-stdin tests, none of which assert stdin inheritance — they all still pass. But future code that intentionally inherits parent stdin into a child (we don't have any today) would break under this change. Bob should call this out in the history entry so the behavior change is explicit.

**Site 3 — `JobManager._watch()` (line 246):**

Current:
```python
stdout, stderr = job.process.communicate(timeout=job.timeout_s)
```

Fix:
```python
stdout, stderr = job.process.communicate(input=job.stdin_data, timeout=job.timeout_s)
```

(Passing `input=None` when there's no stdin data is a no-op per the stdlib contract.)

### F3 — `foundry-server/foundry_server.py`

**Files touched**: `foundry-server/foundry_server.py` (one helper added; two handlers updated).

**Add a small helper** near `_handle_resources_read` (just before line 1006):

```python
def _safe_resolve_under(base: Path, untrusted_name: str) -> Optional[Path]:
    """Resolve `base / untrusted_name` and confirm the result is contained under `base`.

    Returns the resolved path if safe, None if it escapes the base directory or
    if untrusted_name contains path separators (we only accept basenames).
    """
    # Reject obvious escape vectors up-front
    if "/" in untrusted_name or "\\" in untrusted_name or untrusted_name in ("", ".", ".."):
        return None
    candidate = (base / untrusted_name).resolve()
    base_resolved = base.resolve()
    try:
        candidate.relative_to(base_resolved)
    except ValueError:
        return None
    return candidate
```

**Update the `foundry://agents/` branch (lines 1014-1023):**
```python
if uri.startswith("foundry://agents/"):
    name = uri[len("foundry://agents/"):]
    base = self.tools.foundry_home / "agents"
    safe = _safe_resolve_under(base, f"{name}.agent.md")
    if safe is None or not safe.exists():
        return {"error": f"Agent not found: {name}"}
    return {"contents": [{"uri": uri, "mimeType": "text/markdown",
                          "text": safe.read_text(encoding="utf-8")}]}
```

**Update the `foundry://design/` branch (lines 1024-1033):**
```python
if uri.startswith("foundry://design/"):
    name = uri[len("foundry://design/"):]
    base = self.tools.workspace / "docs" / "plans"
    safe = _safe_resolve_under(base, name)
    if safe is None or not safe.exists():
        return {"error": f"Design not found: {name}"}
    return {"contents": [{"uri": uri, "mimeType": "text/markdown",
                          "text": safe.read_text(encoding="utf-8")}]}
```

Note: the agent branch passes `f"{name}.agent.md"` (suffix appended **before** resolution) — so an attacker can't construct `foo/../bar.agent.md` even via path-separator injection, because `/` is rejected up-front.

## Data flow

No change. These are pure bugfixes. Wire shape, JSON-RPC schemas, tool surface, persona contracts, installer UX flow — all unchanged from v0.1.1.

## Error handling

- **F1**: replaces a `sys.exit(2)` with a clearer message (running interpreter is recorded), no new error paths.
- **F2**: existing watcher error path (`Watcher error: <e>` in `error_lines`) still catches any unexpected exceptions. The change ELIMINATES the always-raise; doesn't add new error modes.
- **F3**: the new `_safe_resolve_under` helper returns `None` on rejection; both handlers convert to the existing `Agent/Design not found` error — same shape the caller already handles.

## Testing

Add regression tests to `foundry-server/tests/test_foundry_server.py`. Goal: each test fails on current code, passes after the fix.

**Test-style note**: The existing suite uses `ServerProcess` (subprocess + JSON-RPC) for everything. F3's tests fit that pattern naturally (they go through `resources/read`). F2's test does NOT fit cleanly through `ServerProcess` — the bug is in an in-process thread, and reproducing via the full server would require a real `codex` binary. We'll deviate from the suite's pattern ONLY for F2: a new test class `TestJobManagerStdin` that imports `JobManager` directly. This is justified because the bug is in a watcher thread, not a JSON-RPC handler. Document the deviation in the class docstring.

### Test 1 — F2: stdin-backed job completes successfully (new class, direct import)

```python
class TestJobManagerStdin(unittest.TestCase):
    """Direct-import unit test for JobManager.spawn with stdin.

    Most tests in this suite use ServerProcess (subprocess + JSON-RPC), but F2
    is a bug in an in-process thread inside JobManager. The only way to test
    it without a real codex binary is to import JobManager directly.
    """

    def test_spawn_with_stdin_completes(self):
        # Add the foundry-server dir to sys.path so we can import JobManager
        import sys as _sys
        srv_dir = str(SERVER.parent)
        if srv_dir not in _sys.path:
            _sys.path.insert(0, srv_dir)
        from foundry_server import JobManager  # noqa: E402

        jm = JobManager()
        job = jm.spawn(kind='test', cmd=['/bin/cat'], cwd='/tmp',
                       stdin='hello foundry\n', timeout_s=5)
        # Wait for watcher (cat exits immediately after stdin closes)
        for _ in range(50):
            time.sleep(0.1)
            if job.status in ('succeeded', 'failed', 'cancelled'):
                break
        self.assertEqual(job.status, 'succeeded',
                         msg=f"stderr={job.error_lines}")
        self.assertEqual(job.exit_code, 0)
        self.assertIn('hello foundry', '\n'.join(job.output_lines))
```

Platform note: `/bin/cat` is POSIX. The existing test suite is already POSIX-only (uses `/tmp`, etc.), so this matches the suite's portability bar. Document in a comment that this test (like the rest) does not run on Windows CI.

### Test 2 — F3a: `foundry://design/` rejects path traversal (ServerProcess style)

Add to a new `TestResourceTraversal(unittest.TestCase)` class:

```python
class TestResourceTraversal(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="foundry-rt-")
        self.workspace = tempfile.mkdtemp(prefix="foundry-ws-rt-")
        # Seed workspace with a docs/plans dir + a sibling secret
        (Path(self.workspace) / "docs" / "plans").mkdir(parents=True)
        (Path(self.workspace) / "docs" / "plans" / "real.md").write_text("legit content")
        (Path(self.workspace) / "SECRET.md").write_text("should not leak")
        self.srv = ServerProcess(self.tmpdir, self.workspace)

    def tearDown(self):
        self.srv.close()
        shutil.rmtree(self.tmpdir, ignore_errors=True)
        shutil.rmtree(self.workspace, ignore_errors=True)

    def test_design_legit_uri_returns_content(self):
        resp = self.srv.call("resources/read", {"uri": "foundry://design/real.md"})
        self.assertIn("result", resp)
        self.assertIn("legit content", resp["result"]["contents"][0]["text"])

    def test_design_traversal_returns_error(self):
        resp = self.srv.call("resources/read",
                             {"uri": "foundry://design/../../SECRET.md"})
        result = resp.get("result", {})
        # Must be an error, NOT a content response
        self.assertIn("error", result, msg=f"unexpected result: {result}")
        self.assertNotIn("should not leak", json.dumps(resp))

    def test_agents_traversal_returns_error(self):
        # Try to escape foundry_home/agents/ via traversal
        resp = self.srv.call("resources/read",
                             {"uri": "foundry://agents/../config"})
        result = resp.get("result", {})
        self.assertIn("error", result, msg=f"unexpected result: {result}")
```

These tests go through the JSON-RPC interface like the rest of the suite.

**F1 has no new test** — it's an installer behavior change. The existing smoke-test runs in `test_foundry_server.py`'s installer-side tests already cover this when the installer is exercised via `python3 installer/install-foundry.py --skip-smoke`. Manual verification: `python3 install-foundry.py --yes --prefix /tmp/foundry-test-XXXX --skip-smoke` should print `tools["python"]` = the running interpreter path.

## Performance

No measurable impact. F2's `communicate(input=...)` is the same syscall pattern as the (broken) current code — just correctly ordered. F3's `resolve()` adds one syscall per resource read; resource reads are infrequent and non-hot-path.

## Open questions / risks

| Risk | Likelihood | Mitigation |
|---|---|---|
| F2 fix breaks something else I haven't traced | Low. The change is symmetrical (move write+close from spawn to communicate); communicate() is the stdlib-blessed pattern. | The regression test covers the happy path. The existing 19 tests cover the no-stdin path. |
| F3 helper rejects a legitimate URI with a `.` or weird char | Very low — design names are usually `YYYY-MM-DD-topic.md`. Agent names are alphanumeric + `-`. | Test 2 also tests the legit path (`real.md`) to confirm. |
| F1's `sys.executable` is unusual on macOS framework builds (`/Library/.../Resources/Python.app/Contents/MacOS/Python`) | Low. macOS framework Python's `sys.executable` works fine as a subprocess command on macOS. | Manual install on macOS still works (was tested at v0.1.0). |
| Test 1 is POSIX-only | Acceptable — the existing 19 tests are also POSIX-only. R7 doesn't require cross-platform tests. | Note this in a comment; document in `docs/conventions.md` if it surprises someone later. |

## Work-package plan for @bob

| WP | Title | Files | LOC | Deps | Verification |
|---|---|---|---|---|---|
| **WP1** | F2 — fix `JobManager.spawn` + add stdin regression test | `foundry-server/foundry_server.py`, `foundry-server/tests/test_foundry_server.py` | ~15 prod + ~20 test | none | Run `python3 -m unittest tests.test_foundry_server -v`; expect 20 tests pass (19 existing + 1 new) |
| **WP2** | F3 — add `_safe_resolve_under`, update both resource handlers, add 2 traversal tests | `foundry-server/foundry_server.py`, `foundry-server/tests/test_foundry_server.py` | ~25 prod + ~30 test | none | Run `python3 -m unittest tests.test_foundry_server -v`; expect 22 tests pass |
| **WP3** | F1 — installer Python detection via `sys.executable` at all 3 sites + test suite ServerProcess fix | `installer/install-foundry.py`, `foundry-server/tests/test_foundry_server.py` | ~10 prod + 1 test | none | `python3 installer/install-foundry.py --yes --prefix /tmp/foundry-f1-test-$(date +%s) --skip-smoke`; expect success without "python3 not found" error; inspect generated mcp.json deeplink uses absolute Python path; existing 19 tests still pass under fixed ServerProcess |
| **WP4** | Update history.md + tasks.md + bump version constants in BOTH sites | `history.md`, `tasks.md`, `foundry-server/foundry_server.py` (`VERSION = "0.1.2"`), `installer/install-foundry.py` (`config["version"] = "0.1.2"` at line 144) | ~30 docs + 2 prod | WP1-3 | `grep -n "0.1.2" foundry-server/foundry_server.py installer/install-foundry.py` shows both updated; `git tag -l` still shows v0.1.0 and v0.1.1 (tags created in WP5) |

**Pre-existing version drift (note for history.md)**: git tags `v0.1.0` and `v0.1.1` exist on the repo, but the code-side `VERSION` constant (foundry-server) and `config["version"]` field (installer) were never bumped past `"0.1.0"`. This bundle bumps both to `"0.1.2"` directly. Bob should NOT try to retroactively fix the drift — just bump to 0.1.2 and acknowledge the prior drift in the history.md entry so future maintainers don't trip on it.
| **WP5** | Three commits on one feature branch, then PR | (git only) | n/a | WP4 | `git log --oneline feature/v0.1.2-codex-bundle` shows 3 commits; `gh pr view` shows clean diff |

Commit message convention (R6 — no `Co-Authored-By: Claude`):

```
WP1 commit: "Fix JobManager.spawn closing stdin before communicate() (Codex F2)"
WP2 commit: "Fix foundry:// path traversal in resources/read (Codex F3)"
WP3 commit: "Fix installer hardcoding python3 instead of sys.executable (Codex F1)"
```

Branch name: `feature/v0.1.2-codex-bundle` (or `fix/v0.1.2-codex-findings` — bob picks).

After all three commits land on the branch:

```
gh pr create --title "Fix three Codex-verified bugs (v0.1.2)" --body "<see PR template below>"
```

PR body should reference this design doc and list the three findings.

## Exit criteria (bob must verify all before claiming COMPLETE)

- [ ] All 23+ tests pass (`python3 -m unittest discover -v` in `foundry-server/`) — 19 existing + 1 stdin test + 3 traversal tests
- [ ] Manual F1 verification: installer accepts running interpreter without `python3` PATH check
- [ ] Manual F2 verification: `/bin/cat` job with stdin succeeds in JobManager (status='succeeded')
- [ ] Manual F3 verification: `foundry://design/../../PROJECT.md` returns `error: Design not found:`
- [ ] VERSION constants bumped to `"0.1.2"` in BOTH foundry_server.py AND install-foundry.py
- [ ] history.md updated with: this fix session entry, the pre-existing version drift acknowledgment, and the stdin=DEVNULL behavior-change note
- [ ] tasks.md updated: mark F1/F2/F3 done; F4/F5 still tracked as deferred
- [ ] 3 commits on `feature/v0.1.2-codex-bundle`
- [ ] PR opened (or branch pushed and PR URL captured) — do NOT auto-merge

## Out of scope (explicitly NOT in this bundle)

- Adding pytest, ruff, black (violates R8 stdlib-only)
- Cross-platform test rework (R7 stays stdlib unittest)
- Refactoring foundry_server.py into modules (deferred per v1.2/v2 plan in history.md)
- F4 / F5 (separately tracked)
- Fixing the `foundry_design` coordinator stub
- Persona body changes
- Anything in `templates/` or `skills/`

## See also

- `docs/spec-review.md` — the original spec review that approved v0.1.0
- `history.md` — repo history (will be updated by WP4)
- `tasks.md` — backlog (will be updated by WP4)
- AGENTS.md R1-R11 — hard rules enforced throughout
- The Codex GPT-5 review ballot (`/tmp/codex-foundry-ballot.txt`) — the source artifact for this bundle

