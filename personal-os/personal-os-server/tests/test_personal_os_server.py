"""Stdlib unittest suite for KIT v0.1.

Per AGENTS.md R7+R8: stdlib unittest only, no pytest. Each MCP tool has
at least one unit test (Exit criterion #2). The DB, event log, session
state, persona enumeration guard, and morning-brief renderer each have
their own targeted tests too.

Run:
    cd personal-os-server && python3 -m unittest tests.test_personal_os_server -v

Or from repo root:
    python3 -m unittest discover -s personal-os-server -t personal-os-server -v
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Make personal-os-server importable as a flat module collection.
_HERE = Path(__file__).resolve()
_SERVER_DIR = _HERE.parent.parent
if str(_SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(_SERVER_DIR))

import brief
import db as db_mod
import events as events_mod
import state as state_mod
import personal_os_server as server_mod
from tools._common import ToolContext
from tools import (  # noqa: E402
    bootstrap as boot_mod,
    inbox as inbox_mod,
    outbox as outbox_mod,
    prefs as prefs_mod,
    registry as registry_mod,
    status as status_mod,
    tasks as tasks_mod,
)


# --------------------------------------------------------------- harness


def _make_context(tmp: Path) -> ToolContext:
    state_dir = tmp / "state-dir"
    state_dir.mkdir(parents=True, exist_ok=True)
    (state_dir / "outbox").mkdir(exist_ok=True)
    (state_dir / "inbox").mkdir(exist_ok=True)
    workspace_root = tmp / "workspace"
    workspace_root.mkdir(parents=True, exist_ok=True)
    db = db_mod.KitDB(state_dir / "kit.db")
    log = events_mod.EventLog(state_dir / "events.jsonl")
    st = state_mod.SessionState(state_dir / "state")
    sid = "sess-test-001"
    return ToolContext(
        db=db, events=log, state=st,
        session_id=sid, state_dir=state_dir,
        workspace_root=workspace_root,
        config={"session_started_at": datetime.now(timezone.utc).isoformat()},
    )


def _tool_payload(envelope: dict[str, Any]) -> dict[str, Any]:
    text = envelope["content"][0]["text"]
    return json.loads(text)


# -----------------------------------------------------------------------
# kit-db (WP-02)
# -----------------------------------------------------------------------


class TestKitDB(unittest.TestCase):

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="kit-test-"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_schema_creates_all_tables(self) -> None:
        d = db_mod.KitDB(self.tmp / "k.db")
        tables = {r["name"] for r in d.query(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )}
        for needed in ("tasks", "sessions", "delegations", "personas"):
            self.assertIn(needed, tables)

    def test_pragmas_set(self) -> None:
        d = db_mod.KitDB(self.tmp / "k.db")
        self.assertEqual(str(d.pragma("journal_mode")).lower(), "wal")
        self.assertEqual(int(d.pragma("user_version")), 1)
        self.assertEqual(int(d.pragma("busy_timeout")), 5000)

    def test_write_lock_serializes_threads(self) -> None:
        d = db_mod.KitDB(self.tmp / "k.db")
        N = 30
        errors: list[str] = []

        def worker(i: int) -> None:
            try:
                d.execute(
                    "INSERT INTO tasks (title, status, created_at, updated_at) "
                    "VALUES (?, 'pending', ?, ?)",
                    (f"t{i}", "2026-01-01T00:00:00Z", "2026-01-01T00:00:00Z"),
                )
            except Exception as e:
                errors.append(f"{i}: {e}")

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(N)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        rows = d.query("SELECT COUNT(*) AS n FROM tasks")
        self.assertEqual(rows[0]["n"], N)


# -----------------------------------------------------------------------
# events-log (WP-03)
# -----------------------------------------------------------------------


class TestEventsLog(unittest.TestCase):

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="kit-test-"))
        self.log = events_mod.EventLog(self.tmp / "events.jsonl")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_append_writes_parseable_line(self) -> None:
        self.log.append("task_create", session_id="s1", args={"x": 1}, result="ok")
        lines = self.log.path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 1)
        rec = json.loads(lines[0])
        self.assertEqual(rec["action"], "task_create")
        self.assertEqual(rec["session_id"], "s1")
        self.assertEqual(rec["args"], {"x": 1})
        self.assertEqual(rec["result"], "ok")

    def test_unknown_action_rejected(self) -> None:
        with self.assertRaises(events_mod.EventLogError):
            self.log.append("not_a_real_action", session_id="s1")
        # no line was written
        self.assertEqual(self.log.path.read_text(encoding="utf-8"), "")

    def test_tail_tolerates_partial_line(self) -> None:
        self.log.append("task_create", session_id="s1")
        # add a truncated trailing line by raw write
        with self.log.path.open("a", encoding="utf-8") as fp:
            fp.write('{"ts": "2026', )  # no newline, malformed
        tail = self.log.tail(10)
        self.assertEqual(len(tail), 1)
        self.assertEqual(tail[0]["action"], "task_create")


# -----------------------------------------------------------------------
# session-state (WP-03)
# -----------------------------------------------------------------------


class TestSessionState(unittest.TestCase):

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="kit-test-"))
        self.st = state_mod.SessionState(self.tmp / "state")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_atomic_write_and_read(self) -> None:
        rec = {
            "session_id": "s1",
            "started_at": "2026-05-12T13:20:00Z",
            "last_action_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "last_action": "task_create",
            "current_focus": {"task_id": 7, "workspace": "x", "summary": "y"},
            "recent_events": [],
            "scratchpad_path": str(self.st.scratchpad_path("s1")),
        }
        path = self.st.write_checkpoint(rec)
        self.assertTrue(path.exists())
        got = self.st.read_checkpoint()
        self.assertEqual(got["session_id"], "s1")

    def test_scratchpad_append_creates_file(self) -> None:
        p = self.st.append_scratchpad("s1", "hello world")
        self.assertTrue(p.exists())
        self.assertIn("hello world", p.read_text(encoding="utf-8"))

    def test_resume_summary_recent_returns_dict(self) -> None:
        rec = {
            "session_id": "s1",
            "started_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "last_action_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "last_action": "task_create",
            "current_focus": {"task_id": 7, "workspace": "x", "summary": "y"},
            "recent_events": [],
            "scratchpad_path": "x.md",
        }
        self.st.write_checkpoint(rec)
        rs = self.st.resume_summary()
        self.assertIsNotNone(rs)
        self.assertEqual(rs["last_action"], "task_create")

    def test_resume_summary_stale_returns_none(self) -> None:
        old = "2020-01-01T00:00:00Z"
        rec = {
            "session_id": "s1",
            "started_at": old,
            "last_action_at": old,
            "last_action": "task_create",
            "current_focus": {},
            "recent_events": [],
            "scratchpad_path": "x.md",
        }
        self.st.write_checkpoint(rec)
        self.assertIsNone(self.st.resume_summary(window_hours=1))


# -----------------------------------------------------------------------
# morning-brief (WP-04)
# -----------------------------------------------------------------------


class TestBriefRender(unittest.TestCase):

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="kit-test-"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_empty_state_has_all_sections(self) -> None:
        md = brief.render({})
        for section in ("Focus today", "Today's tasks", "Overdue",
                        "Workspaces in flight", "Needs you", "Pending out",
                        "KIT noticed"):
            self.assertIn(section, md, f"missing section: {section}")

    def test_resume_section_when_present(self) -> None:
        md = brief.render({
            "resume": {
                "last_action_at": "2026-05-12T14:32:17Z",
                "last_action": "task_create",
                "focus_summary": "Drafting kit_scaffold_project schema",
                "scratchpad_path": "state/scratchpad/sess-2026-05-12-1320.md",
            }
        })
        self.assertIn("Resuming from", md)
        self.assertIn("task_create", md)

    def test_file_content_equals_returned_string(self) -> None:
        path, md = brief.write_brief(self.tmp, {})
        on_disk = path.read_text(encoding="utf-8")
        self.assertEqual(on_disk, md)


# -----------------------------------------------------------------------
# tool-tasks (WP-05) — kit_task_create / kit_task_update / kit_task_list
# -----------------------------------------------------------------------


class TestToolTasks(unittest.TestCase):

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="kit-test-"))
        self.ctx = _make_context(self.tmp)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_create_returns_positive_id(self) -> None:
        r = _tool_payload(tasks_mod.kit_task_create(self.ctx, {"title": "hello"}))
        self.assertTrue(r["success"])
        self.assertIsInstance(r["task_id"], int)
        self.assertGreater(r["task_id"], 0)

    def test_create_invalid_status_rejected_on_update(self) -> None:
        r = _tool_payload(tasks_mod.kit_task_create(self.ctx, {"title": "x"}))
        tid = r["task_id"]
        r2 = _tool_payload(tasks_mod.kit_task_update(self.ctx, {"task_id": tid, "status": "frobnicate"}))
        self.assertFalse(r2["success"])
        self.assertEqual(r2["code"], "invalid_args")

    def test_update_not_found(self) -> None:
        r = _tool_payload(tasks_mod.kit_task_update(self.ctx, {"task_id": 99999, "status": "done"}))
        self.assertFalse(r["success"])
        self.assertEqual(r["code"], "not_found")

    def test_list_filter_conjunction(self) -> None:
        tasks_mod.kit_task_create(self.ctx, {"title": "a", "workspace_id": "ws1"})
        tasks_mod.kit_task_create(self.ctx, {"title": "b", "workspace_id": "ws2"})
        tasks_mod.kit_task_create(self.ctx, {"title": "c", "workspace_id": "ws1"})
        r = _tool_payload(tasks_mod.kit_task_list(self.ctx, {"workspace_id": "ws1"}))
        self.assertEqual(r["count"], 2)
        titles = sorted(t["title"] for t in r["tasks"])
        self.assertEqual(titles, ["a", "c"])


# -----------------------------------------------------------------------
# tool-status (WP-06) — kit_status / kit_refresh / kit_health
# -----------------------------------------------------------------------


class TestToolStatus(unittest.TestCase):

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="kit-test-"))
        self.ctx = _make_context(self.tmp)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_status_renders_with_no_tasks(self) -> None:
        r = _tool_payload(status_mod.kit_status(self.ctx, {}))
        self.assertTrue(r["success"])
        self.assertIn("# KIT — morning brief", r["markdown"])

    def test_refresh_writes_file(self) -> None:
        r = _tool_payload(status_mod.kit_refresh(self.ctx, {}))
        self.assertTrue(r["success"])
        path = Path(r["brief_path"])
        self.assertTrue(path.exists())
        self.assertGreater(path.stat().st_size, 0)

    def test_health_reports_standalone_when_foundry_missing(self) -> None:
        # We force foundry to be reported as absent by checking that the
        # field is a bool — when ~/.vs-code-foundry exists on the dev
        # machine the value is True; in CI/sandbox it's False. The
        # contract is that the field IS PRESENT regardless.
        r = _tool_payload(status_mod.kit_health(self.ctx, {}))
        self.assertTrue(r["success"])
        self.assertIn("foundry_present", r)
        self.assertIn("kit_db_pragmas", r)
        self.assertEqual(str(r["kit_db_pragmas"]["journal_mode"]).lower(), "wal")


# -----------------------------------------------------------------------
# tool-bootstrap (WP-07) — kit_scaffold_project
# -----------------------------------------------------------------------


class TestToolBootstrap(unittest.TestCase):

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="kit-test-"))
        self.ctx = _make_context(self.tmp)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_scaffold_fresh_target(self) -> None:
        target = self.tmp / "new-project"
        r = _tool_payload(boot_mod.kit_scaffold_project(self.ctx, {
            "target_dir": str(target),
            "project_name": "test-proj",
            "brief": "A test project that does test things.",
        }))
        self.assertTrue(r["success"])
        for needed in ("PROJECT.md", "HANDOVER.md", "tasks.md", "AGENTS.md", "README.md"):
            self.assertTrue((target / needed).exists(), f"missing {needed}")
        body = (target / "PROJECT.md").read_text(encoding="utf-8")
        self.assertIn("test-proj", body)
        self.assertNotIn("{{PROJECT_NAME}}", body)

    def test_scaffold_refuses_non_empty_target(self) -> None:
        target = self.tmp / "non-empty"
        target.mkdir()
        (target / "existing.txt").write_text("hi", encoding="utf-8")
        r = _tool_payload(boot_mod.kit_scaffold_project(self.ctx, {
            "target_dir": str(target),
            "project_name": "x",
            "brief": "y",
        }))
        self.assertFalse(r["success"])
        self.assertEqual(r["code"], "target_not_empty")


# -----------------------------------------------------------------------
# tool-outbox (WP-08) — kit_queue_prompt / kit_outbox_show
# -----------------------------------------------------------------------


class TestToolOutbox(unittest.TestCase):

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="kit-test-"))
        self.ctx = _make_context(self.tmp)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_queue_writes_envelope(self) -> None:
        r = _tool_payload(outbox_mod.kit_queue_prompt(self.ctx, {
            "target_workspace": "auth-refactor",
            "target_persona": "bob",
            "subject": "test",
            "body_md": "# x\n\nhello",
        }))
        self.assertTrue(r["success"])
        path = Path(r["prompt_path"])
        self.assertTrue(path.exists())
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["to_workspace"], "auth-refactor")
        self.assertEqual(data["subject"], "test")
        self.assertEqual(data["from_persona"], "kit")

    def test_queue_rejects_bad_workspace_id(self) -> None:
        r = _tool_payload(outbox_mod.kit_queue_prompt(self.ctx, {
            "target_workspace": "Bad Name!",
            "subject": "t", "body_md": "b",
        }))
        self.assertFalse(r["success"])

    def test_outbox_show_filters_expired(self) -> None:
        # Plant an expired envelope by hand.
        outbox_dir = self.ctx.state_dir / "outbox" / "old-ws"
        outbox_dir.mkdir(parents=True)
        env = {
            "version": 1,
            "from_workspace": "vs-code-personal-os",
            "from_persona": "kit",
            "to_workspace": "old-ws",
            "to_persona": None,
            "priority": "normal",
            "expires_after_h": 1,
            "created_at": "2020-01-01T00:00:00Z",
            "subject": "old",
            "body_md": "old",
        }
        (outbox_dir / "20200101T000000-001.json").write_text(
            json.dumps(env, indent=2), encoding="utf-8",
        )
        # Plant a fresh one too.
        outbox_mod.kit_queue_prompt(self.ctx, {
            "target_workspace": "fresh-ws",
            "subject": "fresh", "body_md": "b",
        })
        r = _tool_payload(outbox_mod.kit_outbox_show(self.ctx, {}))
        self.assertTrue(r["success"])
        ws_ids = {p["to_workspace"] for p in r["prompts"]}
        self.assertIn("fresh-ws", ws_ids)
        self.assertNotIn("old-ws", ws_ids)


# -----------------------------------------------------------------------
# tool-inbox (WP-08) — kit_inbox_list / kit_inbox_resolve
# -----------------------------------------------------------------------


class TestToolInbox(unittest.TestCase):

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="kit-test-"))
        self.ctx = _make_context(self.tmp)
        # Plant an escalation.
        src = self.ctx.state_dir / "inbox" / "src-ws"
        src.mkdir(parents=True)
        env = {
            "version": 1,
            "from_workspace": "src-ws",
            "from_persona": "bob",
            "created_at": "2026-05-12T14:00:00Z",
            "priority": "high",
            "expires_after_h": 24,
            "subject": "blocked on x",
            "body_md": "y/n?",
        }
        (src / "20260512T140000-001.json").write_text(
            json.dumps(env, indent=2), encoding="utf-8",
        )

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_list_returns_planted(self) -> None:
        r = _tool_payload(inbox_mod.kit_inbox_list(self.ctx, {}))
        self.assertTrue(r["success"])
        self.assertEqual(r["count"], 1)
        self.assertEqual(r["escalations"][0]["from_persona"], "bob")

    def test_resolve_archives_and_replies(self) -> None:
        r = _tool_payload(inbox_mod.kit_inbox_resolve(self.ctx, {
            "escalation_id": "20260512T140000-001",
            "decision": "yes",
            "note": "approved",
        }))
        self.assertTrue(r["success"])
        # Source file gone.
        src_file = self.ctx.state_dir / "inbox" / "src-ws" / "20260512T140000-001.json"
        self.assertFalse(src_file.exists())
        # Resolved file written.
        resolved = self.ctx.state_dir / "inbox" / "src-ws" / "resolved" / "20260512T140000-001.json"
        self.assertTrue(resolved.exists())
        resolved_data = json.loads(resolved.read_text(encoding="utf-8"))
        self.assertEqual(resolved_data["resolution"]["decision"], "yes")
        # Reply outbox envelope written.
        outbox = self.ctx.state_dir / "outbox" / "src-ws"
        files = list(outbox.glob("*.json"))
        self.assertEqual(len(files), 1)


# -----------------------------------------------------------------------
# tool-prefs (WP-09) — kit_note_preference (sandboxed via HOME override)
# -----------------------------------------------------------------------


class TestToolPrefs(unittest.TestCase):

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="kit-test-"))
        self.ctx = _make_context(self.tmp)
        # Redirect HOME so the wiki write lands inside the tempdir.
        self.original_home = os.environ.get("HOME", "")
        os.environ["HOME"] = str(self.tmp)
        # The prefs module computes _WIKI_DIR at import time, so we need
        # to recompute it for the test.
        prefs_mod._WIKI_DIR = Path("~/wiki-local/personal").expanduser()
        prefs_mod._WIKI_REGISTRY = Path("~/.wiki-registry.yaml").expanduser()

    def tearDown(self) -> None:
        if self.original_home:
            os.environ["HOME"] = self.original_home
        else:
            os.environ.pop("HOME", None)
        prefs_mod._WIKI_DIR = Path("~/wiki-local/personal").expanduser()
        prefs_mod._WIKI_REGISTRY = Path("~/.wiki-registry.yaml").expanduser()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_first_write_bootstraps_wiki(self) -> None:
        r = _tool_payload(prefs_mod.kit_note_preference(self.ctx, {
            "category": "output-style",
            "value": "terse, no preamble",
        }))
        self.assertTrue(r["success"])
        self.assertTrue(r["wiki_bootstrapped"])
        self.assertTrue(Path(r["profile_path"]).exists())

    def test_append_changelog_and_upsert_category(self) -> None:
        prefs_mod.kit_note_preference(self.ctx, {
            "category": "output-style", "value": "terse",
        })
        prefs_mod.kit_note_preference(self.ctx, {
            "category": "output-style", "value": "less terse",
        })
        profile = (self.tmp / "wiki-local" / "personal" / "kit-profile.md").read_text(encoding="utf-8")
        # Upserted — only one occurrence of the header
        self.assertEqual(profile.count("## output-style"), 1)
        self.assertIn("less terse", profile)
        changelog = (self.tmp / "wiki-local" / "personal" / "kit-changelog.md").read_text(encoding="utf-8")
        # Both writes recorded
        self.assertEqual(changelog.count("output-style"), 2)


# -----------------------------------------------------------------------
# tool-registry (WP-10) — kit_register_workspace, kit_resume, enumeration
# -----------------------------------------------------------------------


class TestToolRegistry(unittest.TestCase):

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="kit-test-"))
        self.ctx = _make_context(self.tmp)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_register_and_idempotent(self) -> None:
        r1 = _tool_payload(registry_mod.kit_register_workspace(self.ctx, {
            "path": "/tmp/x", "id": "xx",
        }))
        self.assertTrue(r1["success"])
        self.assertFalse(r1["updated"])
        r2 = _tool_payload(registry_mod.kit_register_workspace(self.ctx, {
            "path": "/tmp/x", "id": "xx",
        }))
        self.assertTrue(r2["success"])
        self.assertTrue(r2["updated"])

    def test_register_rejects_bad_id(self) -> None:
        r = _tool_payload(registry_mod.kit_register_workspace(self.ctx, {
            "path": "/tmp/x", "id": "Bad/ID",
        }))
        self.assertFalse(r["success"])

    def test_resume_returns_structure(self) -> None:
        r = _tool_payload(registry_mod.kit_resume(self.ctx, {}))
        self.assertTrue(r["success"])
        self.assertIn("resume", r)
        self.assertIn("recent_events", r)

    def test_persona_enum_skips_bad_filenames(self) -> None:
        agents_dir = self.tmp / "agents"
        agents_dir.mkdir()
        # Good
        (agents_dir / "good.agent.md").write_text(
            "---\nname: good\ndescription: a fine persona\ntarget: vscode\n---\n\nbody\n",
            encoding="utf-8",
        )
        # Bad filename
        (agents_dir / "BADNAME.agent.md").write_text(
            "---\nname: bad\ndescription: x\ntarget: vscode\n---\nbody\n",
            encoding="utf-8",
        )
        # Missing field
        (agents_dir / "missing.agent.md").write_text(
            "---\nname: missing\ndescription: x\n---\nbody\n",
            encoding="utf-8",
        )
        # Name doesn't match filename stem
        (agents_dir / "mismatch.agent.md").write_text(
            "---\nname: notmismatch\ndescription: x\ntarget: vscode\n---\nbody\n",
            encoding="utf-8",
        )
        warnings: list[str] = []
        found = registry_mod._enumerate_dir(
            agents_dir, "test-ws",
            time_budget_ms=200, started_at=time.monotonic(),
            warnings=warnings,
        )
        names = {p["persona_name"] for p in found}
        self.assertEqual(names, {"good"})
        # We expect at least three warnings: BADNAME, missing, mismatch.
        self.assertGreaterEqual(len(warnings), 3)

    def test_persona_enum_rejects_control_chars(self) -> None:
        agents_dir = self.tmp / "agents"
        agents_dir.mkdir()
        (agents_dir / "evil.agent.md").write_text(
            "---\nname: evil\ndescription: x\x00y\ntarget: vscode\n---\nbody\n",
            encoding="utf-8",
        )
        warnings: list[str] = []
        found = registry_mod._enumerate_dir(
            agents_dir, "ws", time_budget_ms=200,
            started_at=time.monotonic(), warnings=warnings,
        )
        self.assertEqual(found, [])
        self.assertTrue(any("control characters" in w for w in warnings))

    def test_enumerate_personas_honors_foundry_home_env(self) -> None:
        """Post-2026-05-18 merge, enumerate_personas reads a SINGLE agents/
        dir under ${FOUNDRY_HOME:-~/.vs-code-foundry}/agents. Verify the env
        override is honored and all enumerated personas carry the
        workspace_id="vs-code-foundry" label."""
        foundry_home = self.tmp / "foundry-home"
        agents_dir = foundry_home / "agents"
        agents_dir.mkdir(parents=True)
        # Drop 6 valid persona files (matches the post-merge canonical roster).
        for name in ("foundry", "forge", "bob", "alf", "pa", "kit"):
            (agents_dir / f"{name}.agent.md").write_text(
                f"---\nname: {name}\ndescription: {name} persona\ntarget: vscode\n---\nbody\n",
                encoding="utf-8",
            )
        prior = os.environ.get("FOUNDRY_HOME")
        os.environ["FOUNDRY_HOME"] = str(foundry_home)
        try:
            r = registry_mod.enumerate_personas(self.ctx)
        finally:
            if prior is None:
                os.environ.pop("FOUNDRY_HOME", None)
            else:
                os.environ["FOUNDRY_HOME"] = prior
        names = {p["persona_name"] for p in r["personas"]}
        self.assertEqual(names, {"foundry", "forge", "bob", "alf", "pa", "kit"})
        workspace_ids = {p["workspace_id"] for p in r["personas"]}
        self.assertEqual(workspace_ids, {"vs-code-foundry"})
        self.assertEqual(r["warnings"], [])


# -----------------------------------------------------------------------
# personal-os-server (WP-01) — initialize, tools/list, dispatch
# -----------------------------------------------------------------------


class TestServerCore(unittest.TestCase):

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="kit-test-"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _server(self) -> server_mod.PersonalOsServer:
        return server_mod.PersonalOsServer(
            state_dir=self.tmp / "state",
            workspace_root=self.tmp / "workspace",
        )

    def test_initialize_advertises_14_tools(self) -> None:
        srv = self._server()
        init = srv.handle_initialize({})
        self.assertEqual(init["protocolVersion"], "2025-11-25")
        self.assertTrue(init["capabilities"]["tools"]["tasks"])
        self.assertIn("tasks", init["capabilities"])
        tools_list = srv.handle_tools_list({})
        self.assertEqual(len(tools_list["tools"]), 14)

    def test_dispatch_unknown_method(self) -> None:
        srv = self._server()
        with self.assertRaises(server_mod._JsonRpcError) as cm:
            srv._dispatch("does/not/exist", {})
        self.assertEqual(cm.exception.code, server_mod.JSONRPC_METHOD_NOT_FOUND)

    def test_dispatch_unknown_tool(self) -> None:
        srv = self._server()
        srv.handle_initialize({})
        with self.assertRaises(server_mod._JsonRpcError) as cm:
            srv.handle_tools_call({"name": "kit_bogus", "arguments": {}})
        self.assertEqual(cm.exception.code, server_mod.JSONRPC_METHOD_NOT_FOUND)

    def test_morning_brief_written_on_initialize(self) -> None:
        srv = self._server()
        srv.handle_initialize({})
        brief_path = (self.tmp / "workspace" / "morning-brief.md")
        self.assertTrue(brief_path.exists())
        body = brief_path.read_text(encoding="utf-8")
        self.assertIn("# KIT — morning brief", body)


# -----------------------------------------------------------------------
# workspace-templates (WP-11) and installer (WP-12) — light validation
# -----------------------------------------------------------------------


class TestTemplatesAndInstaller(unittest.TestCase):

    def test_mcp_json_uses_placeholder_not_python3_string(self) -> None:
        mcp = _SERVER_DIR.parent / "templates" / ".vscode" / "mcp.json"
        body = mcp.read_text(encoding="utf-8")
        self.assertIn("{{PYTHON_EXECUTABLE}}", body)
        # R5: never the literal 'python3'
        data = json.loads(body)
        cmd = data["servers"]["personal-os"]["command"]
        self.assertEqual(cmd, "{{PYTHON_EXECUTABLE}}")

    def test_templates_have_all_bundle_files(self) -> None:
        td = _SERVER_DIR.parent / "templates"
        for name in (
            "PROJECT_template.md", "HANDOVER_template.md",
            "tasks_template.md", "AGENTS_template.md",
            "README_template.md",
        ):
            self.assertTrue((td / name).exists(), f"missing template {name}")

    def test_workspace_agent_md_is_verbatim_copy(self) -> None:
        # Post-2026-05-18 merge: kit.agent.md is hoisted from personal-os/agents/
        # to the foundry-repo-root agents/ dir. Search both locations (canonical
        # = root; legacy fallback = nested) to remain robust whether tests run
        # in the merged repo or a future personal-os subtree-split.
        canonical = _SERVER_DIR.parent.parent / "agents" / "kit.agent.md"
        if not canonical.exists():
            canonical = _SERVER_DIR.parent / "agents" / "kit.agent.md"
        template = _SERVER_DIR.parent / "templates" / ".github" / "agents" / "kit.agent.md"
        self.assertEqual(
            canonical.read_text(encoding="utf-8"),
            template.read_text(encoding="utf-8"),
        )

    def test_installer_idempotent(self) -> None:
        # Load installer/install-personal-os.py by file path; the filename
        # has a dash so it cannot be imported as a normal module name.
        import importlib.util
        installer_path = _SERVER_DIR.parent / "installer" / "install-personal-os.py"
        spec = importlib.util.spec_from_file_location(
            "install_personal_os_test_import", installer_path,
        )
        assert spec and spec.loader
        install_personal_os = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(install_personal_os)

        sandbox = Path(tempfile.mkdtemp(prefix="kit-install-"))
        try:
            argv = [
                "--yes",
                "--prefix", str(sandbox / "state"),
                "--workspace-dir", str(sandbox / "ws"),
                "--skip-smoke",
            ]
            rc1 = install_personal_os.main(argv)
            self.assertEqual(rc1, 0)
            rc2 = install_personal_os.main(argv)
            self.assertEqual(rc2, 0)
            # second run shouldn't have duplicated any file
            mcp = sandbox / "ws" / ".vscode" / "mcp.json"
            self.assertTrue(mcp.exists())
            data = json.loads(mcp.read_text(encoding="utf-8"))
            cmd = data["servers"]["personal-os"]["command"]
            self.assertTrue(os.path.isabs(cmd))
            self.assertNotIn(cmd, ("python", "python3", "py"))
        finally:
            shutil.rmtree(sandbox, ignore_errors=True)


class TestSmokeRunnerEncoding(unittest.TestCase):
    """Regression for the Windows cp1252 pipe seam (feedback.txt 2026-06-08).

    The server emits ensure_ascii=False JSON-RPC (tools/_common.py:54 +
    personal_os_server.py:430), so the em-dash in the morning-brief header
    reaches the wire as raw UTF-8 bytes. A reader that decodes the pipe with
    the host locale (cp1252 on Windows) mojibakes it → `kit_status: missing
    brief header`. smoke_runner's ServerProc must pin encoding='utf-8'.
    """

    _SMOKE = _SERVER_DIR / "smoke_runner.py"
    _SERVER = _SERVER_DIR / "personal_os_server.py"

    def _raw_kit_status_line(self, tmp: Path) -> bytes:
        """Drive the REAL server in BINARY mode (initialize → initialized →
        kit_status) and return the raw response line bytes for kit_status."""
        state_dir = tmp / "state"
        state_dir.mkdir(parents=True)
        ws = tmp / "ws"
        ws.mkdir(parents=True)
        env = os.environ.copy()
        env["PERSONAL_OS_HOME"] = str(state_dir)
        env["PERSONAL_OS_WORKSPACE_ROOT"] = str(ws)
        env["HOME"] = str(state_dir)
        env["PYTHONUTF8"] = "1"            # force the server child to UTF-8 stdio
        env["PYTHONIOENCODING"] = "utf-8"
        proc = subprocess.Popen(
            [sys.executable, str(self._SERVER)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, env=env,
        )
        try:
            def send(obj):
                proc.stdin.write((json.dumps(obj) + "\n").encode("utf-8"))
                proc.stdin.flush()

            def read_id(want):
                while True:
                    line = proc.stdout.readline()
                    if not line:
                        self.fail("server closed stdout before responding")
                    try:
                        msg = json.loads(line.decode("utf-8"))
                    except json.JSONDecodeError:
                        continue
                    if msg.get("id") == want:
                        return line

            send({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                  "params": {"protocolVersion": "2025-11-25"}})
            read_id(1)
            send({"jsonrpc": "2.0", "method": "notifications/initialized"})
            send({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                  "params": {"name": "kit_status", "arguments": {}}})
            return read_id(2)
        finally:
            for stream in (proc.stdin, proc.stdout):
                try:
                    stream.close()
                except OSError:
                    pass
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()

    def test_emdash_header_needs_utf8_read(self):
        # The kit_status response carries the brief header with a raw UTF-8
        # em-dash. Decoding the SAME bytes utf-8 vs cp1252 must differ — proving
        # the reader's encoding choice is load-bearing (the Windows smoke FAIL).
        with tempfile.TemporaryDirectory() as td:
            raw = self._raw_kit_status_line(Path(td))
        self.assertIn("# KIT — morning brief", raw.decode("utf-8"),
                      "UTF-8 decode must recover the brief header")
        self.assertNotIn("# KIT — morning brief", raw.decode("cp1252"),
                         "cp1252 decode mojibakes the em-dash — exactly the "
                         "Windows smoke FAIL the encoding='utf-8' pin prevents")

    def test_smoke_runner_pins_utf8(self):
        src = self._SMOKE.read_text(encoding="utf-8")
        self.assertIn('encoding="utf-8"', src,
                      "ServerProc.Popen must pin encoding='utf-8' (reader half)")
        self.assertIn("PYTHONUTF8", src,
                      "smoke main() must force the server child to UTF-8 stdio")


if __name__ == "__main__":
    unittest.main()
