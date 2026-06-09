#!/usr/bin/env python3
"""
Tests for foundry-server.

Stdlib unittest only — no pytest or other deps. Runs the server as a subprocess
and exercises MCP JSON-RPC over stdio.

Run:
    cd vs-code-foundry/foundry-server
    python3 -m unittest tests.test_foundry_server -v

Or directly:
    python3 tests/test_foundry_server.py
"""

import contextlib
import importlib.util
import json
import os
import pathlib
import re
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SERVER = Path(__file__).resolve().parent.parent / "foundry_server.py"

# install-foundry.py has a hyphenated filename → not importable by name. Load it
# once via importlib for the v0.5.1 agent-reconcile tests (TestAgentReconcile +
# the updated copilot-discovery behavioral tests).
_INSTALLER_PY = Path(__file__).resolve().parents[2] / "installer" / "install-foundry.py"
_installer_module_cache = None


def _load_installer_module():
    """Load installer/install-foundry.py as a module (cached)."""
    global _installer_module_cache
    if _installer_module_cache is None:
        spec = importlib.util.spec_from_file_location(
            "install_foundry_under_test", _INSTALLER_PY)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _installer_module_cache = mod
    return _installer_module_cache


@contextlib.contextmanager
def _patched_home(fake_home: Path):
    """Temporarily make Path.home() / os.path.expanduser resolve to fake_home.

    The reconcile engine reads Path.home()/.copilot/agents/ and the #20 warning
    stats ~/.claude/agents/. Tests must isolate those to a temp dir so they
    never touch the real home. Patches pathlib.Path.home (classmethod) for the
    duration of the context.
    """
    orig = pathlib.Path.home
    pathlib.Path.home = classmethod(lambda cls: fake_home)
    try:
        yield
    finally:
        pathlib.Path.home = orig


class ServerProcess:
    """Helper to run foundry-server as a subprocess and exchange JSON-RPC."""

    def __init__(self, foundry_home: str, workspace: str):
        env = {**os.environ,
               "FOUNDRY_HOME": foundry_home,
               "FOUNDRY_WORKSPACE": workspace}
        # Use sys.executable (not "python3") so the test suite is portable to
        # Windows, where the interpreter is `python.exe` / `py.exe` — same bug
        # pattern as installer F1 (Codex finding).
        self.proc = subprocess.Popen(
            [sys.executable, "-u", str(SERVER)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, env=env,
        )
        self.id_counter = 0
        # Initialize
        self.call("initialize", {"protocolVersion": "2025-11-25"})

    def call(self, method: str, params: dict = None) -> dict:
        self.id_counter += 1
        request = {"jsonrpc": "2.0", "id": self.id_counter, "method": method}
        if params is not None:
            request["params"] = params
        self.proc.stdin.write(json.dumps(request) + "\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        return json.loads(line) if line else {}

    def tool_call(self, tool_name: str, args: dict = None) -> dict:
        """Call a tool and unwrap the JSON content."""
        resp = self.call("tools/call", {"name": tool_name, "arguments": args or {}})
        if "error" in resp:
            return {"_rpc_error": resp["error"]}
        result = resp.get("result", {})
        # If Tasks-primitive response, return the full shape
        if "tasks" in result:
            return result
        # Otherwise unwrap text content
        if "content" in result and result["content"]:
            try:
                return json.loads(result["content"][0]["text"])
            except (json.JSONDecodeError, KeyError):
                return result
        return result

    def close(self):
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=2)
        except Exception:
            self.proc.kill()


class TestInitialize(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="foundry-test-")
        self.workspace = tempfile.mkdtemp(prefix="foundry-ws-")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)
        shutil.rmtree(self.workspace, ignore_errors=True)

    def test_initialize_returns_protocol_version(self):
        srv = ServerProcess(self.tmpdir, self.workspace)
        # initialize was already called in __init__; check the cached state via tools/list
        resp = srv.call("tools/list")
        srv.close()
        self.assertIn("result", resp)
        self.assertIn("tools", resp["result"])

    def test_initialize_declares_required_capabilities(self):
        # Manually run an initialize to capture the response
        env = {**os.environ, "FOUNDRY_HOME": self.tmpdir, "FOUNDRY_WORKSPACE": self.workspace}
        proc = subprocess.Popen(
            [sys.executable, "-u", str(SERVER)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, env=env,
        )
        proc.stdin.write(json.dumps({
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-11-25"},
        }) + "\n")
        proc.stdin.flush()
        line = proc.stdout.readline()
        proc.stdin.close()
        proc.wait(timeout=2)

        resp = json.loads(line)
        caps = resp["result"]["capabilities"]
        # Per spec-review M3: declare BOTH tools.tasks AND top-level tasks
        self.assertTrue(caps["tools"]["tasks"])
        self.assertIn("tasks", caps)
        self.assertIn("resources", caps)
        self.assertIn("sampling", caps)
        self.assertEqual(resp["result"]["protocolVersion"], "2025-11-25")


class TestToolList(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="foundry-test-")
        self.workspace = tempfile.mkdtemp(prefix="foundry-ws-")
        self.srv = ServerProcess(self.tmpdir, self.workspace)

    def tearDown(self):
        self.srv.close()
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)
        shutil.rmtree(self.workspace, ignore_errors=True)

    def test_tools_list_default_excludes_claude_bridge(self):
        resp = self.srv.call("tools/list")
        tools = resp["result"]["tools"]
        names = [t["name"] for t in tools]
        # Default config has enable_claude_bridge=false, so foundry_claude should be hidden
        self.assertNotIn("foundry_claude", names)
        # All 16 other tools should be present (v0.4 added foundry_capabilities)
        expected = {
            "foundry_health", "foundry_capabilities",
            "foundry_design", "foundry_execute", "foundry_review",
            "foundry_codex", "foundry_gemini",
            "foundry_status", "foundry_cancel",
            "foundry_skill_list", "foundry_skill_invoke",
            "foundry_log_action",
            "foundry_task_create", "foundry_task_list",
            "foundry_task_get", "foundry_task_update",
        }
        self.assertEqual(set(names), expected)

    def test_all_tools_have_valid_json_schema(self):
        resp = self.srv.call("tools/list")
        tools = resp["result"]["tools"]
        for t in tools:
            self.assertIn("name", t)
            self.assertIn("description", t)
            self.assertIn("inputSchema", t)
            self.assertEqual(t["inputSchema"]["type"], "object")
            self.assertIn("properties", t["inputSchema"])

    def test_under_128_tool_ceiling(self):
        resp = self.srv.call("tools/list")
        # VS Code Copilot caps at 128 tools per chat request
        self.assertLessEqual(len(resp["result"]["tools"]), 30,
                             "foundry should stay well under 128 to leave headroom")


class TestCapabilitiesTool(unittest.TestCase):
    """v0.4 WP-2 — foundry_capabilities tool: shape, readOnlyHint, 16-tool count,
    R4 cap guard, manifest-missing safe default (C2, §6)."""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="foundry-test-")
        self.workspace = tempfile.mkdtemp(prefix="foundry-ws-")
        self.srv = ServerProcess(self.tmpdir, self.workspace)

    def tearDown(self):
        self.srv.close()
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)
        shutil.rmtree(self.workspace, ignore_errors=True)

    def test_capabilities_in_tools_list_with_readonly_hint(self):
        resp = self.srv.call("tools/list")
        tools = resp["result"]["tools"]
        by_name = {t["name"]: t for t in tools}
        self.assertIn("foundry_capabilities", by_name)
        cap = by_name["foundry_capabilities"]
        self.assertIs(cap["annotations"]["readOnlyHint"], True)
        # readOnly tool takes no required params.
        self.assertNotIn("required", cap["inputSchema"])

    def test_visible_tool_count_is_16_bridge_disabled(self):
        resp = self.srv.call("tools/list")
        tools = resp["result"]["tools"]
        names = [t["name"] for t in tools]
        # Bridge disabled by default → foundry_claude hidden → exactly 16 visible.
        self.assertNotIn("foundry_claude", names)
        self.assertEqual(len(tools), 16, msg=f"expected 16 visible tools, got {names}")

    def test_under_r4_25_tool_cap(self):
        resp = self.srv.call("tools/list")
        # R4: foundry-server ≤ 25 tools.
        self.assertLessEqual(len(resp["result"]["tools"]), 25,
                             "foundry-server must stay within the R4 25-tool cap")

    def test_manifest_missing_returns_safe_default_not_error(self):
        # Fresh FOUNDRY_HOME has no capabilities.json yet (first-start scan may
        # be in flight). The tool must return a manifest hint, never an RPC error.
        result = self.srv.tool_call("foundry_capabilities")
        self.assertNotIn("_rpc_error", result)
        self.assertNotIn("error", result)
        hint = result["manifest_hint"]
        # Safe default (scanning) OR a freshly-written real manifest — both have
        # schema_version 1 and a tier; neither is an error.
        self.assertEqual(hint["schema_version"], 1)
        self.assertIn("tier", hint)

    def test_response_has_all_five_keys(self):
        result = self.srv.tool_call("foundry_capabilities")
        for key in ("manifest_hint", "live_probes", "recommended_routing",
                    "refresh_command", "routing_schema"):
            self.assertIn(key, result, msg=f"missing key {key!r}")
        self.assertEqual(result["routing_schema"], 1)
        # recommended_routing carries both lanes; values are CLI tool or floor.
        routing = result["recommended_routing"]
        self.assertIn("design_challenge", routing)
        self.assertIn("analyst", routing)
        # refresh_command points at the deployed refresh script.
        self.assertIn("refresh_capabilities.py", result["refresh_command"])

    def test_recommended_routing_falls_to_floor_when_no_clis(self):
        # On a host with no external AI CLIs in PATH, both lanes resolve to the
        # native subagent floor (live-recomputed). This is the common prod case.
        result = self.srv.tool_call("foundry_capabilities")
        routing = result["recommended_routing"]
        live = result["live_probes"]
        if not (live.get("codex", {}).get("available")):
            self.assertEqual(routing["design_challenge"], "native_subagent:challenger")
        if not (live.get("gemini", {}).get("available")
                or live.get("agy", {}).get("available")):
            self.assertEqual(routing["analyst"], "native_subagent:analyst")


class TestPerspectivePolicy(unittest.TestCase):
    """WP-2 (v0.5, design §6): foundry_capabilities gains a perspective_policy
    SIBLING key; the frozen 2-key recommended_routing contract is byte-identical
    (Codex C1 regression guard); readOnlyHint stays true; the projection is pure.
    No new MCP tool is added (R4 unchanged).
    """

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="foundry-pp-")
        self.workspace = tempfile.mkdtemp(prefix="foundry-pp-ws-")
        self.srv = ServerProcess(self.tmpdir, self.workspace)

    def tearDown(self):
        self.srv.close()
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)
        shutil.rmtree(self.workspace, ignore_errors=True)

    def test_perspective_policy_present_as_sibling(self):
        result = self.srv.tool_call("foundry_capabilities", {"complexity": "complex"})
        self.assertIn("perspective_policy", result)
        pp = result["perspective_policy"]
        # Shape from roster.resolve_perspectives (POLICY_SCHEMA_VERSION-tagged).
        for key in ("complexity", "master", "perspectives", "caps", "diversity",
                    "truncated", "policy_schema"):
            self.assertIn(key, pp, msg=f"perspective_policy missing {key!r}")
        self.assertEqual(pp["complexity"], "complex")
        self.assertEqual(len(pp["perspectives"]), 4)
        self.assertEqual(pp["policy_schema"], 1)

    def test_complexity_arg_sizes_the_plan(self):
        for band, count in (("trivial", 0), ("simple", 1),
                            ("medium", 2), ("complex", 4)):
            with self.subTest(complexity=band):
                pp = self.srv.tool_call(
                    "foundry_capabilities", {"complexity": band})["perspective_policy"]
                self.assertEqual(len(pp["perspectives"]), count)

    def test_default_complexity_is_medium(self):
        # Omitting complexity defaults to medium (2 perspectives).
        pp = self.srv.tool_call("foundry_capabilities")["perspective_policy"]
        self.assertEqual(pp["complexity"], "medium")
        self.assertEqual(len(pp["perspectives"]), 2)

    def test_recommended_routing_unchanged_frozen_contract(self):
        # THE Codex C1 regression guard: recommended_routing must remain EXACTLY
        # the frozen 2-key lane->executor contract, regardless of the new sibling.
        result = self.srv.tool_call("foundry_capabilities", {"complexity": "complex"})
        routing = result["recommended_routing"]
        self.assertEqual(set(routing.keys()), {"design_challenge", "analyst"},
                         msg="recommended_routing must stay the frozen 2-key contract")
        # Values are still the v0.4 grammar (CLI tool name OR native floor).
        for lane, val in routing.items():
            self.assertTrue(
                val.startswith("foundry_") or val.startswith("native_subagent:"),
                msg=f"{lane} value {val!r} outside the frozen routing grammar")
        # The five frozen response keys are all still present (additive change).
        for key in ("manifest_hint", "live_probes", "recommended_routing",
                    "refresh_command", "routing_schema"):
            self.assertIn(key, result)

    def test_routing_identical_across_complexity_values(self):
        # The new complexity arg sizes perspective_policy ONLY — it must NEVER
        # perturb recommended_routing (the two are decoupled by design §0/§4).
        a = self.srv.tool_call(
            "foundry_capabilities", {"complexity": "trivial"})["recommended_routing"]
        b = self.srv.tool_call(
            "foundry_capabilities", {"complexity": "complex"})["recommended_routing"]
        self.assertEqual(a, b)

    def test_readonly_hint_still_true(self):
        resp = self.srv.call("tools/list")
        by_name = {t["name"]: t for t in resp["result"]["tools"]}
        cap = by_name["foundry_capabilities"]
        self.assertIs(cap["annotations"]["readOnlyHint"], True)
        # The optional complexity arg must NOT make any param required.
        self.assertNotIn("required", cap["inputSchema"])

    def test_no_new_tool_added_r4(self):
        # WP-2 adds a sibling KEY, not a tool. Visible count stays 16.
        resp = self.srv.call("tools/list")
        names = [t["name"] for t in resp["result"]["tools"]]
        self.assertNotIn("foundry_claude", names)
        self.assertEqual(len(names), 16)

    def test_projection_is_pure_same_input_same_output(self):
        # Idempotency / readOnly honesty: identical inputs -> identical plan.
        a = self.srv.tool_call(
            "foundry_capabilities", {"complexity": "complex"})["perspective_policy"]
        b = self.srv.tool_call(
            "foundry_capabilities", {"complexity": "complex"})["perspective_policy"]
        self.assertEqual(a, b)

    def test_perspective_policy_reflects_user_roster(self):
        # A hand-edited config.json model_roster flows into perspective_policy via
        # roster.read_roster (deep-merge), proving "one config edit swaps models".
        cfg = Path(self.tmpdir) / "config.json"
        cfg.write_text(json.dumps({
            "model_roster": {
                "schema_version": 1,
                "vendors": {"openai": ["GPT-CUSTOM (copilot)", "GPT-5 mini (copilot)"]},
            }
        }))
        # simple -> one challenger tuple on openai head = our custom model.
        pp = self.srv.tool_call(
            "foundry_capabilities", {"complexity": "simple"})["perspective_policy"]
        self.assertEqual(len(pp["perspectives"]), 1)
        self.assertEqual(pp["perspectives"][0]["model"], "GPT-CUSTOM (copilot)")


class TestFoundryHealth(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="foundry-test-")
        self.workspace = tempfile.mkdtemp(prefix="foundry-ws-")
        self.srv = ServerProcess(self.tmpdir, self.workspace)

    def tearDown(self):
        self.srv.close()
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)
        shutil.rmtree(self.workspace, ignore_errors=True)

    def test_health_returns_expected_shape(self):
        result = self.srv.tool_call("foundry_health")
        self.assertTrue(result["ok"])
        self.assertEqual(result["protocol"], "2025-11-25")
        self.assertIn("backends", result)
        self.assertIn("codex", result["backends"])
        self.assertIn("gemini", result["backends"])
        self.assertIn("claude", result["backends"])
        self.assertEqual(result["active_jobs"], 0)
        self.assertFalse(result["config"]["enable_claude_bridge"])

    def test_health_workspace_matches_env(self):
        result = self.srv.tool_call("foundry_health")
        self.assertEqual(result["workspace"], str(Path(self.workspace).resolve()))


class TestTaskCRUD(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="foundry-test-")
        self.workspace = tempfile.mkdtemp(prefix="foundry-ws-")
        self.srv = ServerProcess(self.tmpdir, self.workspace)

    def tearDown(self):
        self.srv.close()
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)
        shutil.rmtree(self.workspace, ignore_errors=True)

    def test_create_get_update_done_lifecycle(self):
        # Create
        r1 = self.srv.tool_call("foundry_task_create", {
            "title": "test task",
            "description": "lifecycle test",
            "priority": "high",
            "tags": ["test", "lifecycle"],
        })
        self.assertTrue(r1["created"])
        task_id = r1["id"]
        # Get
        r2 = self.srv.tool_call("foundry_task_get", {"id": task_id})
        self.assertEqual(r2["title"], "test task")
        self.assertEqual(r2["status"], "new")
        self.assertEqual(r2["priority"], "high")
        # Update
        r3 = self.srv.tool_call("foundry_task_update", {
            "id": task_id, "status": "executing", "assigned_agent": "bob",
        })
        self.assertTrue(r3["updated"])
        # Verify update applied
        r4 = self.srv.tool_call("foundry_task_get", {"id": task_id})
        self.assertEqual(r4["status"], "executing")
        self.assertEqual(r4["assigned_agent"], "bob")
        # List filtered by status
        r5 = self.srv.tool_call("foundry_task_list", {"status": "executing"})
        self.assertEqual(r5["count"], 1)
        self.assertEqual(r5["tasks"][0]["id"], task_id)
        # Complete
        r6 = self.srv.tool_call("foundry_task_update", {"id": task_id, "status": "done"})
        self.assertTrue(r6["updated"])
        r7 = self.srv.tool_call("foundry_task_get", {"id": task_id})
        self.assertEqual(r7["status"], "done")
        self.assertIsNotNone(r7["completed_at"])

    def test_get_unknown_task_returns_error(self):
        r = self.srv.tool_call("foundry_task_get", {"id": 9999})
        self.assertIn("error", r)


class TestLogAction(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="foundry-test-")
        self.workspace = tempfile.mkdtemp(prefix="foundry-ws-")
        self.srv = ServerProcess(self.tmpdir, self.workspace)

    def tearDown(self):
        self.srv.close()
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)
        shutil.rmtree(self.workspace, ignore_errors=True)

    def test_action_appends_to_jsonl(self):
        r = self.srv.tool_call("foundry_log_action", {
            "action": "test log entry",
            "agent": "test",
            "result": "ok",
        })
        self.assertTrue(r["logged"])
        log_path = Path(r["path"])
        self.assertTrue(log_path.exists())
        with log_path.open() as f:
            entries = [json.loads(line) for line in f if line.strip()]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["action"], "test log entry")
        self.assertEqual(entries[0]["agent"], "test")
        self.assertIn("timestamp", entries[0])


