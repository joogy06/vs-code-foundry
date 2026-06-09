#!/usr/bin/env python3
"""smoke_runner — end-to-end smoke test for personal-os-server.

Spawns the server as a subprocess, performs the JSON-RPC initialize
handshake, then exercises every one of the 14 KIT tools at least once.
Asserts response shapes and prints PASS/FAIL per tool. Exits 0 on full
success, non-zero on any failure.

Total runtime budget: < 60s.

Stdlib only (R8). Used by the installer's --skip-smoke=false path AND
runnable on its own:

    python3 personal-os-server/smoke_runner.py
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

# Windows console default encoding (cp1252) cannot encode some UTF-8 chars
# that may appear in log lines we print (em-dash, smart quotes, etc.). Force
# UTF-8 on stdout/stderr with replacement on encode errors so the smoke
# report always renders and never crashes the runner. Linux/macOS are
# typically UTF-8 already; reconfigure() is idempotent there.
#
# Belt-and-braces with install-foundry.py's smoke launcher, which also sets
# PYTHONIOENCODING=utf-8 in the env it passes us — either mechanism alone
# is sufficient; both together survive misconfigured shells.
#
# AttributeError guards Python < 3.7 (no reconfigure); OSError guards
# non-reconfigurable streams (e.g., piped output on some shells).
if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):
        pass


_DEFAULT_TIMEOUT_S = 30


class SmokeFail(Exception):
    pass


class ServerProc:
    """Wrap the subprocess with framed JSON-RPC IO."""

    def __init__(self, server_path: Path, env: dict[str, str], python_exe: str) -> None:
        self.server_path = server_path
        self.env = env
        self.python_exe = python_exe
        self.proc: subprocess.Popen[str] | None = None
        self._id = 0
        self._stderr_buf: list[str] = []
        self._stderr_thread: threading.Thread | None = None

    def start(self) -> None:
        self.proc = subprocess.Popen(
            [self.python_exe, str(self.server_path)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            # Decode the server's stdout (and encode our stdin) as UTF-8
            # explicitly. Without this, text=True uses the host locale — cp1252
            # on Windows — which mojibakes the server's ensure_ascii=False
            # JSON-RPC (the em-dash in the morning-brief header), tripping the
            # kit_status assertion. The child is forced to UTF-8 stdio in main().
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env=self.env,
        )
        # Drain stderr so the pipe doesn't block on a chatty log line.
        self._stderr_thread = threading.Thread(
            target=self._drain_stderr, daemon=True,
        )
        self._stderr_thread.start()

    def _drain_stderr(self) -> None:
        assert self.proc is not None and self.proc.stderr is not None
        for line in self.proc.stderr:
            self._stderr_buf.append(line.rstrip())

    def request(self, method: str, params: dict[str, Any] | None = None, *,
                timeout_s: float = _DEFAULT_TIMEOUT_S) -> dict[str, Any]:
        assert self.proc is not None and self.proc.stdin is not None and self.proc.stdout is not None
        self._id += 1
        rid = self._id
        msg = {"jsonrpc": "2.0", "id": rid, "method": method}
        if params is not None:
            msg["params"] = params
        line = json.dumps(msg) + "\n"
        self.proc.stdin.write(line)
        self.proc.stdin.flush()

        deadline = time.monotonic() + timeout_s
        while True:
            if time.monotonic() > deadline:
                raise SmokeFail(f"timeout waiting for response to {method!r}")
            out = self.proc.stdout.readline()
            if not out:
                raise SmokeFail(
                    f"server closed stdout before responding to {method!r}; "
                    f"stderr={''.join(self._stderr_buf)}"
                )
            try:
                reply = json.loads(out)
            except json.JSONDecodeError:
                continue
            if reply.get("id") == rid:
                return reply

    def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        assert self.proc is not None and self.proc.stdin is not None
        msg: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()

    def close(self) -> int:
        assert self.proc is not None
        try:
            if self.proc.stdin:
                self.proc.stdin.close()
        except OSError:
            pass
        try:
            return self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.terminate()
            try:
                return self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                return self.proc.wait()


# --------------------------------------------------------------- assertions


def _assert_no_error(reply: dict[str, Any], context: str) -> dict[str, Any]:
    if "error" in reply:
        raise SmokeFail(f"{context}: server error {reply['error']}")
    if "result" not in reply:
        raise SmokeFail(f"{context}: missing 'result' field")
    return reply["result"]


def _tool_payload(result: dict[str, Any]) -> dict[str, Any]:
    """Extract the JSON payload from a tools/call content envelope."""
    content = result.get("content") or []
    if not content:
        raise SmokeFail("tool result has empty content")
    text = content[0].get("text", "")
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise SmokeFail(f"tool content not JSON: {e}; text={text[:200]!r}")


def _assert_success(payload: dict[str, Any], tool: str) -> dict[str, Any]:
    if not payload.get("success"):
        raise SmokeFail(f"{tool}: payload.success != true; payload={payload}")
    return payload


# --------------------------------------------------------------- tool drills


def exercise_all_tools(s: ServerProc, *, log: list[str]) -> None:
    # initialize
    init = _assert_no_error(s.request("initialize", {"protocolVersion": "2025-11-25"}), "initialize")
    if init.get("protocolVersion") != "2025-11-25":
        raise SmokeFail(f"protocolVersion mismatch: {init.get('protocolVersion')}")
    if not init.get("capabilities", {}).get("tools"):
        raise SmokeFail("initialize did not advertise tools capability")
    log.append(f"initialize: PASS (server {init['serverInfo']['name']} v{init['serverInfo']['version']})")

    s.notify("notifications/initialized")

    # tools/list
    lst = _assert_no_error(s.request("tools/list"), "tools/list")
    tools = lst.get("tools") or []
    names = sorted(t["name"] for t in tools)
    if len(names) != 14:
        raise SmokeFail(f"expected 14 tools, got {len(names)}: {names}")
    log.append(f"tools/list: PASS (14 tools: {', '.join(names)})")

    # kit_health
    payload = _tool_payload(_assert_no_error(
        s.request("tools/call", {"name": "kit_health", "arguments": {}}),
        "kit_health",
    ))
    _assert_success(payload, "kit_health")
    if not payload.get("state_dir_present"):
        raise SmokeFail("kit_health: state_dir_present is False")
    log.append(f"kit_health: PASS (state_dir={payload['state_dir']})")

    # kit_status (read-only render)
    payload = _tool_payload(_assert_no_error(
        s.request("tools/call", {"name": "kit_status", "arguments": {}}),
        "kit_status",
    ))
    _assert_success(payload, "kit_status")
    if "# KIT — morning brief" not in payload.get("markdown", ""):
        raise SmokeFail("kit_status: missing brief header in markdown")
    log.append("kit_status: PASS")

    # kit_register_workspace
    payload = _tool_payload(_assert_no_error(
        s.request("tools/call", {"name": "kit_register_workspace", "arguments": {
            "path": "/tmp/kit-smoke-target", "id": "smoke-target", "tags": ["smoke"],
        }}),
        "kit_register_workspace",
    ))
    _assert_success(payload, "kit_register_workspace")
    if payload["workspace_id"] != "smoke-target":
        raise SmokeFail(f"kit_register_workspace returned wrong id: {payload}")
    log.append("kit_register_workspace: PASS")

    # kit_task_create
    payload = _tool_payload(_assert_no_error(
        s.request("tools/call", {"name": "kit_task_create", "arguments": {
            "title": "smoke task #1",
            "workspace_id": "smoke-target",
            "priority": 5,
            "due_at": "2099-12-31T23:59:59Z",
            "notes": "smoke",
        }}),
        "kit_task_create",
    ))
    _assert_success(payload, "kit_task_create")
    if not isinstance(payload.get("task_id"), int) or payload["task_id"] <= 0:
        raise SmokeFail(f"kit_task_create returned bad task_id: {payload}")
    task_id = payload["task_id"]
    log.append(f"kit_task_create: PASS (task_id={task_id})")

    # kit_task_list
    payload = _tool_payload(_assert_no_error(
        s.request("tools/call", {"name": "kit_task_list", "arguments": {
            "workspace_id": "smoke-target",
        }}),
        "kit_task_list",
    ))
    _assert_success(payload, "kit_task_list")
    if payload["count"] < 1:
        raise SmokeFail(f"kit_task_list: expected ≥ 1 task, got {payload['count']}")
    log.append(f"kit_task_list: PASS (count={payload['count']})")

    # kit_task_update
    payload = _tool_payload(_assert_no_error(
        s.request("tools/call", {"name": "kit_task_update", "arguments": {
            "task_id": task_id, "status": "in_progress",
        }}),
        "kit_task_update",
    ))
    _assert_success(payload, "kit_task_update")
    log.append(f"kit_task_update: PASS (task#{task_id} → in_progress)")

    # kit_queue_prompt
    payload = _tool_payload(_assert_no_error(
        s.request("tools/call", {"name": "kit_queue_prompt", "arguments": {
            "target_workspace": "smoke-target",
            "target_persona": "bob",
            "subject": "smoke delegation",
            "body_md": "# smoke\n\nDo the smoke test thing.",
            "priority": "normal",
            "expires_after_h": 4,
        }}),
        "kit_queue_prompt",
    ))
    _assert_success(payload, "kit_queue_prompt")
    if "outbox" not in payload.get("prompt_path", ""):
        raise SmokeFail(f"kit_queue_prompt: bad prompt_path {payload}")
    log.append(f"kit_queue_prompt: PASS ({Path(payload['prompt_path']).name})")

    # kit_outbox_show
    payload = _tool_payload(_assert_no_error(
        s.request("tools/call", {"name": "kit_outbox_show", "arguments": {
            "target_workspace": "smoke-target",
        }}),
        "kit_outbox_show",
    ))
    _assert_success(payload, "kit_outbox_show")
    if payload["count"] < 1:
        raise SmokeFail("kit_outbox_show: expected ≥ 1 prompt")
    log.append(f"kit_outbox_show: PASS (count={payload['count']})")

    # Plant an escalation file so kit_inbox_list / _resolve have something to find.
    state_dir = Path(s.env["PERSONAL_OS_HOME"])
    src_inbox = state_dir / "inbox" / "smoke-source"
    src_inbox.mkdir(parents=True, exist_ok=True)
    esc_file = src_inbox / "20990101T120000-001.json"
    esc_file.write_text(json.dumps({
        "version": 1,
        "from_workspace": "smoke-source",
        "from_persona": "bob",
        "created_at": "2099-01-01T12:00:00Z",
        "priority": "high",
        "expires_after_h": 24,
        "subject": "smoke escalation",
        "body_md": "# smoke\n\nNeeds answer.",
    }, indent=2), encoding="utf-8")

    # kit_inbox_list
    payload = _tool_payload(_assert_no_error(
        s.request("tools/call", {"name": "kit_inbox_list", "arguments": {}}),
        "kit_inbox_list",
    ))
    _assert_success(payload, "kit_inbox_list")
    if payload["count"] < 1:
        raise SmokeFail("kit_inbox_list: expected ≥ 1 escalation")
    log.append(f"kit_inbox_list: PASS (count={payload['count']})")

    # kit_inbox_resolve
    payload = _tool_payload(_assert_no_error(
        s.request("tools/call", {"name": "kit_inbox_resolve", "arguments": {
            "escalation_id": "20990101T120000-001",
            "decision": "yes",
            "note": "smoke approved",
        }}),
        "kit_inbox_resolve",
    ))
    _assert_success(payload, "kit_inbox_resolve")
    log.append("kit_inbox_resolve: PASS")

    # kit_note_preference — sandboxed by HOME override to keep the test
    # from touching the real ~/wiki-local/personal.
    payload = _tool_payload(_assert_no_error(
        s.request("tools/call", {"name": "kit_note_preference", "arguments": {
            "category": "smoke-test",
            "value": "I like terse smoke output.",
            "why": "Smoke test happy path.",
        }}),
        "kit_note_preference",
    ))
    _assert_success(payload, "kit_note_preference")
    log.append(f"kit_note_preference: PASS (profile={Path(payload['profile_path']).name})")

    # kit_scaffold_project
    scaffold_dir = state_dir / "smoke-scaffold-target"
    if scaffold_dir.exists():
        import shutil
        shutil.rmtree(scaffold_dir)
    payload = _tool_payload(_assert_no_error(
        s.request("tools/call", {"name": "kit_scaffold_project", "arguments": {
            "target_dir": str(scaffold_dir),
            "project_name": "smoke-scaffold",
            "brief": "Smoke-test scaffolding.",
        }}),
        "kit_scaffold_project",
    ))
    _assert_success(payload, "kit_scaffold_project")
    if payload["files_count"] < 5:
        raise SmokeFail(f"kit_scaffold_project: expected ≥ 5 files, got {payload['files_count']}")
    log.append(f"kit_scaffold_project: PASS ({payload['files_count']} files)")

    # kit_refresh
    payload = _tool_payload(_assert_no_error(
        s.request("tools/call", {"name": "kit_refresh", "arguments": {}}),
        "kit_refresh",
    ))
    _assert_success(payload, "kit_refresh")
    if not Path(payload["brief_path"]).exists():
        raise SmokeFail(f"kit_refresh: brief_path missing {payload['brief_path']}")
    log.append(f"kit_refresh: PASS (bytes_written={payload['bytes_written']})")

    # kit_resume
    payload = _tool_payload(_assert_no_error(
        s.request("tools/call", {"name": "kit_resume", "arguments": {}}),
        "kit_resume",
    ))
    _assert_success(payload, "kit_resume")
    if not isinstance(payload.get("resume"), dict):
        raise SmokeFail(f"kit_resume: missing resume dict {payload}")
    log.append("kit_resume: PASS")

    # shutdown
    _assert_no_error(s.request("shutdown"), "shutdown")
    log.append("shutdown: PASS")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="KIT v0.1 smoke runner.")
    parser.add_argument("--server-path", type=Path,
                        default=Path(__file__).resolve().parent / "personal_os_server.py")
    parser.add_argument("--state-dir", type=Path,
                        help="state dir (defaults to a tempdir per run)")
    parser.add_argument("--timeout-s", type=int, default=_DEFAULT_TIMEOUT_S)
    parser.add_argument("--keep", action="store_true",
                        help="don't delete the sandbox state dir on exit")
    args = parser.parse_args(argv)

    tmpdir_obj: tempfile.TemporaryDirectory[str] | None = None
    if args.state_dir is None:
        tmpdir_obj = tempfile.TemporaryDirectory(prefix="kit-smoke-")
        state_dir = Path(tmpdir_obj.name)
    else:
        state_dir = args.state_dir.expanduser().resolve()
        state_dir.mkdir(parents=True, exist_ok=True)

    workspace_root = state_dir / "workspace"
    workspace_root.mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    env["PERSONAL_OS_HOME"] = str(state_dir)
    env["PERSONAL_OS_WORKSPACE_ROOT"] = str(workspace_root)
    # Sandbox the personalization wiki — kit_note_preference writes to a
    # path relative to $HOME, so we redirect $HOME to keep real state clean.
    env["HOME"] = str(state_dir)
    # Force the SERVER child's own stdio to UTF-8 so its ensure_ascii=False
    # JSON-RPC is emitted as UTF-8 regardless of the host locale (Windows
    # cp1252 + Python 3.14). This is the write half; ServerProc's Popen
    # encoding="utf-8" is the read half. Both are required to close the seam.
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"

    log: list[str] = []
    started_at = time.monotonic()
    rc = 0
    server_exit = -1
    try:
        s = ServerProc(args.server_path, env, sys.executable)
        s.start()
        try:
            exercise_all_tools(s, log=log)
        finally:
            server_exit = s.close()
    except SmokeFail as e:
        log.append(f"FAIL: {e}")
        rc = 2

    elapsed = time.monotonic() - started_at
    print("# KIT smoke run\n")
    print(f"server exit:  {server_exit}")
    print(f"elapsed:      {elapsed:.2f}s")
    print(f"state dir:    {state_dir}")
    print()
    for line in log:
        print(f"  {line}")
    print()
    if rc == 0 and server_exit != 0:
        print(f"WARNING: server exited with {server_exit}")
        rc = 3

    if tmpdir_obj and not args.keep:
        tmpdir_obj.cleanup()

    if elapsed > 60:
        print(f"WARNING: smoke exceeded 60s budget ({elapsed:.1f}s)")
    print("\nstatus:", "PASS" if rc == 0 else "FAIL")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
