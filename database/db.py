"""SQLite database connection management and schema initialization for SENTINEL AI."""

from __future__ import annotations

from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3
from typing import Iterator

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = PROJECT_ROOT / "sentinel_ai.db"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS tickets (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    service TEXT,
    category TEXT,
    severity TEXT NOT NULL DEFAULT 'MEDIUM',
    priority TEXT NOT NULL DEFAULT 'P3',
    status TEXT NOT NULL DEFAULT 'OPEN',
    source TEXT NOT NULL DEFAULT 'manual',
    reported_by TEXT NOT NULL DEFAULT 'sre-operator',
    root_cause TEXT,
    matched_runbook_id TEXT,
    runbook_score REAL,
    ai_analysis_json TEXT,
    remediation_plan_json TEXT,
    verification_result_json TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    resolved_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_tickets_status ON tickets(status);
CREATE INDEX IF NOT EXISTS idx_tickets_severity ON tickets(severity);
CREATE INDEX IF NOT EXISTS idx_tickets_service ON tickets(service);

CREATE TABLE IF NOT EXISTS execution_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id TEXT NOT NULL,
    step_index INTEGER NOT NULL DEFAULT 0,
    tool_name TEXT NOT NULL,
    params_json TEXT NOT NULL,
    risk_level TEXT NOT NULL,
    status TEXT NOT NULL,
    tool_result_json TEXT,
    verification_json TEXT,
    execution_log_json TEXT NOT NULL,
    error TEXT,
    approval_id TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (ticket_id) REFERENCES tickets(ticket_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_execution_logs_ticket ON execution_logs(ticket_id);

CREATE TABLE IF NOT EXISTS approvals (
    approval_id TEXT PRIMARY KEY,
    ticket_id TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    params_json TEXT NOT NULL,
    risk_level TEXT NOT NULL,
    reason TEXT NOT NULL,
    requested_by TEXT NOT NULL,
    status TEXT NOT NULL,
    reviewer TEXT,
    decision_comment TEXT,
    plan_hash TEXT,
    consumed INTEGER NOT NULL DEFAULT 0,
    runbook_id TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (ticket_id) REFERENCES tickets(ticket_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_approvals_status ON approvals(status);
CREATE INDEX IF NOT EXISTS idx_approvals_ticket ON approvals(ticket_id);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event TEXT NOT NULL,
    ticket_id TEXT,
    approval_id TEXT,
    tool_name TEXT,
    actor TEXT NOT NULL DEFAULT 'system',
    status TEXT,
    comment TEXT,
    details_json TEXT,
    timestamp TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_audit_logs_ticket ON audit_logs(ticket_id);
"""


def get_db_path(db_path: str | Path | None = None) -> Path:
    """Resolve the SQLite database file path from explicit arg, env var, or default."""
    if db_path is not None:
        return Path(db_path)
    env_path = os.environ.get("SENTINEL_DB_PATH")
    if env_path:
        return Path(env_path)
    return DEFAULT_DB_PATH


def get_connection(db_path: str | Path | None = None) -> sqlite3.Connection:
    """Open a configured SQLite connection with row dict access and foreign keys."""
    resolved = get_db_path(db_path)
    if str(resolved) != ":memory:":
        resolved.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(resolved), check_same_thread=False, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    if str(resolved) != ":memory:":
        conn.execute("PRAGMA journal_mode = WAL;")
    return conn


@contextmanager
def db_session(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    """Context-managed SQLite transaction that commits on success and rolls back on error."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: str | Path | None = None) -> Path:
    """Create all SENTINEL AI database tables and indexes if they do not exist."""
    resolved = get_db_path(db_path)
    with db_session(resolved) as conn:
        conn.executescript(SCHEMA_SQL)
        approval_columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(approvals);").fetchall()
        }
        if "plan_hash" not in approval_columns:
            conn.execute("ALTER TABLE approvals ADD COLUMN plan_hash TEXT;")
        if "consumed" not in approval_columns:
            conn.execute("ALTER TABLE approvals ADD COLUMN consumed INTEGER NOT NULL DEFAULT 0;")
    return resolved


def reset_db(db_path: str | Path | None = None) -> None:
    """Clear all rows from SENTINEL AI tables (primarily for testing and demo resets)."""
    resolved = get_db_path(db_path)
    init_db(resolved)
    with db_session(resolved) as conn:
        conn.execute("DELETE FROM execution_logs;")
        conn.execute("DELETE FROM approvals;")
        conn.execute("DELETE FROM audit_logs;")
        conn.execute("DELETE FROM tickets;")
        conn.execute("DELETE FROM sqlite_sequence;")
