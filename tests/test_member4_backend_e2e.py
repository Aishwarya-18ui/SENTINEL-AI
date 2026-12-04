"""End-to-end API & integration tests for Member 4 (FastAPI backend + SQLite + RAG + Agent)."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import types
import unittest

from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agent.approval import reset_approvals
from agent.tools import get_infra_state, reset_infra_state
from backend.main import create_app


class TestMember4BackendE2E(unittest.TestCase):
    def setUp(self) -> None:
        reset_infra_state()
        reset_approvals()
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "e2e_sentinel.db"
        self.app = create_app(db_path=self.db_path)
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.client.close()
        self._tmp.cleanup()

    def test_health_runbooks_tools_and_infra_endpoints(self) -> None:
        health = self.client.get("/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json()["status"], "ok")

        runbooks = self.client.get("/api/runbooks")
        self.assertEqual(runbooks.status_code, 200)
        self.assertEqual(runbooks.json()["count"], 10)

        rb_detail = self.client.get("/api/runbooks/RB-001")
        self.assertEqual(rb_detail.status_code, 200)
        self.assertEqual(rb_detail.json()["service"], "redis-cache")

        search = self.client.post(
            "/api/runbooks/search",
            json={"query": "OOM command not allowed maxmemory redis", "top_k": 3},
        )
        self.assertEqual(search.status_code, 200)
        self.assertEqual(search.json()["matches"][0]["id"], "RB-001")

        tools = self.client.get("/api/tools")
        self.assertEqual(tools.status_code, 200)
        self.assertGreaterEqual(tools.json()["count"], 12)

        infra = self.client.get("/api/infra/state")
        self.assertEqual(infra.status_code, 200)
        self.assertIn("redis-cache", infra.json()["services"])

    def test_safe_incident_auto_triage_execution_and_verification(self) -> None:
        scenarios = [
            {
                "title": "Redis OOM Alert",
                "description": "OOM command not allowed when used memory > maxmemory on redis-cache",
                "expected_rb": "RB-001",
                "expected_service": "redis-cache",
            },
            {
                "title": "Postgres Pool Exhausted",
                "description": "FATAL: sorry, too many clients already on postgres-primary",
                "expected_rb": "RB-002",
                "expected_service": "postgres-primary",
            },
            {
                "title": "CoreDNS Lookup Failures",
                "description": "Temporary failure in name resolution EAI_AGAIN in coredns",
                "expected_rb": "RB-010",
                "expected_service": "coredns",
            },
        ]

        for sc in scenarios:
            resp = self.client.post(
                "/api/tickets",
                json={
                    "title": sc["title"],
                    "description": sc["description"],
                    "source": "prometheus",
                    "reported_by": "alertmanager",
                },
            )
            self.assertEqual(resp.status_code, 201, resp.text)
            body = resp.json()
            self.assertEqual(body["matched_runbook_id"], sc["expected_rb"])
            self.assertEqual(body["service"], sc["expected_service"])
            self.assertEqual(body["status"], "RESOLVED")
            self.assertTrue(body["verification_result"]["verified"])
            self.assertGreaterEqual(len(body["execution_logs"]), 2)
            self.assertEqual(get_infra_state(sc["expected_service"])["status"], "HEALTHY")

        summary = self.client.get("/api/dashboard/summary")
        self.assertEqual(summary.status_code, 200)
        self.assertEqual(summary.json()["total_tickets"], 3)
        self.assertEqual(summary.json()["tickets_by_status"]["RESOLVED"], 3)

    def test_high_risk_rollback_approval_persists_across_restart_and_resolves(self) -> None:
        create_resp = self.client.post(
            "/api/tickets",
            json={
                "title": "Payment API 5xx surge after v2.14.0",
                "description": "5xx error rate spiked immediately after v2.14.0 deployment on payment-api",
                "service": "payment-api",
                "source": "datadog",
            },
        )
        self.assertEqual(create_resp.status_code, 201, create_resp.text)
        ticket = create_resp.json()
        tid = ticket["ticket_id"]
        self.assertEqual(ticket["matched_runbook_id"], "RB-009")
        self.assertEqual(ticket["status"], "AWAITING_APPROVAL")
        self.assertEqual(ticket["severity"], "CRITICAL")
        self.assertEqual(ticket["priority"], "P1")
        self.assertEqual(get_infra_state("payment-api")["status"], "CRITICAL")

        pending_resp = self.client.get("/api/approvals?status=PENDING")
        self.assertEqual(pending_resp.status_code, 200)
        approvals = pending_resp.json()["approvals"]
        self.assertEqual(len(approvals), 1)
        approval_id = approvals[0]["approval_id"]
        self.assertEqual(approvals[0]["tool_name"], "rollback_deployment")

        # Simulate backend restart clearing in-memory ApprovalManager state
        reset_approvals()

        approve_resp = self.client.post(
            f"/api/approvals/{approval_id}/approve",
            json={"reviewer": "sre-lead", "comment": "Approved rollback to v2.13.9"},
        )
        self.assertEqual(approve_resp.status_code, 200, approve_resp.text)
        approved_body = approve_resp.json()
        self.assertEqual(approved_body["approval"]["status"], "APPROVED")
        self.assertEqual(approved_body["execution"]["status"], "EXECUTED")
        self.assertTrue(approved_body["execution"]["verification"]["verified"])
        self.assertEqual(approved_body["ticket"]["status"], "RESOLVED")
        self.assertEqual(get_infra_state("payment-api")["version"], "v2.13.9")
        self.assertEqual(get_infra_state("payment-api")["status"], "HEALTHY")

        # Approving an already approved request returns 409 Conflict
        dup_resp = self.client.post(f"/api/approvals/{approval_id}/approve", json={})
        self.assertEqual(dup_resp.status_code, 409)

        audit_resp = self.client.get(f"/api/audit-log?ticket_id={tid}")
        self.assertEqual(audit_resp.status_code, 200)
        events = [e["event"] for e in audit_resp.json()["audit_log"]]
        self.assertIn("TICKET_CREATED", events)
        self.assertIn("APPROVAL_REQUESTED", events)
        self.assertIn("APPROVAL_GRANTED", events)
        self.assertIn("APPROVED_ACTION_EXECUTED", events)

    def test_high_risk_rejection_blocks_execution_and_updates_ticket(self) -> None:
        create_resp = self.client.post(
            "/api/tickets",
            json={
                "title": "Storage disk full",
                "description": "No space left on device on log-storage-node",
                "service": "log-storage-node",
                "auto_triage": True,
                "auto_execute": False,
            },
        )
        self.assertEqual(create_resp.status_code, 201)
        tid = create_resp.json()["ticket_id"]

        exec_resp = self.client.post(
            f"/api/tickets/{tid}/execute",
            json={
                "tool_name": "prune_disk_archives",
                "params": {"service": "log-storage-node", "force": True},
            },
        )
        self.assertEqual(exec_resp.status_code, 200)
        self.assertEqual(exec_resp.json()["execution"]["status"], "AWAITING_APPROVAL")
        approval_id = exec_resp.json()["execution"]["approval"]["approval_id"]

        reject_resp = self.client.post(
            f"/api/approvals/{approval_id}/reject",
            json={"reviewer": "sec-ops", "comment": "Archive backup required first"},
        )
        self.assertEqual(reject_resp.status_code, 200)
        self.assertEqual(reject_resp.json()["approval"]["status"], "REJECTED")
        self.assertEqual(reject_resp.json()["ticket"]["status"], "REJECTED")
        self.assertEqual(get_infra_state("log-storage-node")["status"], "CRITICAL")

    def test_member1_ai_engine_hook_integration(self) -> None:
        stub_pkg = types.ModuleType("ai_engine")
        stub_mod = types.ModuleType("ai_engine.ai_engine")

        def analyse_incident(description: str, observations: dict | None = None) -> dict:
            return {
                "incident": description,
                "category": "SERVER",
                "priority": "HIGH",
                "diagnosis": "CPU saturation on auth-service replicas",
                "evidence": [f"cpu_usage={observations.get('cpu_usage') if observations else 'n/a'}"],
                "confidence": 0.92,
                "needs_human_review": False,
                "action_plan": [{"step": 1, "action": "collect_system_metrics"}],
                "escalation_required": False,
            }

        stub_mod.analyse_incident = analyse_incident  # type: ignore[attr-defined]
        stub_pkg.ai_engine = stub_mod  # type: ignore[attr-defined]
        sys.modules["ai_engine"] = stub_pkg
        sys.modules["ai_engine.ai_engine"] = stub_mod
        try:
            resp = self.client.post(
                "/api/tickets",
                json={
                    "title": "Auth latency spike",
                    "description": "auth-service p99 latency > 1200ms with high CPU saturation",
                },
            )
            self.assertEqual(resp.status_code, 201)
            body = resp.json()
            self.assertEqual(body["ai_analysis"]["analysis_source"], "ai_engine")
            self.assertEqual(body["ai_analysis"]["confidence"], 0.92)
            self.assertEqual(body["root_cause"], "CPU saturation on auth-service replicas")
            self.assertEqual(body["matched_runbook_id"], "RB-008")
            self.assertEqual(body["status"], "RESOLVED")
            self.assertEqual(get_infra_state("auth-service")["replicas"], 6)
        finally:
            sys.modules.pop("ai_engine.ai_engine", None)
            sys.modules.pop("ai_engine", None)

    def test_demo_reset_and_not_found_handling(self) -> None:
        self.client.post(
            "/api/tickets",
            json={
                "title": "DNS issues",
                "description": "EAI_AGAIN in coredns",
            },
        )
        self.assertEqual(get_infra_state("coredns")["status"], "HEALTHY")

        reset_resp = self.client.post("/api/infra/reset?include_db=true")
        self.assertEqual(reset_resp.status_code, 200)
        self.assertTrue(reset_resp.json()["database_cleared"])
        self.assertEqual(get_infra_state("coredns")["status"], "DEGRADED")
        self.assertEqual(self.client.get("/api/tickets").json()["count"], 0)

        self.assertEqual(self.client.get("/api/tickets/INC-999").status_code, 404)
        self.assertEqual(self.client.get("/api/runbooks/RB-999").status_code, 404)
        self.assertEqual(self.client.get("/api/infra/state/unknown-svc").status_code, 404)