class TestSkillRegistry(unittest.TestCase):
    """Skill enumeration via foundry_skill_list.

    v0.2.0 path standardization (Microsoft Agent Skills alignment): the
    foundry-installed family lives at `~/.copilot/skills/`. To keep tests
    isolated from the user's real `~/.copilot/`, we override `HOME` to a
    tmpdir and plant fixtures under `<HOME>/.copilot/skills/`.
    """

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="foundry-test-")
        self.workspace = tempfile.mkdtemp(prefix="foundry-ws-")
        self.fake_home = tempfile.mkdtemp(prefix="foundry-home-")
        # Plant a fake skill in the MS-standardized global skill dir
        skill_dir = Path(self.fake_home) / ".copilot" / "skills" / "test-skill"
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text(
            "---\nname: test-skill\ndescription: A test skill\n---\n# Test\n"
        )
        # Build a ServerProcess with HOME override so Path.home() returns fake_home
        env = {**os.environ,
               "FOUNDRY_HOME": self.tmpdir,
               "FOUNDRY_WORKSPACE": self.workspace,
               "HOME": self.fake_home}
        proc = subprocess.Popen(
            [sys.executable, "-u", str(SERVER)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, env=env,
        )
        self.srv = ServerProcess.__new__(ServerProcess)
        self.srv.proc = proc
        self.srv.id_counter = 0
        self.srv.call("initialize", {"protocolVersion": "2025-11-25"})

    def tearDown(self):
        self.srv.close()
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)
        shutil.rmtree(self.workspace, ignore_errors=True)
        shutil.rmtree(self.fake_home, ignore_errors=True)

    def test_skill_list_finds_planted_skill(self):
        r = self.srv.tool_call("foundry_skill_list", {})
        names = [s["name"] for s in r["skills"]]
        self.assertIn("test-skill", names)
        self.assertGreaterEqual(r["count"], 1)


class TestSkillRegistryPathStandardization(unittest.TestCase):
    """v0.2.0 regression — Microsoft Agent Skills alignment.

    Three contract assertions for the global-path relocation:

    1. The new canonical path `~/.copilot/skills/` is the discovery source,
       and the `source` tag on each returned skill reads `"copilot"`.
    2. The v0.1.x path `~/.vs-code-foundry/skills/` is NO LONGER in the
       discovery set — a skill planted there is NOT returned. This catches
       any accidental re-introduction of the legacy enumeration root.
    3. The F4 dual-opt-in invariant for `~/.claude/skills/` is preserved —
       both the config flag (`read_claude_skills`) AND the per-call
       parameter (`include_claude`) are still required, regardless of
       the path move. Re-verifies the v0.1.3 fix is not regressed.

    All tests use `HOME=tmpdir` + `FOUNDRY_HOME=tmpdir` so they never
    touch the real `~/.copilot/` or `~/.claude/`.
    """

    def setUp(self):
        self.foundry_home = tempfile.mkdtemp(prefix="foundry-v020-")
        self.workspace = tempfile.mkdtemp(prefix="foundry-ws-v020-")
        self.fake_home = tempfile.mkdtemp(prefix="foundry-home-v020-")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.foundry_home, ignore_errors=True)
        shutil.rmtree(self.workspace, ignore_errors=True)
        shutil.rmtree(self.fake_home, ignore_errors=True)

    def _make_server(self, read_claude_skills: bool = False):
        """Spin up a ServerProcess with HOME override + chosen config flag."""
        cfg_path = Path(self.foundry_home) / "config.json"
        cfg = {
            "task_db_path": str(Path(self.foundry_home) / "tasks.db"),
            "actions_log_path": str(Path(self.foundry_home) / "actions.jsonl"),
            "enable_claude_bridge": False,
            "read_claude_skills": read_claude_skills,
        }
        cfg_path.write_text(json.dumps(cfg))
        env = {**os.environ,
               "FOUNDRY_HOME": self.foundry_home,
               "FOUNDRY_WORKSPACE": self.workspace,
               "HOME": self.fake_home}
        proc = subprocess.Popen(
            [sys.executable, "-u", str(SERVER)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, env=env,
        )
        srv = ServerProcess.__new__(ServerProcess)
        srv.proc = proc
        srv.id_counter = 0
        srv.call("initialize", {"protocolVersion": "2025-11-25"})
        return srv

    def test_skill_list_reads_from_copilot_path(self):
        """Skill planted under ~/.copilot/skills/ is returned with source='copilot'."""
        skill_dir = Path(self.fake_home) / ".copilot" / "skills" / "foo"
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text(
            "---\nname: foo\ndescription: copilot-path skill\n---\n# Foo\n"
        )
        srv = self._make_server()
        try:
            r = srv.tool_call("foundry_skill_list", {})
            matches = [s for s in r["skills"] if s["name"] == "foo"]
            self.assertEqual(len(matches), 1,
                             f"expected 1 'foo' skill from ~/.copilot/skills/, got {r['skills']}")
            self.assertEqual(matches[0]["source"], "copilot",
                             "source tag for foundry-installed family must be 'copilot' in v0.2.0")
        finally:
            srv.close()

    def test_skill_list_does_not_read_vs_code_foundry_skills_path(self):
        """Skill planted under ~/.vs-code-foundry/skills/ is NOT returned.

        Catches accidental re-introduction of the v0.1.x enumeration root.
        """
        legacy_skill_dir = Path(self.fake_home) / ".vs-code-foundry" / "skills" / "legacy-only"
        legacy_skill_dir.mkdir(parents=True)
        (legacy_skill_dir / "SKILL.md").write_text(
            "---\nname: legacy-only\ndescription: v0.1.x location\n---\n"
        )
        # Also plant the FOUNDRY_HOME/skills/ path (which is what some test envs use)
        foundry_home_skill = Path(self.foundry_home) / "skills" / "foundry-home-legacy"
        foundry_home_skill.mkdir(parents=True)
        (foundry_home_skill / "SKILL.md").write_text(
            "---\nname: foundry-home-legacy\ndescription: legacy FOUNDRY_HOME loc\n---\n"
        )
        srv = self._make_server()
        try:
            r = srv.tool_call("foundry_skill_list", {})
            names = [s["name"] for s in r["skills"]]
            self.assertNotIn("legacy-only", names,
                             f"v0.1.x path ~/.vs-code-foundry/skills/ must not be in discovery set: {names}")
            self.assertNotIn("foundry-home-legacy", names,
                             f"FOUNDRY_HOME/skills/ must not be in discovery set: {names}")
        finally:
            srv.close()

    def test_skill_list_dual_opt_in_unchanged(self):
        """F4 dual-opt-in invariant is preserved across the v0.2.0 path move.

        Re-verifies the v0.1.3 fix: ~/.claude/skills/ reads still require
        BOTH the config flag AND the per-call parameter. Either alone
        must not leak the Claude side.
        """
        # Plant one skill at the new copilot path
        foundry_skill = Path(self.fake_home) / ".copilot" / "skills" / "foundry-only-v020"
        foundry_skill.mkdir(parents=True)
        (foundry_skill / "SKILL.md").write_text(
            "---\nname: foundry-only-v020\ndescription: copilot side\n---\n"
        )
        # Plant one skill at claude path
        claude_skill = Path(self.fake_home) / ".claude" / "skills" / "claude-only-v020"
        claude_skill.mkdir(parents=True)
        (claude_skill / "SKILL.md").write_text(
            "---\nname: claude-only-v020\ndescription: claude side\n---\n"
        )

        def _close_pipes(p):
            for stream in (p.stdin, p.stdout, p.stderr):
                try:
                    if stream is not None:
                        stream.close()
                except Exception:
                    pass

        # Case 1: config off, per-call off -> only foundry side
        srv = self._make_server(read_claude_skills=False)
        try:
            r = srv.tool_call("foundry_skill_list", {})
            names = sorted(s["name"] for s in r["skills"])
            self.assertEqual(names, ["foundry-only-v020"])
        finally:
            srv.close()
            _close_pipes(srv.proc)

        # Case 2: config off, per-call on -> still only foundry side (gate holds)
        srv = self._make_server(read_claude_skills=False)
        try:
            r = srv.tool_call("foundry_skill_list", {"include_claude": True})
            names = sorted(s["name"] for s in r["skills"])
            self.assertEqual(names, ["foundry-only-v020"],
                             "include_claude=true bypassed missing config flag (F4 regression)")
        finally:
            srv.close()
            _close_pipes(srv.proc)

        # Case 3: config on, per-call off -> only foundry side (gate holds the other way)
        srv = self._make_server(read_claude_skills=True)
        try:
            r = srv.tool_call("foundry_skill_list", {})
            names = sorted(s["name"] for s in r["skills"])
            self.assertEqual(names, ["foundry-only-v020"],
                             "config flag alone leaked claude skills (F4 regression)")
        finally:
            srv.close()
            _close_pipes(srv.proc)

        # Case 4: both on -> both sides
        srv = self._make_server(read_claude_skills=True)
        try:
            r = srv.tool_call("foundry_skill_list", {"include_claude": True})
            names = sorted(s["name"] for s in r["skills"])
            self.assertEqual(names, ["claude-only-v020", "foundry-only-v020"])
        finally:
            srv.close()
            _close_pipes(srv.proc)


class TestClaudeSkillsDualOptIn(unittest.TestCase):
    """Regression for F4: foundry_health and foundry_skill_list must respect
    AGENTS.md R2 dual-opt-in for reading ~/.claude/skills/. Both the config
    flag (read_claude_skills) AND a per-call argument (include_claude) must
    be true. Either alone must not leak.

    Uses HOME=tmpdir so the test plants its OWN fake claude skill in
    `<HOME>/.claude/skills/` — we never touch the real ~/.claude.
    """

    def setUp(self):
        self.foundry_home = tempfile.mkdtemp(prefix="foundry-dual-")
        self.workspace = tempfile.mkdtemp(prefix="foundry-ws-dual-")
        self.fake_home = tempfile.mkdtemp(prefix="foundry-home-dual-")
        # Plant a foundry skill at the v0.2.0 standardized path
        # (~/.copilot/skills/, MS Agent Skills alignment).
        fs = Path(self.fake_home) / ".copilot" / "skills" / "foundry-only"
        fs.mkdir(parents=True)
        (fs / "SKILL.md").write_text(
            "---\nname: foundry-only\ndescription: copilot-side test skill\n---\n"
        )
        # Plant a fake claude skill under HOME/.claude/skills/
        cs = Path(self.fake_home) / ".claude" / "skills" / "claude-only"
        cs.mkdir(parents=True)
        (cs / "SKILL.md").write_text(
            "---\nname: claude-only\ndescription: claude-side test skill\n---\n"
        )

    def tearDown(self):
        import shutil
        shutil.rmtree(self.foundry_home, ignore_errors=True)
        shutil.rmtree(self.workspace, ignore_errors=True)
        shutil.rmtree(self.fake_home, ignore_errors=True)

    def _make_server(self, read_claude_skills: bool):
        """Build a ServerProcess with the chosen config flag, isolated HOME."""
        cfg_path = Path(self.foundry_home) / "config.json"
        cfg = {
            "task_db_path": str(Path(self.foundry_home) / "tasks.db"),
            "actions_log_path": str(Path(self.foundry_home) / "actions.jsonl"),
            "enable_claude_bridge": False,
            "read_claude_skills": read_claude_skills,
        }
        cfg_path.write_text(json.dumps(cfg))
        # Wrap ServerProcess to inject HOME override
        proc = subprocess.Popen(
            [sys.executable, "-u", str(SERVER)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True,
            env={**os.environ,
                 "FOUNDRY_HOME": self.foundry_home,
                 "FOUNDRY_WORKSPACE": self.workspace,
                 "HOME": self.fake_home},
        )

        class _Wrap:
            def __init__(self, p): self.proc = p; self.id_counter = 0
            def call(self, method, params=None):
                self.id_counter += 1
                req = {"jsonrpc": "2.0", "id": self.id_counter, "method": method}
                if params is not None:
                    req["params"] = params
                self.proc.stdin.write(json.dumps(req) + "\n")
                self.proc.stdin.flush()
                return json.loads(self.proc.stdout.readline())
            def tool_call(self, name, args=None):
                r = self.call("tools/call", {"name": name, "arguments": args or {}})
                if "error" in r:
                    return {"_rpc_error": r["error"]}
                result = r.get("result", {})
                if "content" in result and result["content"]:
                    try:
                        return json.loads(result["content"][0]["text"])
                    except (json.JSONDecodeError, KeyError):
                        return result
                return result
            def close(self):
                try:
                    self.proc.stdin.close(); self.proc.wait(timeout=2)
                except Exception:
                    self.proc.kill()

        wrap = _Wrap(proc)
        wrap.call("initialize", {"protocolVersion": "2025-11-25"})
        return wrap

    def test_health_skill_count_excludes_claude_even_when_config_opted_in(self):
        """The crux of F4: foundry_health is a passive count and MUST NOT
        leak Claude-skill count regardless of config, because the caller
        didn't ask for it (no include_claude is even available on _health)."""
        srv = self._make_server(read_claude_skills=True)
        try:
            r = srv.tool_call("foundry_health")
            self.assertTrue(r["ok"])
            # Only the foundry skill should be counted
            self.assertEqual(r["skill_count"], 1,
                             f"foundry_health leaked claude skills: count={r['skill_count']}")
        finally:
            srv.close()

    def test_skill_list_default_excludes_claude(self):
        """Default call (no include_claude) returns only foundry skills."""
        srv = self._make_server(read_claude_skills=True)
        try:
            r = srv.tool_call("foundry_skill_list", {})
            names = sorted(s["name"] for s in r["skills"])
            self.assertEqual(names, ["foundry-only"])
        finally:
            srv.close()

    def test_skill_list_dual_opt_in_required(self):
        """include_claude=True alone (without config flag) MUST NOT leak."""
        srv = self._make_server(read_claude_skills=False)
        try:
            r = srv.tool_call("foundry_skill_list", {"include_claude": True})
            names = sorted(s["name"] for s in r["skills"])
            self.assertEqual(names, ["foundry-only"],
                             "include_claude=true bypassed missing config flag")
        finally:
            srv.close()

    def test_skill_list_includes_claude_when_both_opt_in(self):
        """Both config AND per-call true -> both skills returned."""
        srv = self._make_server(read_claude_skills=True)
        try:
            r = srv.tool_call("foundry_skill_list", {"include_claude": True})
            names = sorted(s["name"] for s in r["skills"])
            self.assertEqual(names, ["claude-only", "foundry-only"])
        finally:
            srv.close()


class TestClaudeBridgeDisabled(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="foundry-test-")
        self.workspace = tempfile.mkdtemp(prefix="foundry-ws-")
        self.srv = ServerProcess(self.tmpdir, self.workspace)

    def tearDown(self):
        self.srv.close()
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)
        shutil.rmtree(self.workspace, ignore_errors=True)

    def test_foundry_claude_returns_error_when_disabled(self):
        # foundry_claude isn't in tools/list, but if a caller tries to invoke it
        # by name anyway, the tool method returns an error message.
        r = self.srv.tool_call("foundry_claude", {"prompt": "test"})
        self.assertIn("error", r)
        # Either the wrapper rejects (unknown tool) or the tool returns an error
        # explaining the bridge is disabled.

    def test_health_reports_claude_disabled(self):
        r = self.srv.tool_call("foundry_health")
        self.assertFalse(r["backends"]["claude"]["available"])
        self.assertTrue(r["backends"]["claude"].get("disabled"))


class TestJobStatus(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="foundry-test-")
        self.workspace = tempfile.mkdtemp(prefix="foundry-ws-")
        self.srv = ServerProcess(self.tmpdir, self.workspace)

    def tearDown(self):
        self.srv.close()
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)
        shutil.rmtree(self.workspace, ignore_errors=True)

    def test_status_unknown_job_returns_error(self):
        r = self.srv.tool_call("foundry_status", {"job_id": "task-deadbeef"})
        self.assertIn("error", r)

    def test_cancel_unknown_job_returns_error(self):
        r = self.srv.tool_call("foundry_cancel", {"job_id": "task-deadbeef"})
        self.assertIn("error", r)


class TestResources(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="foundry-test-")
        self.workspace = tempfile.mkdtemp(prefix="foundry-ws-")
        # Plant an agent file
        agents_dir = Path(self.tmpdir) / "agents"
        agents_dir.mkdir(parents=True)
        (agents_dir / "foundry.agent.md").write_text(
            "---\nname: foundry\ndescription: test persona\n---\n# @foundry\n"
        )
        # Plant a design doc in workspace
        plans_dir = Path(self.workspace) / "docs" / "plans"
        plans_dir.mkdir(parents=True)
        (plans_dir / "test-design.md").write_text("# Test design\n")
        self.srv = ServerProcess(self.tmpdir, self.workspace)

    def tearDown(self):
        self.srv.close()
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)
        shutil.rmtree(self.workspace, ignore_errors=True)

    def test_resources_list_includes_config_and_agents_and_designs(self):
        resp = self.srv.call("resources/list")
        uris = [r["uri"] for r in resp["result"]["resources"]]
        self.assertIn("foundry://config", uris)
        self.assertIn("foundry://agents/foundry", uris)
        self.assertIn("foundry://design/test-design.md", uris)

    def test_resources_read_config_returns_json(self):
        resp = self.srv.call("resources/read", {"uri": "foundry://config"})
        contents = resp["result"]["contents"][0]
        cfg = json.loads(contents["text"])
        self.assertIn("enable_claude_bridge", cfg)

    def test_resources_read_agent_returns_markdown(self):
        resp = self.srv.call("resources/read", {"uri": "foundry://agents/foundry"})
        contents = resp["result"]["contents"][0]
        self.assertIn("@foundry", contents["text"])
        self.assertEqual(contents["mimeType"], "text/markdown")

    def test_resources_read_unknown_returns_error(self):
        resp = self.srv.call("resources/read", {"uri": "foundry://nonexistent/x"})
        result = resp.get("result", {})
        self.assertIn("error", result)


class TestResourceTraversal(unittest.TestCase):
    """F3 regression: foundry://agents/ and foundry://design/ must reject
    path-traversal attempts (../, absolute paths, embedded separators).
    """

    def setUp(self):
        import shutil
        self.tmpdir = tempfile.mkdtemp(prefix="foundry-rt-")
        self.workspace = tempfile.mkdtemp(prefix="foundry-ws-rt-")
        # Seed workspace with a docs/plans dir + a sibling secret
        (Path(self.workspace) / "docs" / "plans").mkdir(parents=True)
        (Path(self.workspace) / "docs" / "plans" / "real.md").write_text("legit content")
        (Path(self.workspace) / "SECRET.md").write_text("should not leak")
        # Seed an agents dir + a sibling secret under foundry-home
        (Path(self.tmpdir) / "agents").mkdir(parents=True)
        (Path(self.tmpdir) / "config").write_text("foundry-home secret")
        self.srv = ServerProcess(self.tmpdir, self.workspace)
        self._shutil = shutil

    def tearDown(self):
        self.srv.close()
        self._shutil.rmtree(self.tmpdir, ignore_errors=True)
        self._shutil.rmtree(self.workspace, ignore_errors=True)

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


