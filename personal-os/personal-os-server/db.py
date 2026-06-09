"""kit-db — SQLite WAL store for KIT.

Owns the schema (tasks, sessions, delegations, personas). Every write goes
through a process-wide threading.Lock to enforce the single-writer invariant
even if MCP becomes async in v0.2.

PRAGMAs set on every open:
    journal_mode = WAL
    busy_timeout = 5000
    user_version = 1
    foreign_keys = ON

Spec contract: docs/kit-functional-spec.md §State & persistence → kit.db schema.
"""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path
from typing import Any, Iterable

SCHEMA_VERSION = 1

# DDL statements executed (idempotently) on every open. CREATE TABLE IF NOT
# EXISTS keeps re-opens cheap; the index DDLs follow the same pattern.
SCHEMA_DDL: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS tasks (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        workspace_id  TEXT,
        title         TEXT NOT NULL,
        status        TEXT NOT NULL CHECK(status IN
            ('pending','in_progress','blocked','done','cancelled')),
        priority      INTEGER DEFAULT 0,
        due_at        TEXT,
        source        TEXT,
        source_ref    TEXT,
        notes         TEXT,
        created_at    TEXT NOT NULL,
        updated_at    TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status)",
    "CREATE INDEX IF NOT EXISTS idx_tasks_workspace ON tasks(workspace_id)",
    "CREATE INDEX IF NOT EXISTS idx_tasks_due ON tasks(due_at)",
    """
    CREATE TABLE IF NOT EXISTS sessions (
        id              TEXT PRIMARY KEY,
        started_at      TEXT NOT NULL,
        ended_at        TEXT,
        brief_path      TEXT,
        scratchpad_path TEXT,
        ended_reason    TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS delegations (
        id               INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id       TEXT,
        target_workspace TEXT NOT NULL,
        target_persona   TEXT,
        prompt_path      TEXT NOT NULL,
        queued_at        TEXT NOT NULL,
        consumed_at      TEXT,
        resolution       TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS personas (
        workspace_id    TEXT NOT NULL,
        persona_name    TEXT NOT NULL,
        agent_file_path TEXT NOT NULL,
        last_seen       TEXT NOT NULL,
        PRIMARY KEY (workspace_id, persona_name)
    )
    """,
)


class KitDB:
    """Thin SQLite wrapper with WAL + a process-wide write lock.

    Connection-per-call is intentional — SQLite WAL handles concurrent
    readers and serializes writers via OS file locks; the in-process
    threading.Lock layers on top so writes are deterministic from KIT's
    perspective even when MCP becomes async.
    """

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        # process-wide write lock; readers don't need it (WAL is concurrent-safe)
        self._write_lock = threading.Lock()
        self._initialize()

    # ------------------------------------------------------------------ open

    def _connect(self) -> sqlite3.Connection:
        """Open a fresh connection with all required PRAGMAs."""
        conn = sqlite3.connect(
            str(self.db_path),
            timeout=5.0,
            isolation_level=None,  # we manage transactions explicitly
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=5000")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
        return conn

    def _initialize(self) -> None:
        with self._write_lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                for ddl in SCHEMA_DDL:
                    conn.execute(ddl)
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
            finally:
                conn.close()

    # ------------------------------------------------------------- read API

    def query(self, sql: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
        """Run a read query and return rows as dicts."""
        conn = self._connect()
        try:
            cur = conn.execute(sql, tuple(params))
            return [dict(r) for r in cur.fetchall()]
        finally:
            conn.close()

    def query_one(self, sql: str, params: Iterable[Any] = ()) -> dict[str, Any] | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    # ------------------------------------------------------------- write API

    def execute(self, sql: str, params: Iterable[Any] = ()) -> int:
        """Run a write SQL statement under the lock. Returns lastrowid."""
        with self._write_lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                cur = conn.execute(sql, tuple(params))
                last = cur.lastrowid
                conn.execute("COMMIT")
                return int(last) if last is not None else 0
            except Exception:
                conn.execute("ROLLBACK")
                raise
            finally:
                conn.close()

    def executemany(self, sql: str, seq_of_params: Iterable[Iterable[Any]]) -> int:
        """Bulk write under the lock. Returns the row count."""
        with self._write_lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                cur = conn.executemany(sql, [tuple(p) for p in seq_of_params])
                rc = cur.rowcount
                conn.execute("COMMIT")
                return int(rc) if rc is not None else 0
            except Exception:
                conn.execute("ROLLBACK")
                raise
            finally:
                conn.close()

    # ----------------------------------------------------------- diagnostics

    def pragma(self, name: str) -> Any:
        conn = self._connect()
        try:
            cur = conn.execute(f"PRAGMA {name}")
            row = cur.fetchone()
            return row[0] if row else None
        finally:
            conn.close()
