"""Repository layer for SQLite CRUD operations on tickets, executions, approvals, and audit logs."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any

from database.db import db_session, get_db_path, init_db


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _dumps(value: Any) -> str | None:
    if value is None:
        return None
    return json.dumps(value)


def _loads(value: str | None, default: Any = None) -> Any:
    if value is None or value == "":
        return default
    return json.loads(value)


def _row_to_ticket(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "ticket_id": row["ticket_id"],
        "title": row["title"],
        "description": row["description"],
        "service": row["service"],
        "category": row["category"],
        "severity": row["severity"],
        "priority": row["priority"],
        "status": row["status"],
        "source": row["source"],
        "reported_by": row["reported_by"],
        "root_cause": row["root_cause"],
        "matched_runbook_id": row["matched_runbook_id"],
        "runbook_score": row["runbook_score"],
        "ai_analysis": _loads(row["ai_analysis_json"]),
        "remediation_plan": _loads(row["remediation_plan_json"]),
        "verification_result": _loads(row["verification_result_json"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "resolved_at": row["resolved_at"],
    }


def _row_to_execution(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "ticket_id": row["ticket_id"],
        "step_index": row["step_index"],
        "tool_name": row["tool_name"],
        "params": _loads(row["params_json"], {}),
        "risk_level": row["risk_level"],
        "status": row["status"],
        "tool_result": _loads(row["tool_result_json"]),
        "verification": _loads(row["verification_json"]),
        "execution_log": _loads(row["execution_log_json"], []),
        "error": row["error"],
        "approval_id": row["approval_id"],
        "created_at": row["created_at"],
    }


def _row_to_approval(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "approval_id": row["approval_id"],
        "ticket_id": row["ticket_id"],
        "tool_name": row["tool_name"],
        "params": _loads(row["params_json"], {}),
        "risk_level": row["risk_level"],
        "reason": row["reason"],
        "requested_by": row["requested_by"],
        "status": row["status"],
        "reviewer": row["reviewer"],
        "decision_comment": row["decision_comment"],
        "plan_hash": row["plan_hash"],
        "consumed": bool(row["consumed"]),
        "runbook_id": row["runbook_id"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _row_to_audit(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "event": row["event"],
        "ticket_id": row["ticket_id"],
        "approval_id": row["approval_id"],
        "tool_name": row["tool_name"],
        "actor": row["actor"],
        "status": row["status"],
        "comment": row["comment"],
        "details": _loads(row["details_json"]),
        "timestamp": row["timestamp"],
    }


class SentinelRepository:
    """Data access layer for SENTINEL AI persisted state."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = db_path
        init_db(self.db_path)

    def _resolved_path(self) -> Path:
        return get_db_path(self.db_path)

    # ------------------------------------------------------------------
    # Tickets
    # ------------------------------------------------------------------
    def create_ticket(
        self,
        title: str,
        description: str,
        service: str | None = None,
        category: str | None = None,
        severity: str = "MEDIUM",
        priority: str = "P3",
        status: str = "OPEN",
        source: str = "manual",
        reported_by: str = "sre-operator",
        ticket_id: str | None = None,
    ) -> dict[str, Any]:
        now = _utc_now()
        with db_session(self._resolved_path()) as conn:
            if ticket_id is None:
                row = conn.execute("SELECT COALESCE(MAX(seq), 0) + 1 AS next_seq FROM tickets;").fetchone()
                next_seq = int(row["next_seq"])
                resolved_id = f"INC-{next_seq:03d}"
                # Ensure uniqueness if custom INC-NNN IDs were inserted
                while conn.execute(
                    "SELECT 1 FROM tickets WHERE ticket_id = ?;", (resolved_id,)
                ).fetchone():
                    next_seq += 1
                    resolved_id = f"INC-{next_seq:03d}"
            else:
                resolved_id = ticket_id

            conn.execute(
                """
                INSERT INTO tickets (
                    ticket_id, title, description, service, category, severity,
                    priority, status, source, reported_by, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    resolved_id,
                    title,
                    description,
                    service,
                    category,
                    severity.upper(),
                    priority.upper(),
                    status.upper(),
                    source,
                    reported_by,
                    now,
                    now,
                ),
            )
            created = conn.execute(
                "SELECT * FROM tickets WHERE ticket_id = ?;", (resolved_id,)
            ).fetchone()
            return _row_to_ticket(created)

    def get_ticket(self, ticket_id: str) -> dict[str, Any] | None:
        with db_session(self._resolved_path()) as conn:
            row = conn.execute(
                "SELECT * FROM tickets WHERE ticket_id = ?;", (ticket_id,)
            ).fetchone()
            return _row_to_ticket(row) if row else None

    def list_tickets(
        self,
        status: str | None = None,
        severity: str | None = None,
        service: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if status:
            clauses.append("status = ?")
            params.append(status.upper())
        if severity:
            clauses.append("severity = ?")
            params.append(severity.upper())
        if service:
            clauses.append("service = ?")
            params.append(service)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT * FROM tickets
            {where_sql}
            ORDER BY seq DESC
            LIMIT ? OFFSET ?;
        """
        params.extend([limit, offset])
        with db_session(self._resolved_path()) as conn:
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [_row_to_ticket(r) for r in rows]

    def update_ticket(self, ticket_id: str, **fields: Any) -> dict[str, Any] | None:
        allowed_scalar = {
            "title",
            "description",
            "service",
            "category",
            "severity",
            "priority",
            "status",
            "root_cause",
            "matched_runbook_id",
            "runbook_score",
            "resolved_at",
        }
        allowed_json = {
            "ai_analysis": "ai_analysis_json",
            "remediation_plan": "remediation_plan_json",
            "verification_result": "verification_result_json",
        }

        updates: list[str] = []
        params: list[Any] = []
        for key, value in fields.items():
            if key in allowed_scalar:
                if key in {"severity", "priority", "status"} and isinstance(value, str):
                    value = value.upper()
                updates.append(f"{key} = ?")
                params.append(value)
            elif key in allowed_json:
                updates.append(f"{allowed_json[key]} = ?")
                params.append(_dumps(value))

        if not updates:
            return self.get_ticket(ticket_id)

        now = _utc_now()
        if fields.get("status") and str(fields["status"]).upper() == "RESOLVED" and "resolved_at" not in fields:
            updates.append("resolved_at = ?")
            params.append(now)

        updates.append("updated_at = ?")
        params.append(now)
        params.append(ticket_id)

        with db_session(self._resolved_path()) as conn:
            cur = conn.execute(
                f"UPDATE tickets SET {', '.join(updates)} WHERE ticket_id = ?;",
                tuple(params),
            )
            if cur.rowcount == 0:
                return None
            row = conn.execute(
                "SELECT * FROM tickets WHERE ticket_id = ?;", (ticket_id,)
            ).fetchone()
            return _row_to_ticket(row) if row else None

    # ------------------------------------------------------------------
    # Execution logs
    # ------------------------------------------------------------------
    def add_execution_log(
        self,
        ticket_id: str,
        action_result: dict[str, Any],
        step_index: int = 0,
    ) -> dict[str, Any]:
        now = action_result.get("timestamp") or _utc_now()
        approval = action_result.get("approval") or {}
        approval_id = approval.get("approval_id")
        with db_session(self._resolved_path()) as conn:
            cur = conn.execute(
                """
                INSERT INTO execution_logs (
                    ticket_id, step_index, tool_name, params_json, risk_level,
                    status, tool_result_json, verification_json, execution_log_json,
                    error, approval_id, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    ticket_id,
                    step_index,
                    action_result.get("tool") or "",
                    _dumps(action_result.get("params") or {}),
                    action_result.get("risk_level") or "UNKNOWN",
                    action_result.get("status") or "UNKNOWN",
                    _dumps(action_result.get("tool_result")),
                    _dumps(action_result.get("verification")),
                    _dumps(action_result.get("execution_log") or []),
                    action_result.get("error"),
                    approval_id,
                    now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM execution_logs WHERE id = ?;", (cur.lastrowid,)
            ).fetchone()
            return _row_to_execution(row)

    def get_execution_logs(self, ticket_id: str) -> list[dict[str, Any]]:
        with db_session(self._resolved_path()) as conn:
            rows = conn.execute(
                "SELECT * FROM execution_logs WHERE ticket_id = ? ORDER BY id ASC;",
                (ticket_id,),
            ).fetchall()
            return [_row_to_execution(r) for r in rows]

    # ------------------------------------------------------------------
    # Approvals
    # ------------------------------------------------------------------
    def upsert_approval(
        self, record: dict[str, Any], runbook_id: str | None = None
    ) -> dict[str, Any]:
        now = _utc_now()
        with db_session(self._resolved_path()) as conn:
            existing = conn.execute(
                "SELECT runbook_id FROM approvals WHERE approval_id = ?;",
                (record["approval_id"],),
            ).fetchone()
            resolved_runbook_id = runbook_id if runbook_id is not None else (
                existing["runbook_id"] if existing else None
            )
            conn.execute(
                """
                INSERT INTO approvals (
                    approval_id, ticket_id, tool_name, params_json, risk_level,
                    reason, requested_by, status, reviewer, decision_comment,
                    plan_hash, consumed, runbook_id, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(approval_id) DO UPDATE SET
                    status = excluded.status,
                    reviewer = excluded.reviewer,
                    decision_comment = excluded.decision_comment,
                    plan_hash = COALESCE(excluded.plan_hash, approvals.plan_hash),
                    consumed = MAX(approvals.consumed, excluded.consumed),
                    runbook_id = COALESCE(excluded.runbook_id, approvals.runbook_id),
                    updated_at = excluded.updated_at;
                """,
                (
                    record["approval_id"],
                    record["ticket_id"],
                    record["tool_name"],
                    _dumps(record.get("params") or {}),
                    record.get("risk_level", "HIGH"),
                    record.get("reason", ""),
                    record.get("requested_by", "sentinel-agent"),
                    record["status"],
                    record.get("reviewer"),
                    record.get("decision_comment"),
                    record.get("plan_hash"),
                    int(bool(record.get("consumed", False))),
                    resolved_runbook_id,
                    record.get("created_at") or now,
                    record.get("updated_at") or now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM approvals WHERE approval_id = ?;",
                (record["approval_id"],),
            ).fetchone()
            return _row_to_approval(row)

    def get_approval(self, approval_id: str) -> dict[str, Any] | None:
        with db_session(self._resolved_path()) as conn:
            row = conn.execute(
                "SELECT * FROM approvals WHERE approval_id = ?;", (approval_id,)
            ).fetchone()
            return _row_to_approval(row) if row else None

    def list_approvals(
        self, status: str | None = None, ticket_id: str | None = None
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if status:
            clauses.append("status = ?")
            params.append(status.upper())
        if ticket_id:
            clauses.append("ticket_id = ?")
            params.append(ticket_id)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM approvals {where_sql} ORDER BY created_at DESC;"
        with db_session(self._resolved_path()) as conn:
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [_row_to_approval(r) for r in rows]

    # ------------------------------------------------------------------
    # Audit log
    # ------------------------------------------------------------------
    def add_audit_entry(
        self,
        event: str,
        ticket_id: str | None = None,
        approval_id: str | None = None,
        tool_name: str | None = None,
        actor: str = "system",
        status: str | None = None,
        comment: str | None = None,
        details: dict[str, Any] | None = None,
        timestamp: str | None = None,
    ) -> dict[str, Any]:
        ts = timestamp or _utc_now()
        with db_session(self._resolved_path()) as conn:
            cur = conn.execute(
                """
                INSERT INTO audit_logs (
                    event, ticket_id, approval_id, tool_name, actor,
                    status, comment, details_json, timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    event,
                    ticket_id,
                    approval_id,
                    tool_name,
                    actor,
                    status,
                    comment,
                    _dumps(details),
                    ts,
                ),
            )
            row = conn.execute(
                "SELECT * FROM audit_logs WHERE id = ?;", (cur.lastrowid,)
            ).fetchone()
            return _row_to_audit(row)

    def get_audit_log(
        self, ticket_id: str | None = None, limit: int = 200
    ) -> list[dict[str, Any]]:
        with db_session(self._resolved_path()) as conn:
            if ticket_id:
                rows = conn.execute(
                    "SELECT * FROM audit_logs WHERE ticket_id = ? ORDER BY id DESC LIMIT ?;",
                    (ticket_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?;",
                    (limit,),
                ).fetchall()
            return [_row_to_audit(r) for r in rows]

    # ------------------------------------------------------------------
    # Dashboard summary counts
    # ------------------------------------------------------------------
    def get_dashboard_counts(self) -> dict[str, Any]:
        with db_session(self._resolved_path()) as conn:
            total = conn.execute("SELECT COUNT(*) FROM tickets;").fetchone()[0]
            by_status = {
                row["status"]: row["cnt"]
                for row in conn.execute(
                    "SELECT status, COUNT(*) AS cnt FROM tickets GROUP BY status;"
                ).fetchall()
            }
            by_severity = {
                row["severity"]: row["cnt"]
                for row in conn.execute(
                    "SELECT severity, COUNT(*) AS cnt FROM tickets GROUP BY severity;"
                ).fetchall()
            }
            pending_approvals = conn.execute(
                "SELECT COUNT(*) FROM approvals WHERE status = 'PENDING';"
            ).fetchone()[0]
            total_executions = conn.execute(
                "SELECT COUNT(*) FROM execution_logs;"
            ).fetchone()[0]
            return {
                "total_tickets": total,
                "tickets_by_status": by_status,
                "tickets_by_severity": by_severity,
                "pending_approvals": pending_approvals,
                "total_executions": total_executions,
            }
