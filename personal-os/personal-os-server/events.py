"""events-log — append-only events.jsonl writer.

One JSON object per line; closed-set action enum; durable flush+fsync after
each line so partial writes can only ever truncate the trailing line (which
the reader tolerates).

Spec contract: docs/kit-functional-spec.md §events.jsonl action vocabulary.
"""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Closed-set action vocabulary from spec §events.jsonl.
ALLOWED_ACTIONS: frozenset[str] = frozenset({
    "session_start",
    "session_end",
    "task_create",
    "task_update",
    "task_delete",
    "scaffold_project",
    "queue_prompt",
    "consume_prompt",
    "inbox_resolve",
    "note_preference",
    "confirm_preference",
    "decline_preference",
    "delegate_foundry_tool",
    "register_workspace",
    "enumerate_personas",
    "refresh_brief",
    "resume_session",
})


class EventLogError(ValueError):
    """Raised when an event payload is malformed."""


class EventLog:
    """Append-only JSONL event log.

    Thread-safe via an internal lock. Each append performs a single
    `write` + `flush` + `os.fsync` cycle so a crash in the middle of a
    line at worst truncates that line.
    """

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        # touch the file
        if not self.path.exists():
            self.path.touch()

    @staticmethod
    def _now_iso() -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"

    def append(
        self,
        action: str,
        *,
        session_id: str,
        actor: str = "kit",
        args: dict[str, Any] | None = None,
        result: str = "",
    ) -> str:
        """Append one event. Returns the synthetic event_id ('evt-<n>').

        Raises EventLogError if `action` is not in ALLOWED_ACTIONS.
        """
        if action not in ALLOWED_ACTIONS:
            raise EventLogError(
                f"unknown event action {action!r}; expected one of "
                f"{sorted(ALLOWED_ACTIONS)}"
            )

        record: dict[str, Any] = {
            "ts": self._now_iso(),
            "session_id": session_id,
            "actor": actor,
            "action": action,
            "args": args or {},
            "result": result,
        }

        line = json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n"

        with self._lock:
            # 'a' mode: writes are atomic up to PIPE_BUF on POSIX; we still
            # flush + fsync to make survival across a crash explicit.
            with self.path.open("a", encoding="utf-8") as fp:
                fp.write(line)
                fp.flush()
                try:
                    os.fsync(fp.fileno())
                except OSError:
                    # fsync isn't supported on every filesystem; flush is
                    # still durable enough for v0.1.
                    pass

        # event_id is the byte offset of the line in the file (deterministic,
        # monotonic, and human-greppable). The first event_id is '0'.
        try:
            size = self.path.stat().st_size
        except OSError:
            size = 0
        return f"evt-{size - len(line.encode('utf-8'))}"

    def tail(self, n: int = 50) -> list[dict[str, Any]]:
        """Return the last `n` parseable JSON records.

        Tolerates a truncated trailing line (a crash mid-write).
        """
        if not self.path.exists():
            return []
        # naive impl — fine for v0.1 (events.jsonl grows ≪ 1MB/month)
        try:
            with self.path.open("r", encoding="utf-8") as fp:
                lines = fp.readlines()
        except OSError:
            return []
        out: list[dict[str, Any]] = []
        for line in lines[-n:]:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                # tolerate trailing junk
                continue
        return out
