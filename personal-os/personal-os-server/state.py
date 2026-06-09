"""session-state — atomic last-session.json + per-session scratchpad.

`last-session.json` is rewritten via tempfile + os.replace on every KIT tool
call. A crash between tempfile creation and rename leaves the previous file
intact.

Scratchpad is a plain markdown file under `state/scratchpad/<sid>.md`.
Appends are line-buffered.

Spec contract: docs/kit-functional-spec.md §last-session.json shape and
§Pillar E — Resilience.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# How recent the previous session must be (in hours) for the morning brief to
# emit a "Resuming from" section. Anything older than this looks like a fresh
# day, not a recovery.
RESUME_WINDOW_HOURS = 8


class SessionState:
    """Read/write the last-session.json checkpoint atomically.

    All writes serialize through an internal lock so concurrent tool calls
    don't race on the temp filename.
    """

    def __init__(self, state_dir: str | Path) -> None:
        self.state_dir = Path(state_dir)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.scratchpad_dir = self.state_dir / "scratchpad"
        self.scratchpad_dir.mkdir(parents=True, exist_ok=True)
        self.checkpoint_path = self.state_dir / "last-session.json"
        self._lock = threading.Lock()

    # ----------------------------------------------------------- write API

    def write_checkpoint(self, record: dict[str, Any]) -> Path:
        """Atomically rewrite last-session.json with `record`.

        Returns the final path. Raises OSError on rename failure.
        """
        with self._lock:
            # NB: delete=False — we move it ourselves via os.replace.
            fd, tmp_name = tempfile.mkstemp(
                prefix="last-session.",
                suffix=".tmp",
                dir=str(self.state_dir),
            )
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fp:
                    json.dump(record, fp, ensure_ascii=False, indent=2, sort_keys=True)
                    fp.flush()
                    try:
                        os.fsync(fp.fileno())
                    except OSError:
                        pass
                os.replace(tmp_name, self.checkpoint_path)
            except Exception:
                # best-effort cleanup of the tempfile on failure
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
                raise
        return self.checkpoint_path

    def read_checkpoint(self) -> dict[str, Any] | None:
        """Return the parsed last-session.json or None if missing/unparseable."""
        if not self.checkpoint_path.exists():
            return None
        try:
            with self.checkpoint_path.open("r", encoding="utf-8") as fp:
                return json.load(fp)
        except (OSError, json.JSONDecodeError):
            return None

    # -------------------------------------------------------- scratchpad API

    def scratchpad_path(self, session_id: str) -> Path:
        return self.scratchpad_dir / f"{session_id}.md"

    def append_scratchpad(self, session_id: str, text: str) -> Path:
        """Append a markdown chunk to the per-session scratchpad."""
        path = self.scratchpad_path(session_id)
        with self._lock:
            with path.open("a", encoding="utf-8") as fp:
                if not text.endswith("\n"):
                    text = text + "\n"
                fp.write(text)
                fp.flush()
        return path

    # --------------------------------------------------------- resume helper

    def resume_summary(
        self,
        *,
        window_hours: int = RESUME_WINDOW_HOURS,
    ) -> dict[str, Any] | None:
        """Return a structured 'where you left off' snapshot.

        Returns None when no checkpoint exists, or when the checkpoint is
        older than `window_hours` (we treat that as a fresh-day session
        start, not a recovery).
        """
        rec = self.read_checkpoint()
        if not rec:
            return None
        last_at = rec.get("last_action_at")
        if not isinstance(last_at, str):
            return None
        try:
            last_dt = datetime.fromisoformat(last_at.replace("Z", "+00:00"))
        except ValueError:
            return None
        now = datetime.now(timezone.utc)
        if now - last_dt > timedelta(hours=window_hours):
            return None
        focus = rec.get("current_focus") or {}
        return {
            "session_id": rec.get("session_id", ""),
            "last_action_at": last_at,
            "last_action": rec.get("last_action", ""),
            "focus_summary": focus.get("summary", ""),
            "focus_task_id": focus.get("task_id"),
            "focus_workspace": focus.get("workspace", ""),
            "scratchpad_path": rec.get("scratchpad_path", ""),
            "recent_events": rec.get("recent_events", []),
        }