class TestJobManagerStdin(unittest.TestCase):
    """Direct-import unit test for JobManager.spawn with stdin (F2 regression).

    Most tests in this suite use ServerProcess (subprocess + JSON-RPC), but F2
    is a bug in an in-process thread inside JobManager. The only way to test
    it without a real codex binary is to import JobManager directly.

    Platform note: uses /bin/cat — POSIX-only, matches the suite's portability
    bar (the existing tests also assume /tmp etc.).
    """

    def test_spawn_with_stdin_completes(self):
        # Add the foundry-server dir to sys.path so we can import JobManager
        import sys as _sys
        srv_dir = str(SERVER.parent)
        if srv_dir not in _sys.path:
            _sys.path.insert(0, srv_dir)
        from foundry_server import JobManager  # noqa: E402

        jm = JobManager()
        job = jm.spawn(kind="test", cmd=["/bin/cat"], cwd="/tmp",
                       stdin="hello foundry\n", timeout_s=5)
        # Wait for watcher (cat exits immediately after stdin closes)
        for _ in range(50):
            time.sleep(0.1)
            if job.status in ("succeeded", "failed", "cancelled"):
                break
        self.assertEqual(job.status, "succeeded",
                         msg=f"stderr={job.error_lines}")
        self.assertEqual(job.exit_code, 0)
        self.assertIn("hello foundry", "\n".join(job.output_lines))


# ------------------------------------------------------------------ WP-04 tests
#
# Two-server mcp.json template + installer's 4-case merge logic. The installer
# script lives at <repo-root>/installer/install-foundry.py and isn't a normal
# Python module (its filename contains a hyphen), so we load it via importlib
# spec_from_file_location to exercise _customize_mcp_template() and
# _merge_mcp_into_existing() directly.

_REPO_ROOT = SERVER.parent.parent  # foundry-server/ -> repo root
_INSTALLER_PATH = _REPO_ROOT / "installer" / "install-foundry.py"
_TEMPLATE_PATH = _REPO_ROOT / "templates" / ".vscode" / "mcp.json"


