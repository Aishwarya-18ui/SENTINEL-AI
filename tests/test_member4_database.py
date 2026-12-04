"""Unit tests for Member 4 SQLite database layer (database.db & database.repository)."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from database.db import init_db, reset_db
from database.repository import SentinelRepository


class TestMember4Database(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "test_sentinel.db"
        init_db(self.db_path)
        self.repo = SentinelRepository(db_path=self.db_path)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_ticket_crud_and_filtering(self) -> None:
        t1 = self.repo.create_ticket(
            title="Redis memory critical",
            description="OOM command not allowed",
            service="redis-cache",
            severity="HIGH",
            priority="P2",
        )
        t2 = self.repo.create_ticket(
            title="Payment 5xx spike",
            description="v2.14.0 returning 500",
            service="payment-api",
            severity="CRITICAL",
            priority="P1",
            status="AWAITING_APPROVAL",
        )

        self.assertEqual(t1["ticket_id"], "INC-001")
        self.assertEqual(t2["ticket_id"], "INC-002")

        all_tickets = self.repo.list_tickets()
        self.assertEqual(len(all_tickets), 2)

        critical = self.repo.list_tickets(severity="CRITICAL")
        self.assertEqual(len(critical), 1)
        self.assertEqual(critical[0]["ticket_id"], "INC-002")

        updated = self.repo.update_ticket(
            "INC-001",
            status="RESOLVED",
            matched_runbook_id="RB-001",
            runbook_score=0.91,
            root_cause="Unbounded key growth",
        )
        self.assertIsNotNone(updated)
        self.assertEqual(updated["status"], "RESOLVED")
        self.assertIsNotNone(updated["resolved_at"])
        self.assertEqual(updated["matched_runbook_id"], "RB-001")

    def test_execution_logs_approvals_audit_and_dashboard_counts(self) -> None:
        ticket = self.repo.create_ticket(
            title="Disk full",
            description="ENOSPC on log-storage-node",
            service="log-storage-node",
            severity="CRITICAL",
            priority="P1",
        )
        tid = ticket["ticket_id"]

        self.repo.add_execution_log(
            tid,
            {
                "tool": "prune_disk_archives",
                "params": {"service": "log-storage-node", "force": True},
                "risk_level": "HIGH",
                "status": "AWAITING_APPROVAL",
                "approval": {"approval_id": "APR-12345678"},
                "execution_log": ["Paused for approval"],
            },
            step_index=0,
        )
        logs = self.repo.get_execution_logs(tid)
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["approval_id"], "APR-12345678")

        self.repo.upsert_approval(
            {
                "approval_id": "APR-12345678",
                "ticket_id": tid,
                "tool_name": "prune_disk_archives",
                "params": {"service": "log-storage-node", "force": True},
                "risk_level": "HIGH",
                "reason": "Destructive delete",
                "requested_by": "sentinel-agent",
                "status": "PENDING",
            },
            runbook_id="RB-006",
        )
        pending = self.repo.list_approvals(status="PENDING")
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["runbook_id"], "RB-006")

        self.repo.add_audit_entry(
            event="APPROVAL_REQUESTED",
            ticket_id=tid,
            approval_id="APR-12345678",
            tool_name="prune_disk_archives",
            actor="sentinel-agent",
            status="PENDING",
            comment="Needs operator review",
        )
        audit = self.repo.get_audit_log(ticket_id=tid)
        self.assertEqual(len(audit), 1)

        counts = self.repo.get_dashboard_counts()
        self.assertEqual(counts["total_tickets"], 1)
        self.assertEqual(counts["pending_approvals"], 1)
        self.assertEqual(counts["total_executions"], 1)

        reset_db(self.db_path)
        self.assertEqual(self.repo.list_tickets(), [])
        self.assertEqual(self.repo.list_approvals(), [])
        self.assertEqual(self.repo.get_audit_log(), [])