def _load_installer_module():
    """Import installer/install-foundry.py despite the hyphen in its name."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("install_foundry_module",
                                                  str(_INSTALLER_PATH))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _import_foundry_server():
    """Import the foundry_server module in-process (sys.path insert)."""
    srv_dir = str(SERVER.parent)
    if srv_dir not in sys.path:
        sys.path.insert(0, srv_dir)
    import foundry_server  # noqa: E402
    return foundry_server


def _import_roster():
    """Import the roster module from the server dir (sys.path insert)."""
    srv_dir = str(SERVER.parent)
    if srv_dir not in sys.path:
        sys.path.insert(0, srv_dir)
    import roster  # noqa: E402
    return roster


# R9 display-name shape: "<Name ...> (<vendor>)" — a trailing parenthesised
# vendor tag, NOT a hyphenated id like "claude-opus-4-8". Used by TestRoster
# (and mirrored by the persona tripwires).
_R9_DISPLAY_NAME = re.compile(r"^.+\((anthropic|copilot|openai|google)\)$")


class TestConfigDeepMerge(unittest.TestCase):
    """WP-0 (v0.5): config load DEEP-merges a partial user config over defaults,
    and the installer PRESERVES an existing config.json on reinstall.

    Regression guard for the prior shallow ``dict.update`` (which would have
    erased defaulted siblings of any nested user block — the motivating case is
    a hand-edited nested ``model_roster``).
    """

    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="foundry-cfg-home-"))
        self.fs = _import_foundry_server()

    def tearDown(self):
        import shutil
        shutil.rmtree(self.home, ignore_errors=True)

    # ---- deep_merge unit ----

    def test_deep_merge_is_recursive_and_pure(self):
        base = {"a": 1, "nested": {"x": 1, "y": 2}, "keep": "base"}
        overlay = {"nested": {"y": 99, "z": 3}, "new": "v"}
        out = self.fs.deep_merge(base, overlay)
        # Nested merged key-by-key, not wholesale-replaced.
        self.assertEqual(out["nested"], {"x": 1, "y": 99, "z": 3})
        self.assertEqual(out["keep"], "base")
        self.assertEqual(out["new"], "v")
        # Pure: inputs unmutated.
        self.assertEqual(base["nested"], {"x": 1, "y": 2})
        self.assertNotIn("new", base)

    def test_deep_merge_overlay_list_replaces(self):
        base = {"v": {"anthropic": ["a", "b"]}}
        overlay = {"v": {"anthropic": ["c"]}}
        out = self.fs.deep_merge(base, overlay)
        # A list in the overlay REPLACES (no element-merge).
        self.assertEqual(out["v"]["anthropic"], ["c"])

    # ---- load_config deep-merge (the bug this fixes) ----

    def test_partial_nested_model_roster_survives(self):
        # A user config that only overrides ONE leaf under model_roster must NOT
        # erase the rest of the nested block. We seed a defaulted nested block
        # by writing a config that carries a full roster, then re-load with a
        # PARTIAL override and confirm sibling keys persist.
        cfg_path = self.home / "config.json"
        cfg_path.write_text(json.dumps({
            "model_roster": {
                "schema_version": 1,
                "lead_default": "Claude Opus 4.8 (anthropic)",
                "vendors": {"openai": ["GPT-5.5 (copilot)"]},
            },
            "max_concurrent_jobs": 3,
        }))
        loaded = self.fs.load_config(self.home)
        # User leaf wins.
        self.assertEqual(loaded["max_concurrent_jobs"], 3)
        # Nested user block preserved whole (deep-merge over defaults that lack
        # model_roster — so the entire user sub-tree must survive intact).
        self.assertEqual(loaded["model_roster"]["lead_default"],
                         "Claude Opus 4.8 (anthropic)")
        self.assertEqual(loaded["model_roster"]["vendors"]["openai"],
                         ["GPT-5.5 (copilot)"])
        # Defaulted top-level keys still present (deep-merge fills gaps).
        self.assertIn("task_db_path", loaded)
        self.assertFalse(loaded["enable_claude_bridge"])

    def test_shallow_update_regression_guard(self):
        # Simulate the OLD behaviour explicitly and assert our loader differs:
        # dict.update would replace a nested dict wholesale; deep_merge must not.
        defaults = {"model_roster": {"a": 1, "b": 2}}
        user = {"model_roster": {"b": 9}}
        shallow = dict(defaults)
        shallow.update(user)
        self.assertEqual(shallow["model_roster"], {"b": 9})  # the OLD bug
        merged = self.fs.deep_merge(defaults, user)
        self.assertEqual(merged["model_roster"], {"a": 1, "b": 9})  # fixed

    # ---- installer preserve ----

    def test_installer_write_config_preserves_existing(self):
        inst = _load_installer_module()
        cfg_path = self.home / "config.json"
        # Hand-edited config with a custom nested model_roster + a tweaked leaf.
        cfg_path.write_text(json.dumps({
            "model_roster": {
                "lead_default": "Claude Opus 4.8 (anthropic)",
                "vendors": {"google": ["Gemini 3 Pro (copilot)"]},
            },
            "max_concurrent_jobs": 2,
            "enable_claude_bridge": True,
        }))
        # Reinstall must DEEP-MERGE defaults under existing values, not clobber.
        inst.write_config(self.home, enable_claude_bridge=False,
                          with_personal_os=False)
        result = json.loads(cfg_path.read_text())
        # User's hand-edited nested roster survives the reinstall.
        self.assertEqual(result["model_roster"]["lead_default"],
                         "Claude Opus 4.8 (anthropic)")
        self.assertEqual(result["model_roster"]["vendors"]["google"],
                         ["Gemini 3 Pro (copilot)"])
        # User leaves win over install defaults at the leaf level.
        self.assertEqual(result["max_concurrent_jobs"], 2)
        self.assertTrue(result["enable_claude_bridge"])
        # Install metadata still stamped + newly-introduced default keys filled.
        self.assertIn("installed_at", result)
        self.assertIn("task_db_path", result)

    def test_installer_write_config_fresh_is_valid(self):
        inst = _load_installer_module()
        cfg_path = self.home / "config.json"
        self.assertFalse(cfg_path.exists())
        inst.write_config(self.home, enable_claude_bridge=False,
                          with_personal_os=False)
        result = json.loads(cfg_path.read_text())
        self.assertIn("version", result)
        self.assertIn("installed_at", result)
        self.assertFalse(result["enable_claude_bridge"])


class TestRoster(unittest.TestCase):
    """WP-1 (v0.5, design §3 C1 / §4 / §6): roster.py — DEFAULT_ROSTER schema,
    read_roster deep-merge/corrupt-safety, resolve_perspectives complexity
    matrix + vendor-expansion + deterministic truncation + lead-self flag +
    R9 display-name shape + no-secrets guard. Stdlib unittest, tempfile based.
    """

    def setUp(self):
        self.roster = _import_roster()
        self.home = Path(tempfile.mkdtemp(prefix="foundry-roster-home-"))

    def tearDown(self):
        import shutil
        shutil.rmtree(self.home, ignore_errors=True)

    # ---- DEFAULT_ROSTER schema + freshness ----

    def test_default_roster_schema_keys(self):
        d = self.roster.DEFAULT_ROSTER()
        for key in ("schema_version", "lead_default", "vendors", "stances",
                    "fanout_policy", "caps"):
            self.assertIn(key, d, msg=f"DEFAULT_ROSTER missing {key}")
        self.assertEqual(d["schema_version"], self.roster.ROSTER_SCHEMA_VERSION)
        # All four complexity bands present in fanout_policy.
        for band in ("trivial", "simple", "medium", "complex"):
            self.assertIn(band, d["fanout_policy"])
        # Three vendors spanning the three families.
        self.assertEqual(set(d["vendors"].keys()), {"anthropic", "openai", "google"})

    def test_default_roster_is_fresh_copy(self):
        a = self.roster.DEFAULT_ROSTER()
        a["vendors"]["openai"].append("MUTANT")
        b = self.roster.DEFAULT_ROSTER()
        self.assertNotIn("MUTANT", b["vendors"]["openai"],
                         msg="DEFAULT_ROSTER must return a fresh copy each call")

    def test_all_model_strings_are_r9_display_names(self):
        d = self.roster.DEFAULT_ROSTER()
        models = [d["lead_default"]]
        for arr in d["vendors"].values():
            models.extend(arr)
        for m in models:
            with self.subTest(model=m):
                self.assertRegex(m, _R9_DISPLAY_NAME,
                                 msg=f"{m!r} is not an R9 display-name (needs '(vendor)')")

    # ---- read_roster deep-merge + corrupt safety ----

    def test_read_roster_missing_config_returns_default(self):
        # No config.json in home.
        r = self.roster.read_roster(self.home)
        self.assertEqual(r, self.roster.DEFAULT_ROSTER())

    def test_read_roster_deep_merges_partial_user_block(self):
        # User overrides ONE vendor array + lead_default only; everything else
        # must come from the default (deep-merge, not wholesale replace).
        (self.home / "config.json").write_text(json.dumps({
            "model_roster": {
                "schema_version": 1,
                "lead_default": "Claude Opus 4.8 (anthropic)",
                "vendors": {"openai": ["GPT-6 (copilot)"]},
            }
        }))
        r = self.roster.read_roster(self.home)
        # User leaf wins.
        self.assertEqual(r["vendors"]["openai"], ["GPT-6 (copilot)"])
        # Untouched vendors preserved from default (unknown keys preserved).
        self.assertIn("google", r["vendors"])
        self.assertIn("anthropic", r["vendors"])
        # Untouched nested blocks preserved.
        self.assertIn("complex", r["fanout_policy"])
        self.assertIn("stances", r)

    def test_read_roster_corrupt_json_returns_default(self):
        (self.home / "config.json").write_text("{ this is not json")
        r = self.roster.read_roster(self.home)
        self.assertEqual(r, self.roster.DEFAULT_ROSTER())  # never raises

    def test_read_roster_schema_mismatch_returns_default(self):
        (self.home / "config.json").write_text(json.dumps({
            "model_roster": {"schema_version": 999, "lead_default": "X (copilot)"}
        }))
        r = self.roster.read_roster(self.home)
        self.assertEqual(r, self.roster.DEFAULT_ROSTER())

    def test_read_roster_no_block_returns_default(self):
        (self.home / "config.json").write_text(json.dumps({"max_concurrent_jobs": 4}))
        r = self.roster.read_roster(self.home)
        self.assertEqual(r, self.roster.DEFAULT_ROSTER())

    def test_read_roster_strips_secretish_keys(self):
        # R14 defense-in-depth: a credential-looking key never survives into the
        # merged roster.
        (self.home / "config.json").write_text(json.dumps({
            "model_roster": {
                "schema_version": 1,
                "api_token": "sk-LEAK",
                "vendors": {"openai": ["GPT-5.5 (copilot)"], "auth_key": "nope"},
            }
        }))
        r = self.roster.read_roster(self.home)
        flat = json.dumps(r)
        self.assertNotIn("sk-LEAK", flat)
        self.assertNotIn("api_token", flat)
        self.assertNotIn("auth_key", flat)

    def test_no_secret_like_keys_in_default_roster(self):
        # The shipped default must itself carry no credential-shaped keys.
        flat = json.dumps(self.roster.DEFAULT_ROSTER()).lower()
        for marker in ("token", "secret", "password", "api_key", '"auth"'):
            self.assertNotIn(marker, flat,
                             msg=f"DEFAULT_ROSTER leaks a {marker!r}-shaped key")

    # ---- resolve_perspectives complexity matrix ----

    def test_complexity_matrix_counts(self):
        d = self.roster.DEFAULT_ROSTER()
        expected = {"trivial": 0, "simple": 1, "medium": 2, "complex": 4}
        for band, count in expected.items():
            with self.subTest(complexity=band):
                plan = self.roster.resolve_perspectives(band, d, live_probes={})
                self.assertEqual(len(plan["perspectives"]), count)
                self.assertEqual(plan["caps"]["max_parallel"], count)
                self.assertEqual(plan["policy_schema"],
                                 self.roster.POLICY_SCHEMA_VERSION)

    def test_unknown_complexity_defaults_to_medium(self):
        d = self.roster.DEFAULT_ROSTER()
        plan = self.roster.resolve_perspectives("wat", d, live_probes={})
        self.assertEqual(plan["complexity"], "medium")
        self.assertEqual(len(plan["perspectives"]), 2)

    # ---- vendor expansion ----

    def test_vendor_expansion_one_tuple_per_vendor(self):
        # complex challenger lists 3 vendors -> 3 challenger tuples (before the
        # max_parallel=4 truncation, which keeps proposer + all 3 challengers).
        d = self.roster.DEFAULT_ROSTER()
        plan = self.roster.resolve_perspectives("complex", d, live_probes={})
        challengers = [p for p in plan["perspectives"] if p["stance"] == "challenger"]
        self.assertEqual(len(challengers), 3)
        models = [c["model"] for c in challengers]
        # One per vendor (openai, google, anthropic heads), all distinct.
        self.assertEqual(len(set(models)), 3)

    # ---- deterministic truncation ----

    def test_deterministic_truncation_order(self):
        d = self.roster.DEFAULT_ROSTER()
        a = self.roster.resolve_perspectives("complex", d, live_probes={})
        b = self.roster.resolve_perspectives("complex", d, live_probes={})
        self.assertEqual(a, b, msg="same input must yield byte-identical plan")
        self.assertTrue(a["truncated"], msg="complex (6 expanded) must truncate to 4")
        # Stable order: policy order (proposer first), then vendor order.
        self.assertEqual(a["perspectives"][0]["stance"], "proposer")
        self.assertEqual([p["stance"] for p in a["perspectives"]],
                         ["proposer", "challenger", "challenger", "challenger"])

    def test_truncated_false_when_within_cap(self):
        d = self.roster.DEFAULT_ROSTER()
        for band in ("trivial", "simple", "medium"):
            with self.subTest(complexity=band):
                self.assertFalse(
                    self.roster.resolve_perspectives(band, d, live_probes={})["truncated"])

    # ---- lead-self independence flag ----

    def test_lead_self_flagged_not_independent(self):
        # Craft a roster whose vendor head EQUALS the master -> independent:false.
        d = self.roster.DEFAULT_ROSTER()
        master = d["lead_default"]
        d["vendors"]["anthropic"] = [master, "Claude Sonnet 4.6 (copilot)"]
        d["fanout_policy"]["simple"]["plan"] = [
            {"stance": "steelman", "vendors": ["anthropic"]}
        ]
        plan = self.roster.resolve_perspectives("simple", d, live_probes={})
        self.assertEqual(len(plan["perspectives"]), 1)
        p = plan["perspectives"][0]
        self.assertEqual(p["model"], master)
        self.assertFalse(p["independent"],
                         msg="a perspective on the master model must be independent:false")

    def test_non_lead_perspectives_are_independent(self):
        d = self.roster.DEFAULT_ROSTER()
        plan = self.roster.resolve_perspectives("medium", d, live_probes={})
        for p in plan["perspectives"]:
            # medium uses openai/google heads — neither equals the anthropic master.
            self.assertTrue(p["independent"])

    # ---- tier-qualified diversity facts ----

    def test_resolved_unknown_at_tier0(self):
        d = self.roster.DEFAULT_ROSTER()
        plan = self.roster.resolve_perspectives("medium", d, live_probes={})
        self.assertEqual(plan["diversity"]["resolved"], "unknown")
        self.assertTrue(plan["diversity"]["angle_verified"])

    def test_resolved_verified_at_tier2(self):
        d = self.roster.DEFAULT_ROSTER()
        for cli in ("codex", "gemini", "agy"):
            with self.subTest(cli=cli):
                plan = self.roster.resolve_perspectives(
                    "medium", d, live_probes={cli: {"available": True}})
                self.assertEqual(plan["diversity"]["resolved"], "verified")

    def test_requested_vendors_recorded(self):
        d = self.roster.DEFAULT_ROSTER()
        plan = self.roster.resolve_perspectives("complex", d, live_probes={})
        # complex requests openai, google, anthropic across its stances.
        self.assertEqual(set(plan["diversity"]["requested_vendors"]),
                         {"anthropic", "openai", "google"})

    # ---- defensive degradation (F10) ----

    def test_empty_vendor_tuple_dropped_not_crashed(self):
        d = self.roster.DEFAULT_ROSTER()
        d["vendors"]["openai"] = []  # empty vendor array
        d["fanout_policy"]["simple"]["plan"] = [
            {"stance": "challenger", "vendors": ["openai"]}
        ]
        plan = self.roster.resolve_perspectives("simple", d, live_probes={})
        # The empty-vendor tuple is dropped; no crash, no perspectives.
        self.assertEqual(plan["perspectives"], [])

    def test_unknown_stance_dropped(self):
        d = self.roster.DEFAULT_ROSTER()
        d["fanout_policy"]["simple"]["plan"] = [
            {"stance": "bogus_stance", "vendors": ["openai"]}
        ]
        # Unknown stance still resolves an angle (falls back to the stance name)
        # and a model, so it is NOT dropped for being unknown — but a malformed
        # entry (missing stance) IS dropped. Verify malformed-drop here.
        d["fanout_policy"]["medium"]["plan"] = [
            {"vendors": ["openai"]},  # no stance key -> dropped
            {"stance": "challenger", "vendors": ["openai"]},
        ]
        plan = self.roster.resolve_perspectives("medium", d, live_probes={})
        self.assertEqual(len(plan["perspectives"]), 1)
        self.assertEqual(plan["perspectives"][0]["stance"], "challenger")


class TestTwoServerMcpJsonTemplate(unittest.TestCase):
    """WP-04 (design §6.2/§6.3/§6.4): templates/.vscode/mcp.json registers both
    foundry-server AND personal-os-server, with placeholder strings that the
    installer interpolates at install-time. The 4-case mcp.json merge logic
    (§6.4) handles workspaces that already have one server registered.
    """

    def test_template_registers_both_servers_with_placeholders(self):
        """Loaded template must list both `foundry` and `personal-os` under
        `servers`, both `command` values must still be placeholder strings
        (no real paths), and both `args[1]` must end in `.py`.
        """
        self.assertTrue(_TEMPLATE_PATH.exists(),
                        msg=f"template missing: {_TEMPLATE_PATH}")
        cfg = json.loads(_TEMPLATE_PATH.read_text(encoding="utf-8"))
        servers = cfg.get("servers", {})
        self.assertIn("foundry", servers,
                      msg="template must register foundry-server")
        self.assertIn("personal-os", servers,
                      msg="template must register personal-os-server")

        for key in ("foundry", "personal-os"):
            cmd = servers[key]["command"]
            self.assertTrue(cmd.startswith("{{") and cmd.endswith("}}"),
                            msg=f"{key}.command should be a placeholder, "
                                f"got {cmd!r}")
            args = servers[key]["args"]
            self.assertGreaterEqual(len(args), 2,
                                    msg=f"{key}.args expected ['-u', path]")
            self.assertEqual(args[0], "-u")
            # args[1] is a *_SERVER_PATH placeholder in the template; after
            # the installer's _customize_mcp_template substitutes it the
            # result ends in `.py`. Verify the placeholder name signals a
            # path-to-a-.py file and that, once substituted, the result
            # does end in `.py`.
            self.assertTrue(args[1].endswith("_PATH}}"),
                            msg=f"{key}.args[1] should be a _PATH "
                                f"placeholder, got {args[1]!r}")
            mod = _load_installer_module()
            with tempfile.TemporaryDirectory(prefix="wp04-tpl-") as fhd:
                substituted = mod._customize_mcp_template(
                    _TEMPLATE_PATH, Path(fhd))
            self.assertTrue(
                substituted["servers"][key]["args"][1].endswith(".py"),
                msg=f"After substitution, {key}.args[1] should end in .py")

        # Sanity: the input prompts the foundry server expects are preserved.
        input_ids = {i.get("id") for i in cfg.get("inputs", [])}
        self.assertIn("foundry-codex-key", input_ids)
        self.assertIn("foundry-gemini-key", input_ids)

    def test_four_case_mcp_merge(self):
        """Exercise the 4-case merge matrix from design §6.4:

          (a) neither present              -> wholesale replace with template
          (b) foundry present, no PO       -> inject personal-os
          (c) no foundry, PO present       -> inject foundry
          (d) both present                 -> leave untouched (no overwrite)

        Operates on dict objects directly via _merge_mcp_into_existing() to
        avoid spinning up a real workspace per case.
        """
        mod = _load_installer_module()
        # Use a fake foundry_home so _customize_mcp_template yields real
        # absolute paths in both server entries.
        with tempfile.TemporaryDirectory(prefix="wp04-merge-") as fhd:
            foundry_home = Path(fhd)
            customized = mod._customize_mcp_template(_TEMPLATE_PATH, foundry_home)

            # Snapshot inputs[] count so we can verify de-duping in cases b/c.
            template_input_count = len(customized.get("inputs", []))

            # ---- Case (a): neither present ----
            existing_a = {}
            merged_a, action_a = mod._merge_mcp_into_existing(
                existing_a, json.loads(json.dumps(customized)))
            self.assertEqual(action_a, "neither-present")
            self.assertIn("foundry", merged_a["servers"])
            self.assertIn("personal-os", merged_a["servers"])

            # ---- Case (b): foundry present, personal-os absent ----
            existing_b = {
                "servers": {
                    "foundry": {
                        "type": "stdio",
                        "command": "/usr/bin/preexisting-python",
                        "args": ["-u", "/old/foundry_server.py"],
                    },
                },
            }
            merged_b, action_b = mod._merge_mcp_into_existing(
                existing_b, json.loads(json.dumps(customized)))
            self.assertEqual(action_b, "foundry-present")
            # foundry entry preserved (not overwritten).
            self.assertEqual(merged_b["servers"]["foundry"]["command"],
                             "/usr/bin/preexisting-python")
            # personal-os was injected.
            self.assertIn("personal-os", merged_b["servers"])
            # inputs[] was merged in.
            self.assertEqual(len(merged_b.get("inputs", [])), template_input_count)

            # ---- Case (c): personal-os present, foundry absent ----
            existing_c = {
                "servers": {
                    "personal-os": {
                        "type": "stdio",
                        "command": "/usr/bin/other-python",
                        "args": ["-u", "/old/personal_os_server.py"],
                    },
                },
            }
            merged_c, action_c = mod._merge_mcp_into_existing(
                existing_c, json.loads(json.dumps(customized)))
            self.assertEqual(action_c, "personal-os-present")
            self.assertEqual(merged_c["servers"]["personal-os"]["command"],
                             "/usr/bin/other-python")
            self.assertIn("foundry", merged_c["servers"])

            # ---- Case (d): both present -> no-op ----
            existing_d = {
                "servers": {
                    "foundry": {"command": "/keep/python", "args": []},
                    "personal-os": {"command": "/keep/python", "args": []},
                },
            }
            merged_d, action_d = mod._merge_mcp_into_existing(
                existing_d, json.loads(json.dumps(customized)))
            self.assertEqual(action_d, "both-present")
            # Untouched values still present.
            self.assertEqual(merged_d["servers"]["foundry"]["command"],
                             "/keep/python")
            self.assertEqual(merged_d["servers"]["personal-os"]["command"],
                             "/keep/python")

    def test_customize_substitutes_absolute_python_in_both_servers(self):
        """R5 compliance: after _customize_mcp_template(), BOTH server entries'
        `command` fields hold an absolute path to the running Python (no
        bare 'python3'). All 6 placeholders from design §6.3 are substituted.
        """
        mod = _load_installer_module()
        with tempfile.TemporaryDirectory(prefix="wp04-customize-") as fhd:
            foundry_home = Path(fhd)
            cfg = mod._customize_mcp_template(_TEMPLATE_PATH, foundry_home)

        # No placeholder strings should survive in the result.
        serialized = json.dumps(cfg)
        self.assertNotIn("{{", serialized,
                         msg=f"unsubstituted placeholder found in {serialized!r}")

        servers = cfg["servers"]
        for key in ("foundry", "personal-os"):
            cmd = servers[key]["command"]
            self.assertTrue(os.path.isabs(cmd),
                            msg=f"{key}.command must be absolute, got {cmd!r}")
            self.assertEqual(cmd, sys.executable,
                             msg=f"{key}.command must equal sys.executable")
            # The interpolated server path must be under foundry_home.
            server_arg = servers[key]["args"][1]
            self.assertTrue(server_arg.endswith(".py"),
                            msg=f"{key}.args[1] should end in .py, "
                                f"got {server_arg!r}")
            self.assertIn(str(foundry_home), server_arg,
                          msg=f"{key}.args[1] should sit under "
                              f"{foundry_home}, got {server_arg!r}")

        # Foundry server entry must also carry FOUNDRY_HOME env (design §6.2
        # symmetry refinement).
        self.assertEqual(servers["foundry"]["env"]["FOUNDRY_HOME"],
                         str(foundry_home))
        # Personal-os entry must carry both FOUNDRY_HOME and PERSONAL_OS_HOME.
        self.assertEqual(servers["personal-os"]["env"]["FOUNDRY_HOME"],
                         str(foundry_home))
        self.assertTrue(servers["personal-os"]["env"]["PERSONAL_OS_HOME"]
                        .startswith(str(foundry_home / "personal-os")),
                        msg="PERSONAL_OS_HOME should resolve to "
                            "<foundry_home>/personal-os")


class TestWindowsFallback(unittest.TestCase):
    """v0.3.1+ — install-foundry.cmd falls back to direct Python invocation
    when the .ps1 wrapper can't run (ExecutionPolicy / AppLocker / WDAC /
    CLM / GPO / Zone.Identifier blocks). These tests are spec-tests on the
    script text — runtime behavior is validated on a real Windows machine
    via remote_claude.md handover."""

    @classmethod
    def setUpClass(cls):
        repo_root = Path(__file__).resolve().parents[2]
        raw_cmd = (repo_root / "installer" / "install-foundry.cmd").read_text(encoding="utf-8")
        # Strip REM comments and trailing-:: comments so docstring text that
        # describes forbidden patterns ("NO -ExecutionPolicy Bypass") doesn't
        # trip the R1-hardening greps. Tests scan ACTIVE code only.
        cls.cmd_text = "\n".join(
            line for line in raw_cmd.splitlines()
            if not line.strip().upper().startswith("REM")
            and not line.strip().startswith("::")
        )
        cls.cmd_raw = raw_cmd
        cls.ps1_text = (repo_root / "installer" / "install-foundry.ps1").read_text(encoding="utf-8")

    # ---------- .cmd ----------

    def test_cmd_r1_hardening_no_executionpolicy_bypass(self):
        self.assertNotIn("-ExecutionPolicy Bypass", self.cmd_text,
                         msg="R1 violation: -ExecutionPolicy Bypass forbidden")
        self.assertNotIn("ExecutionPolicy Unrestricted", self.cmd_text)

    def test_cmd_r1_hardening_uses_file_invocation(self):
        # The .cmd must invoke .ps1 via -File only, never -Command.
        self.assertIn("-File", self.cmd_text)
        self.assertNotIn("-Command ", self.cmd_text)

    def test_cmd_r1_hardening_uses_noprofile_noninteractive(self):
        self.assertIn("-NoProfile", self.cmd_text)
        self.assertIn("-NonInteractive", self.cmd_text)

    def test_cmd_prefers_pwsh_then_powershell(self):
        pwsh_idx = self.cmd_text.find("pwsh.exe")
        ps_idx = self.cmd_text.find("powershell.exe")
        self.assertGreater(pwsh_idx, 0, msg="pwsh.exe detection missing")
        self.assertGreater(ps_idx, 0, msg="powershell.exe detection missing")
        self.assertLess(pwsh_idx, ps_idx, msg="pwsh.exe must be tried first (R1)")

    def test_cmd_detects_python_python3_py(self):
        for cand in ("python.exe", "python3.exe", "py.exe"):
            self.assertIn(cand, self.cmd_text,
                          msg=f"Python detection must try {cand} (R1)")

    def test_cmd_has_sentinel_setup(self):
        # The .cmd must set FOUNDRY_PS1_SENTINEL to a unique %TEMP% path
        # BEFORE invoking the .ps1, and check existence AFTER.
        self.assertIn("FOUNDRY_PS1_SENTINEL=", self.cmd_text)
        self.assertIn("%PS_SENTINEL%", self.cmd_text)
        self.assertIn("%TEMP%", self.cmd_text)

    def test_cmd_has_no_powershell_flag(self):
        self.assertIn("-NoPowerShell", self.cmd_text,
                      msg="user-facing -NoPowerShell opt-out must be parsed")

    def test_cmd_has_fallback_branch(self):
        self.assertIn(":try_python_direct", self.cmd_text,
                      msg="fallback label must exist")
        # The label must be reachable from at least 3 code paths:
        #   (1) -NoPowerShell flag
        #   (2) No PS executable in PATH
        #   (3) Sentinel absent after PS1 invocation
        self.assertGreaterEqual(self.cmd_text.count("goto :try_python_direct"), 3,
                                msg="fallback must be reachable from 3 paths")

    def test_cmd_translates_all_ps_flags_to_python_flags(self):
        # Every PS-style flag exposed by the .ps1 must have a substitution rule
        # in the :try_python_direct branch so the same args work via direct Python.
        translations = {
            "-Yes":                "--yes",
            "-PrefixPath ":        "--prefix ",
            "-WorkspacePath ":     "--workspace ",
            "-EnableClaudeBridge": "--enable-claude-bridge",
            "-SkipSmoke":          "--skip-smoke",
            "-WithPersonalOs":     "--with-personal-os",
            "-NoPersonalOs":       "--no-personal-os",
            "-MigrateLegacy":      "--migrate-legacy",
        }
        for ps_flag, py_flag in translations.items():
            pattern = f"!ARGS:{ps_flag}={py_flag}!"
            self.assertIn(pattern, self.cmd_text,
                          msg=f"missing translation: {ps_flag!r} -> {py_flag!r} "
                              f"(expected substring {pattern!r} in install-foundry.cmd)")

    def test_cmd_strips_nopowershell_before_translation(self):
        # -NoPowerShell is a .cmd-only flag; it must NOT pass through to the
        # Python installer (which would reject it). The strip must happen
        # before any other arg translation.
        self.assertIn("ARGS=!ARGS: -NoPowerShell=!", self.cmd_text)
        self.assertIn("ARGS=!ARGS:-NoPowerShell =!", self.cmd_text)
        self.assertIn("ARGS=!ARGS:-NoPowerShell=!", self.cmd_text)

    def test_cmd_zone_identifier_remediation_includes_nopowershell_hint(self):
        # v0.3.1+ adds a 4th remediation option pointing at -NoPowerShell.
        self.assertIn("Zone.Identifier", self.cmd_text)
        self.assertIn("-NoPowerShell %ARGS_RAW%", self.cmd_text,
                      msg="Zone.Identifier hint should suggest re-running with "
                          "-NoPowerShell as option 4")

    # ---------- .ps1 ----------

    def test_ps1_writes_sentinel_before_main_logic(self):
        # The sentinel write must appear BEFORE the param-block-following
        # $ErrorActionPreference line. (Param block is the first thing PS
        # parses; sentinel must be the first executable statement after.)
        sentinel_idx = self.ps1_text.find("$env:FOUNDRY_PS1_SENTINEL")
        erroraction_idx = self.ps1_text.find("$ErrorActionPreference")
        py_invocation_idx = self.ps1_text.find("& $Python.Source")
        self.assertGreater(sentinel_idx, 0, msg="PS1 must reference FOUNDRY_PS1_SENTINEL")
        self.assertLess(sentinel_idx, erroraction_idx,
                        msg="sentinel must be set BEFORE $ErrorActionPreference")
        self.assertLess(sentinel_idx, py_invocation_idx,
                        msg="sentinel must be set BEFORE invoking Python")

    def test_ps1_sentinel_uses_clm_tolerant_setcontent(self):
        # Set-Content works in Constrained Language Mode; New-Item / [IO.File]
        # do not. The sentinel write must use Set-Content for maximum reach.
        self.assertIn("Set-Content -Path $env:FOUNDRY_PS1_SENTINEL", self.ps1_text)
        self.assertIn("-ErrorAction SilentlyContinue", self.ps1_text,
                      msg="sentinel write must not error if path is invalid "
                          "(would otherwise abort the install before the .cmd "
                          "fallback fires)")


class TestPython314Compat(unittest.TestCase):
    """v0.3.2 — Python 3.14 / Windows console compatibility fixes.

    Covers two patches that surfaced from the v0.3.1 win11-laptop install:

    1. `datetime.utcnow()` is deprecated in Python 3.12+ and scheduled for
       removal. install-foundry.py must use `datetime.now(timezone.utc)`.
    2. Windows console default encoding (cp1252) cannot encode some UTF-8
       chars in smoke_runner.py log lines (em-dashes / smart quotes /
       etc.). smoke_runner.py must reconfigure stdout/stderr to UTF-8 at
       startup, and install-foundry.py must pass PYTHONIOENCODING=utf-8
       in the smoke subprocess env (defense-in-depth)."""

    @classmethod
    def setUpClass(cls):
        repo_root = Path(__file__).resolve().parents[2]
        cls.installer_py = (repo_root / "installer" / "install-foundry.py").read_text(encoding="utf-8")
        cls.smoke_py = (repo_root / "personal-os" / "personal-os-server" / "smoke_runner.py").read_text(encoding="utf-8")

    # ---------- datetime.utcnow deprecation fix ----------

    def test_installer_no_utcnow_usage(self):
        self.assertNotIn("datetime.utcnow()", self.installer_py,
                         msg="install-foundry.py must use datetime.now(timezone.utc) "
                             "instead of deprecated datetime.utcnow()")

    def test_installer_imports_timezone(self):
        self.assertIn("from datetime import datetime, timezone", self.installer_py,
                      msg="install-foundry.py must import timezone from datetime")

    def test_installer_uses_timezone_aware_datetime(self):
        self.assertIn("datetime.now(timezone.utc)", self.installer_py)
        occurrences = self.installer_py.count("datetime.now(timezone.utc)")
        self.assertGreaterEqual(occurrences, 3,
                                msg="expected at least 3 datetime.now(timezone.utc) "
                                    "call sites (backup-dir timestamp, config "
                                    "installed_at, workspace backup-dir)")

    # ---------- Windows cp1252 UnicodeEncodeError fix ----------

    def test_smoke_runner_reconfigures_stdout_utf8(self):
        self.assertIn("sys.stdout.reconfigure", self.smoke_py,
                      msg="smoke_runner.py must reconfigure stdout to UTF-8 "
                          "for Windows cp1252 console compatibility")
        self.assertIn('encoding="utf-8"', self.smoke_py)
        self.assertIn('errors="replace"', self.smoke_py,
                      msg="smoke_runner.py reconfigure must use errors=replace")

    def test_smoke_runner_reconfigure_guarded(self):
        idx = self.smoke_py.find("sys.stdout.reconfigure")
        self.assertGreater(idx, 0)
        surrounding = self.smoke_py[max(0, idx - 200):idx + 500]
        self.assertIn("try:", surrounding,
                      msg="reconfigure call must be in a try/except guard")
        self.assertTrue(
            "AttributeError" in surrounding or "OSError" in surrounding or "Exception" in surrounding,
            msg="reconfigure call must guard against AttributeError/OSError"
        )

    def test_installer_passes_utf8_env_to_smoke(self):
        self.assertIn('"PYTHONIOENCODING": "utf-8"', self.installer_py,
                      msg="install-foundry.py smoke launcher must set "
                          "PYTHONIOENCODING=utf-8 in subprocess env (v0.3.2)")


class TestAgentsCopilotDiscoveryPath(unittest.TestCase):
    """v0.3.3 — install_agents() copies personas to BOTH foundry-home and
    ~/.copilot/agents/ so user-level-only installs (workspace=n) still
    surface personas in VS Code Copilot Chat.

    Pre-v0.3.3 bug: installer only deployed to ${foundry_home}/agents/,
    which VS Code Copilot does NOT auto-discover. @kit and the other 5
    personas never appeared in Copilot Chat unless the user also opted
    into a workspace install (which deploys to <workspace>/.github/agents/).
    """

    @classmethod
    def setUpClass(cls):
        repo_root = Path(__file__).resolve().parents[2]
        cls.installer_py = (repo_root / "installer" / "install-foundry.py").read_text(encoding="utf-8")

    def test_install_agents_uses_both_destinations(self):
        # Both target paths must appear in install_agents.
        self.assertIn("foundry_home / \"agents\"", self.installer_py,
                      msg="install_agents must still deploy to ${foundry_home}/agents/ "
                          "(bookkeeping; personal-os-server reads from there)")
        self.assertIn("Path.home() / \".copilot\" / \"agents\"", self.installer_py,
                      msg="install_agents must ALSO deploy to ~/.copilot/agents/ "
                          "(MS-standard Copilot auto-discovery path)")

    def test_install_agents_deploys_to_copilot_path(self):
        # v0.5.1: install_agents() now routes through reconcile_and_deploy()
        # (the safe engine — deploy-before-delete, hash-verified, symlink-safe),
        # which REPLACED the v0.5.0 unconditional `shutil.copy2(agent_file,
        # copilot_dest)` that silently followed symlinks (design §3.B Critical
        # #2). We assert the GUARANTEE behaviorally (personas actually land in
        # ~/.copilot/agents/) rather than grepping for the removed unsafe call.
        ifm = _load_installer_module()
        with tempfile.TemporaryDirectory(prefix="foundry-copilot-deploy-") as td:
            fake_home = Path(td) / "home"
            fhome = fake_home / ".vs-code-foundry"
            (fake_home / ".copilot").mkdir(parents=True, exist_ok=True)
            with _patched_home(fake_home):
                ifm.install_agents(fhome, scope="global", workspace=None)
                copilot = fake_home / ".copilot" / "agents"
                deployed = {p.name for p in copilot.glob("*.agent.md")}
                self.assertEqual(
                    len(deployed), 10,
                    msg="install_agents must deploy all 10 personas to "
                        "~/.copilot/agents/ (MS Copilot auto-discovery)")
                self.assertIn("bob.agent.md", deployed)

    def test_install_agents_creates_copilot_dir(self):
        # ~/.copilot/agents/ may not exist; the engine must create it. Assert
        # behaviorally: starting from a home with NO .copilot/agents/, the dir
        # exists and is populated after install_agents().
        ifm = _load_installer_module()
        with tempfile.TemporaryDirectory(prefix="foundry-copilot-mkdir-") as td:
            fake_home = Path(td) / "home"
            fhome = fake_home / ".vs-code-foundry"
            with _patched_home(fake_home):
                self.assertFalse((fake_home / ".copilot" / "agents").exists())
                ifm.install_agents(fhome, scope="global", workspace=None)
                self.assertTrue(
                    (fake_home / ".copilot" / "agents").is_dir(),
                    msg="install_agents must create ~/.copilot/agents/")


def _import_foundry_env():
    """Import the foundry_env module from the server dir (sys.path insert)."""
    srv_dir = str(SERVER.parent)
    if srv_dir not in sys.path:
        sys.path.insert(0, srv_dir)
    import foundry_env  # noqa: E402
    return foundry_env


class TestFoundryEnv(unittest.TestCase):
    """v0.4 WP-1 — foundry_env scanner: tier matrix, schema, probes (C1, §6)."""

    @classmethod
    def setUpClass(cls):
        cls.fe = _import_foundry_env()

    def _tools(self, available):
        """Build a {name: entry} probe-result dict marking `available` present."""
        available = set(available)
        out = {}
        for name in self.fe.DEFAULT_PROBE_TARGETS:
            present = name in available
            out[name] = {
                "available": present,
                "path": (f"/usr/bin/{name}" if present else None),
                "version": ("1.0.0" if present else None),
            }
        return out

    # --- tier matrix -------------------------------------------------------
    def test_tier_two_external_clis(self):
        self.assertEqual(self.fe.compute_tier(self._tools({"codex", "gemini", "code"})), 2)

    def test_tier_two_single_external_cli(self):
        # A single external AI CLI is enough for Tier 2 (agy is gemini's successor).
        self.assertEqual(self.fe.compute_tier(self._tools({"agy"})), 2)
        self.assertEqual(self.fe.compute_tier(self._tools({"codex"})), 2)

    def test_tier_one_copilot_only(self):
        self.assertEqual(self.fe.compute_tier(self._tools({"copilot", "code"})), 1)

    def test_tier_zero_none(self):
        self.assertEqual(self.fe.compute_tier(self._tools({"code", "git"})), 0)
        self.assertEqual(self.fe.compute_tier(self._tools(set())), 0)

    # --- manifest schema ---------------------------------------------------
    def test_manifest_schema_keys(self):
        m = self.fe.build_manifest(self._tools({"copilot"}), source="installer")
        required = {
            "schema_version", "generated_at", "source", "foundry_version",
            "disclaimer", "tools", "capabilities", "tier", "tier_label",
        }
        self.assertTrue(required <= set(m.keys()), msg=f"missing keys: {required - set(m.keys())}")
        self.assertEqual(m["schema_version"], 1)
        self.assertEqual(m["source"], "installer")
        self.assertEqual(m["tier"], 1)
        for cap in ("external_ai_clis", "copilot_cli_dispatch", "native_subagents_assumed"):
            self.assertIn(cap, m["capabilities"])

    def test_manifest_iso8601_timestamp(self):
        from datetime import datetime
        m = self.fe.build_manifest(self._tools(set()))
        # Must parse as an ISO-8601 UTC stamp with a trailing Z.
        ts = m["generated_at"]
        self.assertTrue(ts.endswith("Z"), msg=f"timestamp not Z-terminated: {ts}")
        datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ")  # raises on malformed

    def test_default_safe_manifest_shape(self):
        d = self.fe.DEFAULT_SAFE_MANIFEST()
        self.assertEqual(d["tier"], 0)
        self.assertEqual(d["status"], "scanning")
        self.assertIs(d["safe_default"], True)
        self.assertEqual(d["schema_version"], 1)
        # Fresh dict each call — callers must not share state.
        self.assertIsNot(self.fe.DEFAULT_SAFE_MANIFEST(), d)

    def test_no_secrets_in_manifest(self):
        # R14: manifest is presence-only. Tool entries carry only the allowed
        # key set; no key anywhere is credential-like. (The disclaimer prose may
        # contain the word "auth" — that is intentional text, not a secret.)
        m = self.fe.build_manifest(self.fe.probe_all())
        allowed = {"available", "path", "version", "error", "bridge_enabled"}
        for name, entry in m["tools"].items():
            self.assertTrue(set(entry) <= allowed, msg=f"{name} has extra keys {set(entry) - allowed}")
        secret_keys = {"token", "secret", "api_key", "apikey", "password", "credential", "auth_token"}

        def walk(o):
            if isinstance(o, dict):
                for k, v in o.items():
                    self.assertNotIn(k.lower(), secret_keys, msg=f"secret-like key {k!r}")
                    walk(v)
            elif isinstance(o, list):
                for v in o:
                    walk(v)

        walk(m)

    # --- probes ------------------------------------------------------------
    def test_probe_missing_binary_no_raise(self):
        entry = self.fe.probe_binary("definitely-not-a-real-binary-xyz123")
        self.assertFalse(entry["available"])
        self.assertIsNone(entry["path"])
        self.assertIsNone(entry["version"])

    def test_probe_timeout_via_hanging_script(self):
        # A fake binary that hangs longer than the probe timeout must yield a
        # timeout entry, never block the scan.
        with tempfile.TemporaryDirectory() as d:
            script = Path(d) / "hangbin"
            script.write_text("#!/bin/sh\nsleep 10\n")
            script.chmod(0o755)
            entry = self.fe.probe_binary(str(script), timeout=1)
            self.assertFalse(entry["available"])
            self.assertEqual(entry.get("error"), "timeout")

    def test_probe_all_returns_every_target(self):
        result = self.fe.probe_all()
        self.assertEqual(set(result.keys()), set(self.fe.DEFAULT_PROBE_TARGETS))


class TestManifestIO(unittest.TestCase):
    """v0.4 WP-1 — atomic write, corrupt->quarantine, missing->safe (C1, §5/§6)."""

    @classmethod
    def setUpClass(cls):
        cls.fe = _import_foundry_env()

    def test_atomic_write_no_partial_file(self):
        # After a successful write the target exists and parses; no stray .tmp.
        with tempfile.TemporaryDirectory() as d:
            m = self.fe.build_manifest({}, source="installer")
            res = self.fe.write_manifest_atomic(m, d)
            self.assertTrue(res.get("persisted"))
            target = self.fe.manifest_path(d)
            self.assertTrue(target.is_file())
            json.loads(target.read_text())  # parses cleanly
            tmps = list(Path(d).glob(".capabilities.json.tmp.*"))
            self.assertEqual(tmps, [], msg=f"stray tmp files: {tmps}")

    def test_corrupt_manifest_quarantined_and_safe_default(self):
        with tempfile.TemporaryDirectory() as d:
            self.fe.manifest_path(d).write_text("{ this is not json")
            safe = self.fe.read_manifest(d)
            self.assertEqual(safe["tier"], 0)
            self.assertEqual(safe.get("status"), "scanning")
            quarantined = list(Path(d).glob("capabilities.json.corrupt-*"))
            self.assertEqual(len(quarantined), 1, msg="corrupt manifest must be quarantined")
            self.assertFalse(self.fe.manifest_path(d).exists(), msg="corrupt file moved aside")

    def test_bad_schema_version_quarantined(self):
        with tempfile.TemporaryDirectory() as d:
            self.fe.manifest_path(d).write_text(json.dumps({"schema_version": 99, "tier": 5}))
            safe = self.fe.read_manifest(d)
            self.assertEqual(safe["tier"], 0)
            self.assertEqual(len(list(Path(d).glob("capabilities.json.corrupt-*"))), 1)

    def test_missing_manifest_safe_default(self):
        with tempfile.TemporaryDirectory() as d:
            safe = self.fe.read_manifest(d)
            self.assertEqual(safe["tier"], 0)
            self.assertIs(safe["safe_default"], True)

    def test_write_read_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            tools = {n: {"available": n == "copilot", "path": None, "version": None}
                     for n in self.fe.DEFAULT_PROBE_TARGETS}
            m = self.fe.build_manifest(tools, source="manual-refresh")
            self.fe.write_manifest_atomic(m, d)
            back = self.fe.read_manifest(d)
            self.assertEqual(back["tier"], 1)
            self.assertEqual(back["source"], "manual-refresh")
            self.assertEqual(back["schema_version"], 1)

    @unittest.skipIf(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                     "unwritable-dir semantics differ on Windows / as root")
    def test_unwritable_dir_in_memory_persisted_false(self):
        # An unwritable foundry home must NOT raise: the manifest is kept
        # in-memory for the session with persisted: False (design §5 E4).
        with tempfile.TemporaryDirectory() as d:
            ro = Path(d) / "ro_home"
            ro.mkdir()
            ro.chmod(0o500)  # read+execute, no write
            try:
                m = self.fe.build_manifest({}, source="server-first-start")
                res = self.fe.write_manifest_atomic(m, ro)
                self.assertIs(res.get("persisted"), False)
                self.assertFalse(self.fe.manifest_path(ro).exists())
            finally:
                ro.chmod(0o700)  # restore so TemporaryDirectory cleanup works


def _import_refresh_capabilities():
    """Import the refresh_capabilities module from the server dir."""
    srv_dir = str(SERVER.parent)
    if srv_dir not in sys.path:
        sys.path.insert(0, srv_dir)
    import refresh_capabilities  # noqa: E402
    return refresh_capabilities


class TestRefreshCapabilities(unittest.TestCase):
    """v0.4 WP-3 — standalone manual refresh: atomic rewrite + tier delta (C3)."""

    @classmethod
    def setUpClass(cls):
        cls.rc = _import_refresh_capabilities()
        cls.fe = _import_foundry_env()

    def test_module_importable_with_guarded_main(self):
        self.assertTrue(callable(self.rc.main))
        self.assertTrue(callable(self.rc.refresh))

    def test_refresh_writes_manual_refresh_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            new = self.rc.refresh(Path(d))
            self.assertEqual(new["source"], "manual-refresh")
            self.assertEqual(new["schema_version"], 1)
            # Manifest was atomically persisted to disk.
            target = self.fe.manifest_path(d)
            self.assertTrue(target.is_file())
            self.assertEqual(json.loads(target.read_text())["source"], "manual-refresh")

    def test_refresh_prints_tier_delta(self):
        # The delta line is printed to stdout (always — even unchanged).
        import io
        import contextlib
        with tempfile.TemporaryDirectory() as d:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.rc.refresh(Path(d))
            out = buf.getvalue()
            self.assertIn("tier:", out)

    def test_print_delta_unchanged_says_no_changes(self):
        import io
        import contextlib
        # Identical old/new manifests → unchanged tier line + no-changes line.
        tools = {n: {"available": False, "path": None, "version": None}
                 for n in self.fe.DEFAULT_PROBE_TARGETS}
        m = self.fe.build_manifest(tools, source="installer")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.rc._print_delta(m, m)
        out = buf.getvalue()
        self.assertIn("unchanged", out)
        self.assertIn("no availability changes", out)

    def test_print_delta_reports_flip(self):
        import io
        import contextlib
        none_tools = {n: {"available": False, "path": None, "version": None}
                      for n in self.fe.DEFAULT_PROBE_TARGETS}
        codex_tools = dict(none_tools)
        codex_tools["codex"] = {"available": True, "path": "/usr/bin/codex", "version": "1.0"}
        old = self.fe.build_manifest(none_tools, source="installer")
        new = self.fe.build_manifest(codex_tools, source="manual-refresh")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.rc._print_delta(old, new)
        out = buf.getvalue()
        # Tier flips 0 -> 2 and codex flips to available.
        self.assertIn("-> 2", out)
        self.assertIn("codex", out)
        self.assertIn("now available", out)

    def test_main_returns_zero_with_explicit_home(self):
        import io
        import contextlib
        with tempfile.TemporaryDirectory() as d:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = self.rc.main(["--foundry-home", d])
            self.assertEqual(rc, 0)
            self.assertTrue(self.fe.manifest_path(d).is_file())


class TestInstallerCapabilities(unittest.TestCase):
    """v0.4 WP-4 — installer writes a valid manifest, deploys the scanner +
    refresh siblings, and --refresh-capabilities is surgical (C4, §6).

    Runs the installer as a SUBPROCESS under an isolated HOME + prefix (so the
    real ~/.vs-code-foundry / ~/.copilot are never touched) with sys.executable
    (Windows-portable). --no-personal-os + --skip-smoke keep the run fast.
    """

    def setUp(self):
        self.prefix = tempfile.mkdtemp(prefix="foundry-inst-prefix-")
        self.home = tempfile.mkdtemp(prefix="foundry-inst-home-")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.prefix, ignore_errors=True)
        shutil.rmtree(self.home, ignore_errors=True)

    def _run_installer(self, *extra):
        env = {**os.environ, "HOME": self.home,
               "USERPROFILE": self.home, "PYTHONIOENCODING": "utf-8"}
        return subprocess.run(
            [sys.executable, str(_INSTALLER_PATH),
             "--yes", "--prefix", self.prefix, *extra],
            capture_output=True, text=True, timeout=120, env=env,
        )

    def test_fresh_install_writes_valid_manifest(self):
        fe = _import_foundry_env()
        res = self._run_installer("--no-personal-os", "--skip-smoke")
        self.assertEqual(res.returncode, 0, msg=f"installer failed:\n{res.stderr}")
        manifest_path = fe.manifest_path(self.prefix)
        self.assertTrue(manifest_path.is_file(), msg="install must write capabilities.json")
        m = json.loads(manifest_path.read_text())
        self.assertEqual(m["schema_version"], 1)
        self.assertEqual(m["source"], "installer")
        self.assertIn("tier", m)
        # Banner printed at install end.
        self.assertIn("Capability tier", res.stdout)

    def test_both_sibling_files_deployed_to_server_dir(self):
        res = self._run_installer("--no-personal-os", "--skip-smoke")
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        server_dir = Path(self.prefix) / "server"
        # v0.5: roster.py joins the sibling set — the deployed server imports it
        # for the perspective_policy key, so a missing roster.py breaks startup.
        for fname in ("foundry_server.py", "foundry_env.py",
                      "refresh_capabilities.py", "roster.py"):
            self.assertTrue((server_dir / fname).is_file(),
                            msg=f"{fname} must be deployed beside the server")

    def test_deployed_server_imports_roster(self):
        # The deployed copy must actually import (roster.py present + importable
        # from <prefix>/server/). Guards the v0.5 install_server deploy-list fix.
        res = self._run_installer("--no-personal-os", "--skip-smoke")
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        server_dir = Path(self.prefix) / "server"
        probe = subprocess.run(
            [sys.executable, "-c",
             "import sys; sys.path.insert(0, sys.argv[1]); "
             "import foundry_server, roster; "
             "print(foundry_server.VERSION, roster.ROSTER_SCHEMA_VERSION)",
             str(server_dir)],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(probe.returncode, 0,
                         msg=f"deployed server must import roster:\n{probe.stderr}")
        self.assertIn("0.5.1", probe.stdout)

    def test_refresh_capabilities_is_surgical(self):
        # Pre-seed sentinel server + config; --refresh-capabilities must NOT
        # touch them (only the manifest is rewritten).
        server_dir = Path(self.prefix) / "server"
        server_dir.mkdir(parents=True, exist_ok=True)
        sentinel = server_dir / "foundry_server.py"
        sentinel.write_text("SENTINEL-DO-NOT-TOUCH")
        cfg = Path(self.prefix) / "config.json"
        cfg.write_text('{"version": "sentinel"}')

        res = self._run_installer("--refresh-capabilities")
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        # Manifest written.
        fe = _import_foundry_env()
        self.assertTrue(fe.manifest_path(self.prefix).is_file())
        # Sentinels untouched.
        self.assertEqual(sentinel.read_text(), "SENTINEL-DO-NOT-TOUCH")
        self.assertEqual(json.loads(cfg.read_text())["version"], "sentinel")
        # No agents dir created (surgical: no install steps ran).
        self.assertFalse((Path(self.prefix) / "agents").exists(),
                         msg="--refresh-capabilities must not run the agents install step")


# ---------------------------------------------------------------------------
# v0.4 WP-7 — Layer-2 static persona tripwires (design §6).
#
# Stdlib-only text gates over the 8 repo persona files. These are the fork's
# first enforcement floor beyond prose: they encode the §6 mechanical
# predicates so persona drift (an ungated CLI ref, a missing floor heading, a
# worker that becomes user-invocable) fails the suite instead of shipping.
#
# Path anchor: _REPO_ROOT (foundry-server/ -> repo root) / "agents".
# ---------------------------------------------------------------------------

_AGENTS_DIR = _REPO_ROOT / "agents"

# The four coordinator personas that fan out multi-model work and therefore
# carry the capability-routing + Tier-0 floor sections (design §3 C5).
_CASCADE_PERSONAS = ("foundry", "forge", "bob", "alf")

# The Tier-0 stance worker personas (design §3 C4/C6). v0.5 adds proposer +
# steelman; challenger + analyst are re-cast model-agnostic.
_WORKER_PERSONAS = ("challenger", "analyst", "proposer", "steelman")

# All ten personas the installer globs (6 coordinators + 4 workers, post-v0.5).
_ALL_PERSONAS = (
    "foundry", "forge", "bob", "alf", "pa", "kit",
    "challenger", "analyst", "proposer", "steelman",
)

_ROUTING_HEADING = "## Capability routing"
_FLOOR_HEADING = "## Capability floor (Tier 0)"
_PERSPECTIVE_HEADING = "## Perspective dispatch"  # v0.5 WP-6 / WP-7 marker
# Single mechanical predicate for tripwire #3: any body line that references a
# foundry CLI delegate must either live inside the gated routing zone or carry
# this literal escape token.
_GATED_ESCAPE = "when available"
_CLI_REF = re.compile(r"foundry_(?:codex|gemini)")

# Map a model display-name to its VENDOR FAMILY (NOT the (copilot) catalog tag).
# A worker must span >= 2 distinct families so its fallback array is genuinely
# cross-vendor (the Codex C3 fix), even though every pin is (copilot)-sourced.
_VENDOR_FAMILY_MARKERS = (
    ("anthropic", ("claude",)),
    ("openai", ("gpt", "o1", "o3", "o4")),
    ("google", ("gemini",)),
)


def _vendor_family(model_name):
    """Return the vendor family of a model display-name, or None if unknown.

    Derived from the model NAME (Claude->anthropic, GPT->openai,
    Gemini->google) — deliberately NOT from the parenthesised '(copilot)'
    catalog source, which is the SAME for every Tier-0 pin and therefore carries
    no diversity signal.
    """
    low = model_name.lower()
    for family, markers in _VENDOR_FAMILY_MARKERS:
        if any(m in low for m in markers):
            return family
    return None


def _read_persona(name):
    """Return the full text of agents/<name>.agent.md (anchored on the test file)."""
    path = _AGENTS_DIR / f"{name}.agent.md"
    return path.read_text(encoding="utf-8")


def _split_frontmatter(text):
    """Return (frontmatter_text, body_text) for a persona file.

    Frontmatter is the block between the first two '---' delimiter lines.
    Stdlib-only: we deliberately do NOT parse YAML (documented in §6 #6) — we
    do minimal line/substring checks instead. Returns ('', text) when no
    well-formed delimiter pair is present so callers can assert the failure.
    """
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return "", text
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            fm = "\n".join(lines[1:i])
            body = "\n".join(lines[i + 1:])
            return fm, body
    return "", text


def _gated_zone_lines(body):
    """Return the set of body lines inside the capability-routing gated zone.

    The gated zone is every line from the '## Capability routing' heading up to
    (exclusive) the next line beginning with '## ' (design §6 tripwire #3).
    """
    lines = body.splitlines()
    zone = []
    in_zone = False
    for line in lines:
        if line.startswith(_ROUTING_HEADING):
            in_zone = True
            zone.append(line)
            continue
        if in_zone:
            if line.startswith("## "):
                break
            zone.append(line)
    return zone


class TestPersonaTripwires(unittest.TestCase):
    """v0.4 WP-7 — Layer-2 static persona tripwires (design §6, gates 1-6).

    Encodes the EXACT §6 mechanical predicates against the 8 repo persona
    files. No YAML parser (stdlib-only constraint); minimal frontmatter parse
    is documented as a known limitation in the design.
    """

    # (1) — each cascade coordinator lists the 'agent' tool (the Tier-0
    # native-subagent path is otherwise unreachable; design §0 finding 2).
    def test_cascade_personas_list_agent_tool(self):
        for name in _CASCADE_PERSONAS:
            with self.subTest(persona=name):
                fm, _ = _split_frontmatter(_read_persona(name))
                tool_lines = {ln.strip().lstrip("-").strip().strip("'\"")
                              for ln in fm.splitlines()}
                self.assertIn(
                    "agent", tool_lines,
                    msg=f"{name}: frontmatter tools: must list 'agent' "
                        "(Tier-0 runSubagent floor is otherwise unreachable)",
                )

    # (2) — both marker headings present verbatim in each cascade coordinator.
    def test_cascade_personas_have_both_floor_headings(self):
        for name in _CASCADE_PERSONAS:
            with self.subTest(persona=name):
                text = _read_persona(name)
                self.assertIn(
                    _ROUTING_HEADING, text,
                    msg=f"{name}: missing verbatim heading '{_ROUTING_HEADING}'",
                )
                self.assertIn(
                    _FLOOR_HEADING, text,
                    msg=f"{name}: missing verbatim heading '{_FLOOR_HEADING}'",
                )

    # (3) — THE §6 predicate: no ungated foundry_codex/foundry_gemini refs.
    # Every BODY line matching foundry_(codex|gemini) must either fall inside
    # the gated routing zone OR contain the literal token 'when available'.
    # Frontmatter tools: entries (foundry/*) are exempt.
    def test_no_ungated_cli_references(self):
        for name in _CASCADE_PERSONAS:
            with self.subTest(persona=name):
                _, body = _split_frontmatter(_read_persona(name))
                gated = set(_gated_zone_lines(body))
                for line in body.splitlines():
                    if not _CLI_REF.search(line):
                        continue
                    inside_zone = line in gated
                    has_escape = _GATED_ESCAPE in line
                    self.assertTrue(
                        inside_zone or has_escape,
                        msg=(f"{name}: ungated CLI reference outside the "
                             f"'{_ROUTING_HEADING}' zone and missing the "
                             f"literal escape '{_GATED_ESCAPE}':\n  {line}"),
                    )

    # (4) — floor model pins in the floor zone are '(copilot)'-qualified.
    # The worker personas pin the Copilot-catalog models the floor fans out to;
    # every entry of their model: arrays must carry the '(copilot)' suffix.
    def test_floor_pins_are_copilot_qualified(self):
        for name in _WORKER_PERSONAS:
            with self.subTest(persona=name):
                fm, _ = _split_frontmatter(_read_persona(name))
                pins = self._model_pins(fm)
                self.assertTrue(pins, msg=f"{name}: model: array must be non-empty")
                for pin in pins:
                    self.assertIn(
                        "(copilot)", pin,
                        msg=(f"{name}: floor model pin '{pin}' is not "
                             "'(copilot)'-qualified (cross-model challenge on "
                             "Tier 0 depends on Copilot-catalog pins)"),
                    )

    # (5) — workers are user-invocable: false AND have non-empty, fully
    # '(copilot)'-qualified model arrays (subagent-only Tier-0 lanes).
    def test_workers_subagent_only_with_copilot_models(self):
        for name in _WORKER_PERSONAS:
            with self.subTest(persona=name):
                fm, _ = _split_frontmatter(_read_persona(name))
                self.assertIn(
                    "user-invocable: false", fm,
                    msg=f"{name}: worker must declare 'user-invocable: false' "
                        "(dropdown-hidden, subagent-only)",
                )
                pins = self._model_pins(fm)
                self.assertTrue(
                    pins, msg=f"{name}: worker must declare a non-empty model: array")
                for pin in pins:
                    self.assertIn("(copilot)", pin, msg=f"{name}: '{pin}' not copilot-qualified")

    # (6) — minimal frontmatter parse for ALL 8 personas: well-formed '---'
    # delimiter pair and a 'name:' key present. (Stdlib-only; full YAML
    # validation is impossible without a parser dep — documented in §6 #6.)
    def test_all_personas_minimal_frontmatter(self):
        for name in _ALL_PERSONAS:
            with self.subTest(persona=name):
                text = _read_persona(name)
                self.assertTrue(
                    text.startswith("---"),
                    msg=f"{name}: file must open with a '---' frontmatter delimiter",
                )
                fm, body = _split_frontmatter(text)
                self.assertTrue(
                    fm, msg=f"{name}: frontmatter delimiter pair '---' is malformed")
                self.assertTrue(
                    body.strip(), msg=f"{name}: body after frontmatter is empty")
                fm_keys = [ln.split(":", 1)[0].strip()
                           for ln in fm.splitlines() if ":" in ln and not ln.startswith(" ")]
                self.assertIn(
                    "name", fm_keys,
                    msg=f"{name}: frontmatter must declare a top-level 'name:' key")

    # ------------------------------------------------------------------
    # v0.5 WP-7 — Layer-2 extension (design §6, gates a-e). Five new static
    # gates over the WP-3 (workers) + WP-6 (coordinators) output.
    # ------------------------------------------------------------------

    # (a) — every worker spans >= 2 DISTINCT vendor families AND is
    # user-invocable:false (the Codex C3 cross-vendor fallback, not a lock).
    def test_workers_span_two_vendors_and_subagent_only(self):
        for name in _WORKER_PERSONAS:
            with self.subTest(persona=name):
                fm, _ = _split_frontmatter(_read_persona(name))
                self.assertIn(
                    "user-invocable: false", fm,
                    msg=f"{name}: worker must be 'user-invocable: false'")
                pins = self._model_pins(fm)
                self.assertTrue(pins, msg=f"{name}: model: array must be non-empty")
                families = {f for f in (_vendor_family(p) for p in pins) if f}
                self.assertGreaterEqual(
                    len(families), 2,
                    msg=(f"{name}: model fallback array must span >= 2 distinct "
                         f"vendor FAMILIES (got {families} from {pins}); a "
                         "vendor-locked array would route an over-tier request "
                         "straight to the master = silent self-review (Codex C3)"))

    # (b) — each coordinator has the '## Perspective dispatch' marker AND
    # forwards model= into a runSubagent call (NOT a hardcoded single model).
    def test_coordinators_have_perspective_dispatch_with_model_forward(self):
        for name in _CASCADE_PERSONAS:
            with self.subTest(persona=name):
                body = _read_persona(name)
                self.assertIn(
                    _PERSPECTIVE_HEADING, body,
                    msg=f"{name}: missing the '{_PERSPECTIVE_HEADING}' section")
                # The dispatch line must forward a model FROM the plan into
                # runSubagent — a literal 'model: p.model' (the plan tuple's
                # model), never a hardcoded single model string.
                zone = self._perspective_zone(body)
                zone_text = "\n".join(zone)
                self.assertIn(
                    "runSubagent", zone_text,
                    msg=f"{name}: perspective dispatch must call runSubagent")
                self.assertIn(
                    "model: p.model", zone_text,
                    msg=(f"{name}: perspective dispatch must FORWARD model= from "
                         "the plan tuple ('model: p.model'), not hardcode one "
                         "model"))
                # And it must READ the perspective_policy sibling.
                self.assertIn(
                    "perspective_policy", zone_text,
                    msg=f"{name}: perspective dispatch must read perspective_policy")

    # (c) — each coordinator cites the fan-out caps token (cost control).
    def test_coordinators_cite_fanout_caps(self):
        for name in _CASCADE_PERSONAS:
            with self.subTest(persona=name):
                zone = "\n".join(self._perspective_zone(_read_persona(name)))
                self.assertIn(
                    "max_parallel", zone,
                    msg=(f"{name}: perspective dispatch must cite the fan-out cap "
                         "'max_parallel' (the only cost control the platform "
                         "offers)"))

    # (d) — each worker body carries the served_by= trailer instruction.
    def test_workers_carry_served_by_trailer(self):
        for name in _WORKER_PERSONAS:
            with self.subTest(persona=name):
                body = _read_persona(name)
                self.assertIn(
                    "served_by=", body,
                    msg=(f"{name}: worker body must instruct the served_by= "
                         "trailer (the coordinator records what answered)"))

    # (e) — NO stale '4.7' anywhere under agents/ (forge:109 fix + guard).
    def test_no_stale_4_7_anywhere_in_agents(self):
        for path in sorted(_AGENTS_DIR.glob("*.agent.md")):
            with self.subTest(persona=path.name):
                text = path.read_text(encoding="utf-8")
                self.assertNotIn(
                    "4.7", text,
                    msg=(f"{path.name}: stale '4.7' model reference found — the "
                         "ceiling master is Opus 4.8 (v0.5)"))

    @staticmethod
    def _perspective_zone(body):
        """Return the lines of the '## Perspective dispatch' section.

        From the heading up to (exclusive) the next '## ' heading. Empty list if
        the section is absent. Mirrors _gated_zone_lines for the new section.
        """
        lines = body.splitlines()
        zone = []
        in_zone = False
        for line in lines:
            if line.startswith(_PERSPECTIVE_HEADING):
                in_zone = True
                zone.append(line)
                continue
            if in_zone:
                if line.startswith("## "):
                    break
                zone.append(line)
        return zone

    @staticmethod
    def _model_pins(frontmatter):
        """Extract the model: array entries from a persona frontmatter block.

        Recognizes the block form:
            model:
              - 'Foo (copilot)'
              - 'Bar (copilot)'
        Stdlib-only line scan (no YAML). Returns a list of stripped pin strings.
        """
        pins = []
        lines = frontmatter.splitlines()
        in_model = False
        for line in lines:
            stripped = line.strip()
            if stripped == "model:":
                in_model = True
                continue
            if in_model:
                # End of the model block: a new top-level key (no leading space).
                if line and not line.startswith((" ", "\t", "-")):
                    break
                if stripped.startswith("-"):
                    pins.append(stripped.lstrip("-").strip().strip("'\""))
        return pins


# ===========================================================================
# v0.5.1 WP-6 — TestAgentReconcile (design §6). ~14 destructive-path tests for
# the safe agent_reconcile engine. The installer DELETES files, so these prove
# it NEVER deletes a non-foundry / user-modified file and NEVER touches
# ~/.claude/. Isolated HOME + prefix; Windows-skipIf where the assertion is
# POSIX-symlink-specific. The source persona set is the REAL repo agents/.
# ===========================================================================

_HISTORICAL_REV = "2dc8d5b"  # v0.5.0 (pre-sentinel) — known-good historical bytes.


def _git_show_bytes(rev, persona):
    """Raw bytes of agents/<persona>.agent.md at <rev> (None if absent)."""
    repo = Path(__file__).resolve().parents[2]
    probe = subprocess.run(
        ["git", "-C", str(repo), "cat-file", "-e", f"{rev}:agents/{persona}.agent.md"],
        capture_output=True)
    if probe.returncode != 0:
        return None
    out = subprocess.run(
        ["git", "-C", str(repo), "show", f"{rev}:agents/{persona}.agent.md"],
        capture_output=True)
    return out.stdout if out.returncode == 0 else None


class TestAgentReconcile(unittest.TestCase):
    """Destructive-path safety tests for install-foundry.py's agent_reconcile."""

    @classmethod
    def setUpClass(cls):
        cls.ifm = _load_installer_module()

    def setUp(self):
        self._td = tempfile.TemporaryDirectory(prefix="foundry-reconcile-")
        self.root = Path(self._td.name)
        self.home = self.root / "home"
        self.fhome = self.home / ".vs-code-foundry"
        self.copilot = self.home / ".copilot" / "agents"
        self.bookkeeping = self.fhome / "agents"
        self.ws = self.root / "ws"
        self.wsagents = self.ws / ".github" / "agents"
        for d in (self.copilot, self.bookkeeping, self.wsagents):
            d.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        self._td.cleanup()

    # -- helpers ---------------------------------------------------------
    def _reconcile(self, scope="global", workspace=None):
        with _patched_home(self.home):
            return self.ifm.reconcile_and_deploy(self.fhome, scope, workspace)

    def _source_bytes(self, persona):
        repo = Path(__file__).resolve().parents[2]
        return (repo / "agents" / f"{persona}.agent.md").read_bytes()

    # === (1) unmanaged hand-written file survives =======================
    def test_unmanaged_handwritten_file_survives(self):
        # A user's OWN bob.agent.md (not foundry bytes, no sentinel) in the
        # global root must survive install + reconcile (backed up, not deleted).
        user_bytes = b"# my own bob persona\nkeep me intact\n"
        (self.copilot / "bob.agent.md").write_bytes(user_bytes)
        self._reconcile("global", self.ws)
        # bob is canonical → safe_write redeploys it, but the engine BACKED UP
        # the user file first (no silent clobber); the backup proves it survived.
        backups = list((self.fhome / ".foundry-backup").rglob("bob.agent.md"))
        self.assertTrue(backups, "user's bob must be backed up before overwrite")
        self.assertIn(user_bytes, [b.read_bytes() for b in backups],
                      "the EXACT user bytes must be preserved in a backup")

    # === (2) sentinel-bearing but edited (hash mismatch) preserved ======
    def test_edited_hash_mismatch_preserved(self):
        # safe_delete_candidate must PRESERVE a file that has the sentinel + a
        # manifest entry but whose CURRENT bytes != recorded sha256 (§3.A #6).
        ws_file = self.wsagents / "bob.agent.md"
        good = self._source_bytes("bob")  # sentinel-bearing v0.5.1
        ws_file.write_bytes(good)
        recorded = self.ifm._sha256_bytes(good)
        # Now edit it AFTER recording the original hash.
        ws_file.write_bytes(good + b"\n<!-- user edit, changes the hash -->\n")
        entry = {"root_kind": "workspace", "basename": "bob.agent.md",
                 "persona": "bob", "sha256": recorded,
                 "workspace_path": os.path.normcase(str(self.ws.resolve()))}
        ts = "20260608T000000Z"
        decision, reason = self.ifm.safe_delete_candidate(
            ws_file, entry, self.wsagents, self.fhome, self.ws, ts)
        self.assertEqual(decision, "PRESERVE", f"edited file must be preserved: {reason}")
        self.assertTrue(ws_file.exists(), "edited file must NOT be deleted")
        self.assertIn("hash mismatch", reason)

    # === (3) exact historical-hash duplicate is adopted + cleaned =======
    def test_historical_hash_duplicate_cleaned(self):
        # The real-world fix: a pre-sentinel v0.5.0 bob in the workspace (no
        # manifest yet) is cleaned on first run via KNOWN_PERSONA_HASHES (§3.C).
        v050 = _git_show_bytes(_HISTORICAL_REV, "bob")
        self.assertIsNotNone(v050, "could not load historical bob bytes")
        (self.wsagents / "bob.agent.md").write_bytes(v050)
        summary = self._reconcile("global", self.ws)
        self.assertFalse((self.wsagents / "bob.agent.md").exists(),
                         "historical-hash workspace dup must be cleaned")
        self.assertGreaterEqual(summary["cleaned"], 1)

    # === (4) forged manifest root / path-traversal basename rejected ====
    def test_path_traversal_basename_rejected(self):
        # A manifest entry whose basename tries to escape the managed root must
        # be rejected (recompute + containment), with NO deletion.
        outside = self.root / "OUTSIDE-SECRET.txt"
        outside.write_text("do not delete me")
        entry = {"root_kind": "workspace", "basename": "../../OUTSIDE-SECRET.txt",
                 "persona": "bob", "sha256": "0" * 64,
                 "workspace_path": os.path.normcase(str(self.ws.resolve()))}
        ts = "20260608T000000Z"
        decision, reason = self.ifm.safe_delete_candidate(
            self.wsagents / "../../OUTSIDE-SECRET.txt", entry, self.wsagents,
            self.fhome, self.ws, ts)
        self.assertEqual(decision, "PRESERVE", f"traversal must be rejected: {reason}")
        self.assertTrue(outside.exists(), "file outside the managed root must survive")

    def test_forged_basename_unknown_persona_rejected(self):
        # A manifest entry naming a non-persona basename is never a candidate.
        victim = self.copilot / "important.txt"
        victim.write_text("user data")
        entry = {"root_kind": "global", "basename": "important.txt",
                 "persona": "bob", "sha256": "0" * 64}
        ts = "20260608T000000Z"
        decision, reason = self.ifm.safe_delete_candidate(
            self.copilot / "important.txt", entry, self.copilot,
            self.fhome, None, ts)
        self.assertEqual(decision, "PRESERVE")
        self.assertTrue(victim.exists())

    # === (5) file symlink + directory-symlink root never followed =======
    @unittest.skipIf(os.name == "nt", "POSIX symlink semantics (Windows reparse covered separately)")
    def test_file_symlink_never_deleted(self):
        # A symlink at a managed dest must never be deleted (§3.A #3).
        target = self.root / "real-target.md"
        target.write_text("real content")
        link = self.copilot / "bob.agent.md"
        link.symlink_to(target)
        entry = {"root_kind": "global", "basename": "bob.agent.md",
                 "persona": "bob", "sha256": "0" * 64}
        ts = "20260608T000000Z"
        decision, reason = self.ifm.safe_delete_candidate(
            link, entry, self.copilot, self.fhome, None, ts)
        self.assertEqual(decision, "PRESERVE", f"symlink must be preserved: {reason}")
        self.assertTrue(link.is_symlink(), "symlink must remain")
        self.assertTrue(target.exists(), "symlink target must be untouched")

    @unittest.skipIf(os.name == "nt", "POSIX symlink semantics")
    def test_directory_symlink_root_never_followed(self):
        # If the managed ROOT is itself a symlink, no deletions occur (§3.A #2).
        real_root = self.root / "real-agents"
        real_root.mkdir()
        good = self._source_bytes("bob")
        (real_root / "bob.agent.md").write_bytes(good)
        sym_root = self.root / "sym-agents"
        sym_root.symlink_to(real_root, target_is_directory=True)
        entry = {"root_kind": "global", "basename": "bob.agent.md",
                 "persona": "bob", "sha256": self.ifm._sha256_bytes(good)}
        ts = "20260608T000000Z"
        decision, reason = self.ifm.safe_delete_candidate(
            sym_root / "bob.agent.md", entry, sym_root, self.fhome, None, ts)
        self.assertEqual(decision, "PRESERVE", f"symlink root must block delete: {reason}")
        self.assertTrue((real_root / "bob.agent.md").exists())

    @unittest.skipIf(os.name == "nt", "POSIX symlink semantics")
    def test_safe_write_never_writes_through_symlink(self):
        # safe_write must not write THROUGH a symlink to clobber its target.
        target = self.root / "precious.md"
        target.write_text("PRECIOUS — must not be overwritten through the link")
        link = self.copilot / "bob.agent.md"
        link.symlink_to(target)
        src = Path(__file__).resolve().parents[2] / "agents" / "bob.agent.md"
        ts = "20260608T000000Z"
        with _patched_home(self.home):
            self.ifm.safe_write(src, link, "global", self.fhome, None, ts)
        self.assertEqual(target.read_text(),
                         "PRECIOUS — must not be overwritten through the link",
                         "safe_write must NOT write through the symlink to its target")
        self.assertFalse(link.is_symlink(),
                         "the symlink should have been replaced by a regular file")

    # === (6) corrupt manifest → zero deletions + quarantine =============
    # (design §3.5 / test 8): read_manifest is now TRI-STATE — MISSING(None),
    # VALID(dict), INVALID(MANIFEST_INVALID sentinel). A corrupt manifest reads
    # as INVALID (NOT None), is quarantined, and drives ZERO deletions including
    # the hash-only first-run migration path (which only runs on MISSING).
    def test_corrupt_manifest_zero_deletions_and_quarantine(self):
        # A truncated/corrupt manifest must read INVALID + quarantine.
        v050 = _git_show_bytes(_HISTORICAL_REV, "bob")
        (self.wsagents / "bob.agent.md").write_bytes(v050)  # a cleanable dup
        mpath = self.fhome / "installed-agents.json"
        mpath.write_text('{"schema_version": 1, "entries": [trunc')  # invalid JSON
        with _patched_home(self.home):
            result = self.ifm.read_manifest(self.fhome)
        self.assertIs(result, self.ifm.MANIFEST_INVALID,
                      "corrupt manifest must read as the INVALID sentinel "
                      "(NOT None — the §3.5 split)")
        quarantined = list(self.fhome.glob("installed-agents.json.corrupt-*"))
        self.assertTrue(quarantined, "corrupt manifest must be quarantined")
        # An UNKNOWN file must survive a run driven off the corrupt manifest.
        (self.copilot / "mystery.agent.md").write_text("unknown\n")  # not a persona
        self._reconcile("global", self.ws)
        self.assertTrue((self.copilot / "mystery.agent.md").exists())

    def test_corrupt_manifest_suppresses_first_run_migration(self):
        # §3.5 latent-bug fix (test 8, the decisive assertion): a corrupt
        # manifest must NOT re-enable the hash-only first-run migration. A
        # SEEDED known-hash workspace dup (which a MISSING manifest WOULD have
        # cleaned via KNOWN_PERSONA_HASHES) must SURVIVE the corrupt-manifest run
        # — proving the corrupt manifest drove ZERO deletions, not first-run.
        v050 = _git_show_bytes(_HISTORICAL_REV, "bob")
        self.assertIsNotNone(v050)
        (self.wsagents / "bob.agent.md").write_bytes(v050)
        mpath = self.fhome / "installed-agents.json"
        mpath.write_text("not json at all {{{")  # INVALID
        summary = self._reconcile("global", self.ws)
        self.assertTrue((self.wsagents / "bob.agent.md").exists(),
                        "INVALID manifest must suppress first-run migration "
                        "(the seeded known-hash dup must survive)")
        self.assertEqual(summary["cleaned"], 0,
                         "zero deletions on an INVALID manifest")

    def test_missing_manifest_is_None_not_invalid(self):
        # Contrast partner: a genuinely MISSING manifest reads as None (NOT the
        # INVALID sentinel), so first-run migration legitimately runs.
        with _patched_home(self.home):
            result = self.ifm.read_manifest(self.fhome)
        self.assertIsNone(result, "missing manifest must read as None (MISSING)")
        self.assertIsNot(result, self.ifm.MANIFEST_INVALID)

    def test_unknown_schema_manifest_invalid(self):
        mpath = self.fhome / "installed-agents.json"
        mpath.write_text('{"schema_version": 999, "entries": []}')
        with _patched_home(self.home):
            result = self.ifm.read_manifest(self.fhome)
        self.assertIs(result, self.ifm.MANIFEST_INVALID)
        self.assertTrue(list(self.fhome.glob("installed-agents.json.corrupt-*")))

    # === (7) case-only filename collision preserved =====================
    @unittest.skipIf(os.name == "nt", "case-insensitive FS: variant IS the same file on Windows")
    def test_case_only_collision_preserved_posix(self):
        # On POSIX, 'Bob.Agent.MD' is a DISTINCT file from the recorded
        # 'bob.agent.md'. It is an unmanaged case variant → must be preserved
        # (it is not the recorded entry; persona_name match is case-folded but
        # the on-disk variant carries neither the sentinel nor the recorded hash).
        variant = self.copilot / "Bob.Agent.MD"
        variant.write_text("# unmanaged case variant\n")
        entry = {"root_kind": "global", "basename": "Bob.Agent.MD",
                 "persona": "bob", "sha256": "0" * 64}
        ts = "20260608T000000Z"
        decision, reason = self.ifm.safe_delete_candidate(
            variant, entry, self.copilot, self.fhome, None, ts)
        self.assertEqual(decision, "PRESERVE",
                         f"unmanaged case variant must be preserved: {reason}")
        self.assertTrue(variant.exists())

    # === (8) locked/undeletable file → dedup incomplete =================
    def test_unlink_failure_reports_dedup_incomplete(self):
        # Simulate an unlink failure (lock/OneDrive/UNC) by monkeypatching
        # Path.unlink to raise. The entry must be KEPT + "cleanup_failed".
        good = self._source_bytes("bob")
        ws_file = self.wsagents / "bob.agent.md"
        ws_file.write_bytes(good)
        entry = {"root_kind": "workspace", "basename": "bob.agent.md",
                 "persona": "bob", "sha256": self.ifm._sha256_bytes(good),
                 "workspace_path": os.path.normcase(str(self.ws.resolve()))}
        ts = "20260608T000000Z"
        orig_unlink = pathlib.Path.unlink

        def boom(self, *a, **k):
            raise OSError("simulated lock (file in use)")

        pathlib.Path.unlink = boom
        try:
            decision, reason = self.ifm.safe_delete_candidate(
                ws_file, entry, self.wsagents, self.fhome, self.ws, ts)
        finally:
            pathlib.Path.unlink = orig_unlink
        self.assertEqual(decision, "cleanup_failed",
                         f"locked file must report cleanup_failed: {reason}")
        self.assertTrue(ws_file.exists(), "locked file must remain on disk")
        self.assertIn("dedup incomplete", reason)

    # === (9) workspace scope never auto-deletes global ==================
    def test_workspace_scope_does_not_delete_global(self):
        # Seed global with the real personas, then run WORKSPACE scope. Global
        # must remain fully intact (Codex Critical #4 / §E10).
        self._reconcile("global", None)  # populate global canonically.
        before = sorted(p.name for p in self.copilot.glob("*.agent.md"))
        self.assertEqual(len(before), 10)
        self._reconcile("workspace", self.ws)
        after = sorted(p.name for p in self.copilot.glob("*.agent.md"))
        self.assertEqual(before, after, "workspace scope must NOT delete global")
        # And the workspace now has the deployed set.
        self.assertEqual(len(list(self.wsagents.glob("*.agent.md"))), 10)

    def test_global_scope_preserves_user_workspace_persona(self):
        # A user's OWN forge.agent.md committed in the workspace must NOT be
        # deleted by a global-scope reconcile (hash unknown → preserve).
        (self.wsagents / "forge.agent.md").write_text("# my committed forge\n")
        self._reconcile("global", self.ws)
        self.assertTrue((self.wsagents / "forge.agent.md").exists(),
                        "user-committed workspace persona must survive global scope")
        self.assertEqual((self.wsagents / "forge.agent.md").read_text(),
                         "# my committed forge\n")

    # === (10) deploy-before-delete: crash leaves dups, not missing ======
    def test_deploy_before_delete_crash_leaves_duplicates(self):
        # Force a crash AFTER deploy but BEFORE the delete phase by making BOTH
        # delete helpers raise (first-run uses migrate_candidate; the
        # manifest-present path uses safe_delete_candidate — patch both so the
        # invariant holds regardless of which delete path the scenario hits).
        # The canonical personas must already be deployed (duplicates remain),
        # never missing.
        v050 = _git_show_bytes(_HISTORICAL_REV, "bob")
        (self.wsagents / "bob.agent.md").write_bytes(v050)  # a dup to be cleaned
        orig_del = self.ifm.safe_delete_candidate
        orig_mig = self.ifm.migrate_candidate

        def crash(*a, **k):
            raise RuntimeError("simulated crash before delete")

        self.ifm.safe_delete_candidate = crash
        self.ifm.migrate_candidate = crash
        try:
            with self.assertRaises(RuntimeError):
                self._reconcile("global", self.ws)
        finally:
            self.ifm.safe_delete_candidate = orig_del
            self.ifm.migrate_candidate = orig_mig
        # Canonical global set is fully deployed (no MISSING personas).
        self.assertEqual(len(list(self.copilot.glob("*.agent.md"))), 10,
                         "deploy must complete before any delete (no missing personas)")
        # The workspace dup still exists (delete never ran) — duplicates, not loss.
        self.assertTrue((self.wsagents / "bob.agent.md").exists(),
                        "crash before delete must leave the duplicate, not remove it")

    # === (11) ~/.claude/agents/bob.md never opened/written ==============
    def test_claude_collision_metadata_only_no_read_no_write(self):
        # Seed ~/.claude/agents/bob.md with sentinel content; the warning path
        # must NEVER open it for read, write, or inject the foundry sentinel.
        claude_agents = self.home / ".claude" / "agents"
        claude_agents.mkdir(parents=True, exist_ok=True)
        claude_bob = claude_agents / "bob.md"
        original = "# Claude Code's own bob — DO NOT TOUCH\n"
        claude_bob.write_text(original)
        claude_mtime_before = claude_bob.stat().st_mtime_ns
        # Guard: fail loudly if anything opens this path for writing.
        real_open = open

        opened_for_write = {"hit": False}

        def guard_open(file, mode="r", *a, **k):
            if str(file) == str(claude_bob) and ("w" in mode or "a" in mode or "+" in mode):
                opened_for_write["hit"] = True
            return real_open(file, mode, *a, **k)

        import builtins
        builtins.open = guard_open
        try:
            with _patched_home(self.home):
                self.ifm.warn_claude_collision()
                # also run a full reconcile (which calls warn_claude_collision)
                self.ifm.reconcile_and_deploy(self.fhome, "global", self.ws)
        finally:
            builtins.open = real_open
        self.assertFalse(opened_for_write["hit"],
                         "~/.claude/agents/bob.md must NEVER be opened for write (R2)")
        self.assertEqual(claude_bob.read_text(), original,
                         "~/.claude/ content must be byte-identical (no write)")
        self.assertEqual(claude_bob.stat().st_mtime_ns, claude_mtime_before,
                         "~/.claude/ file mtime must be unchanged (no write)")
        self.assertNotIn(self.ifm.FOUNDRY_SENTINEL, claude_bob.read_text(),
                         "must NOT inject the foundry sentinel into ~/.claude/")

    # === (12) the exact `2x bob` global-scope fix =======================
    def test_global_scope_removes_hashverified_workspace_dup(self):
        # The user's exact bug: a managed (sentinel+manifest) bob in the
        # workspace is a duplicate of the canonical global location and is
        # removed on a global-scope run, leaving exactly ONE bob (global).
        # First deploy under workspace scope (creates managed ws copies +
        # manifest), then switch to global scope.
        self._reconcile("workspace", self.ws)
        self.assertTrue((self.wsagents / "bob.agent.md").exists())
        summary = self._reconcile("global", self.ws)
        self.assertFalse((self.wsagents / "bob.agent.md").exists(),
                         "global scope must remove the managed workspace bob dup")
        self.assertTrue((self.copilot / "bob.agent.md").exists(),
                        "the single canonical global bob must remain")
        self.assertGreaterEqual(summary["cleaned"], 1)

    # === (13) backup created before a delete ============================
    def test_backup_created_before_delete(self):
        v050 = _git_show_bytes(_HISTORICAL_REV, "bob")
        (self.wsagents / "bob.agent.md").write_bytes(v050)
        self._reconcile("global", self.ws)
        # Backup of the cleaned ws bob must exist OUTSIDE the managed root,
        # under <ws>/.foundry-backup/<ts>/workspace/.
        backups = list((self.ws / ".foundry-backup").rglob("bob.agent.md"))
        self.assertTrue(backups, "a backup must be written before the delete")
        self.assertEqual(backups[0].read_bytes(), v050,
                         "the backup must contain the exact deleted bytes")
        # Backup must NOT be inside any managed agents dir.
        for b in backups:
            self.assertNotIn("/.github/agents/", str(b).replace(os.sep, "/"))

    # === (14) bookkeeping root reconciled ===============================
    def test_bookkeeping_root_reconciled(self):
        # A stale persona that no longer exists in source must be removed from
        # the bookkeeping root too. Simulate by deploying, then recording a
        # manifest entry for a 'ghost' persona that isn't in source, and
        # re-running: the ghost (managed, hash-matched, sentinel) is cleaned.
        self._reconcile("global", None)  # baseline manifest + deploy.
        # Plant a managed ghost file in the bookkeeping root with a real sentinel
        # body + a manifest entry recording its hash. 'pa' IS a real persona, so
        # use a fabricated-but-sentinel'd file under a persona name then drop it
        # from "source" via monkeypatching _source_personas to exclude it.
        ghost = self.bookkeeping / "pa.agent.md"
        ghost_bytes = self._source_bytes("pa")
        ghost.write_bytes(ghost_bytes)
        # Record manifest as if 'pa' was deployed (it was, in baseline).
        with _patched_home(self.home):
            mani = self.ifm.read_manifest(self.fhome)
        self.assertIsNotNone(mani)
        # Now exclude 'pa' from source so it becomes obsolete → must be cleaned
        # from BOTH global and bookkeeping.
        orig_src = self.ifm._source_personas
        repo = Path(__file__).resolve().parents[2]
        kept = [p for p in sorted((repo / "agents").glob("*.agent.md"))
                if p.name != "pa.agent.md"]
        self.ifm._source_personas = lambda: kept
        try:
            self._reconcile("global", None)
        finally:
            self.ifm._source_personas = orig_src
        self.assertFalse((self.bookkeeping / "pa.agent.md").exists(),
                         "obsolete persona must be removed from the bookkeeping root")
        self.assertFalse((self.copilot / "pa.agent.md").exists(),
                         "obsolete persona must be removed from the global root")


class TestInstallLog(unittest.TestCase):
    """Diagnostic install-log tee + agent-discovery snapshot (install-foundry.py).

    Verifies the durable UTF-8 log helpers the installer uses to record the
    environment + per-directory agent listing for 'duplicate agents' triage.
    R2 is asserted mechanically: the ~/.claude/agents/ snapshot path is
    metadata-only (never hashes / reads content).
    """

    @classmethod
    def setUpClass(cls):
        cls.ifm = _load_installer_module()

    def setUp(self):
        self._td = tempfile.TemporaryDirectory(prefix="foundry-installlog-")
        self.root = Path(self._td.name)

    def tearDown(self):
        self._td.cleanup()

    @contextlib.contextmanager
    def _sink_to_file(self):
        """Attach a fresh _LogSink (writing to a temp file) as the module's
        active sink for the duration; restore afterwards. Yields the log Path."""
        log_path = self.root / "captured.log"
        fh = open(log_path, "w", encoding="utf-8", errors="backslashreplace")
        sink = self.ifm._LogSink()
        sink.attach_file(fh)
        prev = self.ifm._LOG_SINK
        self.ifm._LOG_SINK = sink
        try:
            yield log_path
        finally:
            self.ifm._LOG_SINK = prev
            try:
                fh.close()
            except Exception:
                pass

    # === (1) sink buffers pre-attach output, then flushes it on attach =====
    def test_logsink_buffers_then_flushes_on_attach(self):
        sink = self.ifm._LogSink()
        sink.write("before-attach line\n")  # buffered (no file yet)
        log_path = self.root / "buf.log"
        fh = open(log_path, "w", encoding="utf-8")
        sink.attach_file(fh)                 # flush of the buffered preamble
        sink.write("after-attach line\n")
        sink.close()
        text = log_path.read_text(encoding="utf-8")
        self.assertIn("before-attach line", text,
                      "preamble buffered before the file existed must survive")
        self.assertIn("after-attach line", text)

    # === (2) R2: ~/.claude metadata-only snapshot never hashes content =====
    def test_snapshot_metadata_only_never_hashes(self):
        claude = self.root / ".claude" / "agents"
        claude.mkdir(parents=True)
        (claude / "bob.md").write_text("# claude bob — do not read content\n",
                                       encoding="utf-8")
        lines = "\n".join(self.ifm._snapshot_agent_dir(claude, metadata_only=True))
        self.assertIn("bob.md", lines)
        self.assertIn("[metadata-only]", lines)
        self.assertNotIn("sha256:", lines,
                         "R2 violation: metadata-only snapshot must not hash "
                         "(content read) files under ~/.claude/")

    # === (3) foundry-managed snapshot includes a content hash ==============
    def test_snapshot_managed_dir_includes_hash(self):
        managed = self.root / ".copilot" / "agents"
        managed.mkdir(parents=True)
        (managed / "forge.agent.md").write_text("# forge persona\n",
                                                 encoding="utf-8")
        lines = "\n".join(self.ifm._snapshot_agent_dir(managed, metadata_only=False))
        self.assertIn("forge.agent.md", lines)
        self.assertIn("sha256:", lines)

    # === (4) absent + empty dirs are labelled, not crashed on =============
    def test_snapshot_absent_and_empty(self):
        absent = self.ifm._snapshot_agent_dir(self.root / "nope", False)
        self.assertEqual(absent, ["    (absent)"])
        empty_dir = self.root / "empty" / "agents"
        empty_dir.mkdir(parents=True)
        empty = self.ifm._snapshot_agent_dir(empty_dir, False)
        self.assertEqual(empty, ["    (empty)"])

    # === (5) full discovery snapshot routes ~/.claude metadata-only ========
    def test_discovery_snapshot_routes_claude_metadata_only(self):
        home = self.root / "home"
        copilot = home / ".copilot" / "agents"
        claude = home / ".claude" / "agents"
        fhome = home / ".vs-code-foundry"
        copilot.mkdir(parents=True)
        claude.mkdir(parents=True)
        (copilot / "bob.agent.md").write_text("# foundry bob\n", encoding="utf-8")
        (claude / "bob.md").write_text("# claude bob\n", encoding="utf-8")
        with self._sink_to_file() as log_path:
            with _patched_home(home):
                self.ifm.log_agent_discovery_snapshot("TESTLABEL", fhome, None)
        text = log_path.read_text(encoding="utf-8")
        self.assertIn("AGENT DISCOVERY SNAPSHOT — TESTLABEL", text)
        self.assertIn("~/.copilot/agents", text)
        self.assertIn("~/.claude/agents", text)
        # The Copilot persona is hashed; the Claude one is metadata-only.
        self.assertIn("bob.agent.md", text)
        self.assertIn("[metadata-only]", text)
        # Exactly one sha256 line — the Copilot bob, never the Claude bob.
        self.assertEqual(text.count("sha256:"), 1,
                         "only foundry-managed roots may be hashed; ~/.claude "
                         "must stay metadata-only (R2)")


@contextlib.contextmanager
def _chdir(target: Path):
    """Temporarily chdir into `target` (restored on exit)."""
    prev = os.getcwd()
    os.chdir(str(target))
    try:
        yield
    finally:
        os.chdir(prev)


def cls_git_missing() -> bool:
    """True if the git binary is unavailable (skip git-dependent tests)."""
    import shutil as _sh
    return _sh.which("git") is None


class TestStaleWorkspaceCleanup(unittest.TestCase):
    """v0.6 stale-workspace persona cleanup (design 2026-06-09). Reverses the
    'never touch an untargeted workspace' stance for ONE bounded case, so every
    safety invariant is exercised. Tests map 1:1 to design §5 (numbers noted)."""

    @classmethod
    def setUpClass(cls):
        cls.ifm = _load_installer_module()
        # A persona whose v0.5.0 historical bytes are known + present at the
        # historical rev (so KNOWN_PERSONA_HASHES recognises them).
        cls.v050_bob = _git_show_bytes(_HISTORICAL_REV, "bob")
        if cls.v050_bob is None:
            raise unittest.SkipTest("historical bob bytes unavailable")

    def setUp(self):
        if cls_git_missing():
            self.skipTest("git binary not available")
        self._td = tempfile.TemporaryDirectory(prefix="foundry-stale-")
        self.root = Path(self._td.name).resolve()
        self.home = self.root / "home"
        self.fhome = self.home / ".vs-code-foundry"
        # A standalone repo checkout (the user's repo, NOT the foundry checkout).
        self.repo = self.root / "userrepo"
        self.agents = self.repo / ".github" / "agents"
        self.agents.mkdir(parents=True, exist_ok=True)
        self.fhome.mkdir(parents=True, exist_ok=True)
        self._git_init(self.repo)

    def tearDown(self):
        self._td.cleanup()

    # -- helpers ---------------------------------------------------------
    def _git_init(self, repo: Path):
        env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
        subprocess.run(["git", "-C", str(repo), "init", "-q"],
                       check=True, capture_output=True, env=env)
        # Ensure there is at least one commit so ls-files works predictably.
        (repo / ".gitkeep").write_text("x\n")
        subprocess.run(["git", "-C", str(repo), "add", ".gitkeep"],
                       check=True, capture_output=True, env=env)
        subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "init"],
                       check=True, capture_output=True, env=env)
        self._git_env = env

    def _git_track(self, path: Path):
        rel = os.path.relpath(str(path), str(self.repo))
        subprocess.run(["git", "-C", str(self.repo), "add", "--", rel],
                       check=True, capture_output=True, env=self._git_env)
        subprocess.run(["git", "-C", str(self.repo), "commit", "-q", "-m",
                        f"add {rel}"],
                       check=True, capture_output=True, env=self._git_env)

    def _seed_known(self, persona="bob") -> Path:
        """Write a known-hash (v0.5.0) persona into the repo's agents dir."""
        b = _git_show_bytes(_HISTORICAL_REV, persona)
        self.assertIsNotNone(b)
        dest = self.agents / f"{persona}.agent.md"
        dest.write_bytes(b)
        return dest

    def _detect(self):
        with _patched_home(self.home):
            return self.ifm.detect_stale_personas(self.agents)

    def _run(self, clean_flag=False, assume_yes=False, workspace=None,
             scope="global"):
        with _patched_home(self.home), _chdir(self.repo):
            return self.ifm.maybe_clean_stale_workspace(
                self.fhome, scope, workspace, clean_flag, assume_yes)

    # === test 1: untracked + hash-proven + flag → cleaned + backed up ===
    def test_untracked_hash_proven_cleaned_with_flag(self):
        dest = self._seed_known("bob")
        summary = self._run(clean_flag=True)
        self.assertIn("bob.agent.md", summary["stale_cleaned"])
        self.assertFalse(dest.exists(), "untracked hash-proven leftover removed")
        # Backed up + bytes verified.
        self.assertIsNotNone(summary["stale_backup_dir"])
        backups = list((self.fhome / ".foundry-backup").rglob("bob.agent.md"))
        self.assertTrue(backups, "a backup must exist before unlink")
        self.assertEqual(backups[0].read_bytes(), self.v050_bob)

    def test_untracked_hash_proven_cleaned_interactive_approved(self):
        # test 1 variant: interactive prompt approved (monkeypatch ask_yn → yes).
        dest = self._seed_known("bob")
        orig = self.ifm.ask_yn
        self.ifm.ask_yn = lambda *a, **k: True
        # Force the interactive branch: not --yes + a faked TTY.
        orig_tty = self.ifm._stdin_is_interactive
        self.ifm._stdin_is_interactive = lambda: True
        try:
            summary = self._run(clean_flag=False, assume_yes=False)
        finally:
            self.ifm.ask_yn = orig
            self.ifm._stdin_is_interactive = orig_tty
        self.assertIn("bob.agent.md", summary["stale_cleaned"])
        self.assertFalse(dest.exists())

    # === test 2: git-tracked hash-proven → PRESERVED ====================
    def test_git_tracked_hash_proven_preserved(self):
        dest = self._seed_known("bob")
        self._git_track(dest)  # deliberate commit
        summary = self._run(clean_flag=True)  # even WITH the flag
        self.assertNotIn("bob.agent.md", summary["stale_cleaned"])
        self.assertTrue(dest.exists(), "git-tracked file must NEVER be deleted")
        reasons = dict(summary["stale_preserved"])
        self.assertIn("bob.agent.md", reasons)
        self.assertIn("git-tracked", reasons["bob.agent.md"])

    # === test 3: --yes WITHOUT flag → NOT cleaned (CI safety) ============
    def test_yes_without_flag_does_not_clean(self):
        dest = self._seed_known("bob")
        summary = self._run(clean_flag=False, assume_yes=True)
        self.assertEqual(summary["stale_cleaned"], [],
                         "--yes alone must NEVER clean (CI footgun)")
        self.assertTrue(dest.exists(), "leftover must survive --yes without flag")

    # === test 4: --yes WITH flag → cleaned ==============================
    def test_yes_with_flag_cleans(self):
        dest = self._seed_known("bob")
        summary = self._run(clean_flag=True, assume_yes=True)
        self.assertIn("bob.agent.md", summary["stale_cleaned"])
        self.assertFalse(dest.exists())

    # === test 5: edited / unknown-hash → preserved ======================
    def test_edited_unknown_hash_preserved(self):
        dest = self.agents / "bob.agent.md"
        dest.write_bytes(self.v050_bob + b"\n<!-- user edit -->\n")  # hash unknown
        summary = self._run(clean_flag=True)
        self.assertEqual(summary["stale_cleaned"], [])
        self.assertTrue(dest.exists(), "edited/unknown-hash file preserved")
        reasons = dict(summary["stale_preserved"])
        self.assertIn("hash not a known foundry release", reasons["bob.agent.md"])

    # === test 6: junction/symlink redirect + deny-guards =================
    @unittest.skipIf(os.name == "nt", "POSIX symlink semantics")
    def test_symlink_agents_dir_skipped(self):
        # Redirect .github/agents via a symlink → the component-chain check must
        # skip the whole dir, no out-of-bounds delete.
        real = self.root / "real-agents"
        real.mkdir()
        (real / "bob.agent.md").write_bytes(self.v050_bob)
        # Replace .github/agents with a symlink to `real`.
        import shutil as _sh
        _sh.rmtree(self.agents)
        self.agents.symlink_to(real, target_is_directory=True)
        summary = self._run(clean_flag=True)
        self.assertEqual(summary["stale_cleaned"], [])
        self.assertTrue((real / "bob.agent.md").exists(),
                        "redirected dir contents must be untouched")

    def test_deny_guard_under_claude(self):
        # A target resolving under ~/.claude/ must be refused outright (R2).
        claude_agents = self.home / ".claude" / "ws" / ".github" / "agents"
        claude_agents.mkdir(parents=True, exist_ok=True)
        with _patched_home(self.home):
            deny = self.ifm._is_deny_guarded(claude_agents, None)
        self.assertIsNotNone(deny)
        self.assertIn(".claude", deny)

    # === test 7: hash flips between detect and delete (TOCTOU) → preserved
    def test_hash_flip_toctou_preserved(self):
        dest = self._seed_known("bob")
        candidates = self._detect()
        eligible = [c for c in candidates if c.get("eligible")]
        self.assertEqual(len(eligible), 1)
        # Flip bytes AFTER detect, BEFORE clean.
        dest.write_bytes(self.v050_bob + b"\n<!-- changed -->\n")
        summary = {"stale_scanned_dir": None, "stale_cleaned": [],
                   "stale_preserved": [], "stale_backup_dir": None,
                   "stale_failed": []}
        with _patched_home(self.home):
            self.ifm.clean_stale_personas(eligible, self.fhome,
                                          "20260609T000000Z", summary)
        self.assertEqual(summary["stale_cleaned"], [])
        self.assertTrue(dest.exists(), "TOCTOU hash flip → preserve")
        reasons = dict(summary["stale_preserved"])
        self.assertIn("bytes changed", reasons["bob.agent.md"])

    # === test 8: corrupt manifest → ZERO deletions ======================
    # (covered in TestAgentReconcile.test_corrupt_manifest_* — §3.5 lives in
    # read_manifest/reconcile_and_deploy, not the stale-cleanup phase). This
    # placeholder documents the mapping; the assertions are in that class.
    def test_corrupt_manifest_mapping_documented(self):
        self.assertTrue(hasattr(self.ifm, "MANIFEST_INVALID"))

    # === test 9: scope == workspace → cleanup never runs ================
    def test_workspace_scope_never_runs(self):
        dest = self._seed_known("bob")
        summary = self._run(clean_flag=True, scope="workspace")
        self.assertIsNone(summary["stale_scanned_dir"],
                          "workspace scope must short-circuit (never scan)")
        self.assertTrue(dest.exists(), "no cleanup under --agent-scope workspace")

    # === test 10: ancestor == deploy target → deduped, not processed ====
    def test_ancestor_equals_deploy_target_deduped(self):
        dest = self._seed_known("bob")
        # Pass the SAME repo as the deploy workspace → deny-guard excludes it.
        summary = self._run(clean_flag=True, workspace=self.repo)
        self.assertIsNone(summary["stale_scanned_dir"],
                          "deploy target must be excluded (no double-process)")
        self.assertTrue(dest.exists())

    # === test 11: backup created + bytes verified; collision-resistant ==
    def test_backup_verified_and_collision_resistant(self):
        d1 = self._seed_known("bob")
        d2 = self._seed_known("alf")
        summary = self._run(clean_flag=True)
        self.assertCountEqual(summary["stale_cleaned"],
                              ["bob.agent.md", "alf.agent.md"])
        self.assertFalse(d1.exists())
        self.assertFalse(d2.exists())
        # Each removal got its OWN counter-suffixed backup dir.
        backup_root = self.fhome / ".foundry-backup"
        dirs = [p for p in backup_root.iterdir() if p.is_dir()]
        self.assertGreaterEqual(len(dirs), 2,
                                "collision-resistant per-file backup dirs")

    def test_backup_byte_verify_failure_preserves(self):
        # If the backup does not byte-verify, the ORIGINAL must be preserved.
        dest = self._seed_known("bob")
        candidates = self._detect()
        eligible = [c for c in candidates if c.get("eligible")]
        summary = {"stale_scanned_dir": None, "stale_cleaned": [],
                   "stale_preserved": [], "stale_backup_dir": None,
                   "stale_failed": []}
        orig = self.ifm._sha256_file

        # Make the BACKUP file hash wrong (only when reading inside .foundry-backup).
        def fake_hash(p):
            if ".foundry-backup" in str(p):
                return "f" * 64
            return orig(p)

        self.ifm._sha256_file = fake_hash
        try:
            with _patched_home(self.home):
                self.ifm.clean_stale_personas(eligible, self.fhome,
                                              "20260609T000000Z", summary)
        finally:
            self.ifm._sha256_file = orig
        self.assertEqual(summary["stale_cleaned"], [])
        self.assertTrue(dest.exists(), "backup verify fail → preserve original")

    # === test 12: nearest-repo-root bound — file 3 levels up NOT reached =
    def test_nearest_repo_root_bound(self):
        # Build a NESTED inner repo; the OUTER repo also has a hash-match file.
        inner = self.repo / "sub" / "inner"
        inner_agents = inner / ".github" / "agents"
        inner_agents.mkdir(parents=True, exist_ok=True)
        self._git_init(inner)  # inner is its OWN repo (nearest)
        inner_bob = inner_agents / "bob.agent.md"
        inner_bob.write_bytes(self.v050_bob)
        outer_bob = self._seed_known("bob")  # in the OUTER repo's agents dir
        # cwd inside the inner repo → resolver must target inner ONLY.
        with _patched_home(self.home), _chdir(inner):
            target = self.ifm._nearest_repo_root_agents_dir()
        self.assertEqual(target.resolve(), inner_agents.resolve(),
                         "resolver must bind to the NEAREST repo root")
        with _patched_home(self.home), _chdir(inner):
            summary = self.ifm.maybe_clean_stale_workspace(
                self.fhome, "global", None, True, False)
        self.assertFalse(inner_bob.exists(), "inner (nearest) leftover cleaned")
        self.assertTrue(outer_bob.exists(),
                        "outer-repo file 3 levels up must NOT be reached")

    # === test 13: indeterminate git (no repo) + flag → cleaned; no flag →
    #              preserved (never silent) ==============================
    def test_indeterminate_git_no_repo(self):
        # Build a NON-repo dir tree with a .github/agents (no .git anywhere) →
        # _nearest_repo_root_agents_dir returns None (no .git ancestor), so the
        # phase finds nothing. To exercise INDETERMINATE specifically we drive
        # detect/clean directly with a dir that has no enclosing repo.
        norepo = self.root / "norepo"
        nagents = norepo / ".github" / "agents"
        nagents.mkdir(parents=True, exist_ok=True)
        (nagents / "bob.agent.md").write_bytes(self.v050_bob)
        with _patched_home(self.home):
            cands = self.ifm.detect_stale_personas(nagents)
        eligible = [c for c in cands if c.get("eligible")]
        self.assertEqual(len(eligible), 1, "no-repo hash-proven file is eligible")
        self.assertEqual(eligible[0]["git_status"],
                         self.ifm.GIT_INDETERMINATE)
        # WITH the flag (the explicit gate) → cleaned.
        summary = {"stale_scanned_dir": None, "stale_cleaned": [],
                   "stale_preserved": [], "stale_backup_dir": None,
                   "stale_failed": []}
        with _patched_home(self.home):
            self.ifm.clean_stale_personas(eligible, self.fhome,
                                          "20260609T000000Z", summary)
        self.assertIn("bob.agent.md", summary["stale_cleaned"])

    def test_indeterminate_git_non_interactive_no_flag_preserved(self):
        # Non-interactive (no TTY) + no flag → never silent: preserve.
        dest = self._seed_known("bob")  # untracked in a real repo (also gated)
        orig_tty = self.ifm._stdin_is_interactive
        self.ifm._stdin_is_interactive = lambda: False
        try:
            summary = self._run(clean_flag=False, assume_yes=False)
        finally:
            self.ifm._stdin_is_interactive = orig_tty
        self.assertEqual(summary["stale_cleaned"], [])
        self.assertTrue(dest.exists(),
                        "non-interactive + no flag must preserve (never silent)")

    # === test 14: cwd inside SOURCE_ROOT → refused even WITH flag ========
    def test_cwd_inside_source_root_refused(self):
        # Point the resolver's target at SOURCE_ROOT/.github/agents and assert
        # the deny-guard refuses it (the §2 CI footgun: running from the foundry
        # checkout itself must never delete foundry's OWN committed personas).
        src_agents = self.ifm.SOURCE_ROOT / ".github" / "agents"
        with _patched_home(self.home):
            deny = self.ifm._is_deny_guarded(src_agents, None)
        self.assertIsNotNone(deny, "SOURCE_ROOT must be deny-guarded")
        self.assertIn("SOURCE_ROOT", deny)

    # === test 15: file becomes git-tracked between detect and delete =====
    def test_git_flip_to_tracked_toctou_preserved(self):
        dest = self._seed_known("bob")
        candidates = self._detect()
        eligible = [c for c in candidates if c.get("eligible")]
        self.assertEqual(len(eligible), 1)
        # Track it AFTER detect, BEFORE clean.
        self._git_track(dest)
        summary = {"stale_scanned_dir": None, "stale_cleaned": [],
                   "stale_preserved": [], "stale_backup_dir": None,
                   "stale_failed": []}
        with _patched_home(self.home):
            self.ifm.clean_stale_personas(eligible, self.fhome,
                                          "20260609T000000Z", summary)
        self.assertEqual(summary["stale_cleaned"], [])
        self.assertTrue(dest.exists(), "git-flip-to-tracked TOCTOU → preserve")
        reasons = dict(summary["stale_preserved"])
        self.assertIn("became git-tracked", reasons["bob.agent.md"])

    # -- extra: locked file (unlink fails) → stale_failed ----------------
    def test_unlink_failure_reports_stale_failed(self):
        dest = self._seed_known("bob")
        candidates = self._detect()
        eligible = [c for c in candidates if c.get("eligible")]
        summary = {"stale_scanned_dir": None, "stale_cleaned": [],
                   "stale_preserved": [], "stale_backup_dir": None,
                   "stale_failed": []}
        orig_unlink = pathlib.Path.unlink

        def boom(self, *a, **k):
            raise OSError("simulated lock")

        pathlib.Path.unlink = boom
        try:
            with _patched_home(self.home):
                self.ifm.clean_stale_personas(eligible, self.fhome,
                                              "20260609T000000Z", summary)
        finally:
            pathlib.Path.unlink = orig_unlink
        self.assertIn("bob.agent.md", summary["stale_failed"])
        self.assertTrue(dest.exists(), "locked file remains on disk")


if __name__ == "__main__":
    unittest.main(verbosity=2)
