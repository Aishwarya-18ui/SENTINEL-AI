"""Regression tests for P0 UI/API fixes and P1 safety, classifier, planner, and token gate."""

from __future__ import annotations

import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agent.approval import approve_request, compute_plan_hash, reset_approvals
from agent.executor import execute_tool
from agent.tools import TOOL_REGISTRY, get_infra_state, reset_infra_state
from ai_engine.classifier import classify_incident, detect_priority
from ai_engine.planner import create_action_plan
from backend.services.integration import SentinelOrchestrator
from database.db import init_db
from database.repository import SentinelRepository
from frontend.services.analytics import (
    build_incident_context_and_options,
    compute_incident_trend,
    filter_incidents,
)
from rag.rag_engine import get_runbook_by_id
from frontend.services.client import BackendAPIError, SentinelClient


class TestP0ClientAndAnalytics(unittest.TestCase):
    def setUp(self) -> None:
        reset_infra_state()
        reset_approvals()
        self.state = SimpleNamespace(incidents=[], logs=[], counter=4600)

    def test_auto_execute_off_does_not_remediate_standalone(self) -> None:
        client = SentinelClient(self.state, standalone_mode=True)
        out = client.create_and_triage_incident(
            title="Redis OOM",
            description="OOM command not allowed when used memory > maxmemory",
            service="redis-cache",
            severity="HIGH",
            auto_execute=False,
        )
        self.assertIsNone(out["execution"])
        self.assertEqual(out["ticket"]["Status"], "IN_PROGRESS")
        self.assertEqual(get_infra_state("redis-cache")["status"], "DEGRADED")

    def test_backend_create_and_triage_runs_triage_once_and_honors_auto_execute(self) -> None:
        calls: list[tuple[str, str, dict]] = []

        def fake_http(method, path, payload=None, **kwargs):
            calls.append((method, path, payload or {}))
            if path == "/health":
                return {"status": "ok"}
            if path == "/api/tickets" and method == "POST":
                return {"ticket_id": "INC-9001"}
            if path == "/api/tickets/INC-9001/triage":
                return {
                    "ticket_id": "INC-9001",
                    "title": "Redis OOM",
                    "service": "redis-cache",
                    "status": "IN_PROGRESS",
                    "execution_logs": [],
                }
            return {}

        with patch("frontend.services.client._http_json", side_effect=fake_http):
            client = SentinelClient(self.state, standalone_mode=False)
            client.create_and_triage_incident(
                title="Redis OOM",
                description="OOM on redis-cache",
                service="redis-cache",
                auto_execute=False,
            )

        post_calls = [(m, p, body) for m, p, body in calls if m == "POST"]
        self.assertEqual(len(post_calls), 2)
        self.assertEqual(post_calls[0][1], "/api/tickets")
        self.assertFalse(post_calls[0][2]["auto_triage"])
        self.assertFalse(post_calls[0][2]["auto_execute"])
        self.assertEqual(post_calls[1][1], "/api/tickets/INC-9001/triage")
        self.assertFalse(post_calls[1][2]["auto_execute"])

    def test_backend_runbook_search_returns_list_from_matches_envelope(self) -> None:
        def fake_http(method, path, payload=None, **kwargs):
            if path == "/health":
                return {"status": "ok"}
            if path == "/api/runbooks/search":
                return {"count": 1, "matches": [{"id": "RB-001", "title": "Redis OOM"}]}
            if path == "/api/runbooks":
                return {"count": 1, "runbooks": [{"id": "RB-001", "title": "Redis OOM"}]}
            return {}

        with patch("frontend.services.client._http_json", side_effect=fake_http):
            client = SentinelClient(self.state, standalone_mode=False)
            search_res = client.get_runbooks(query="redis")
            all_res = client.get_runbooks(query="")
        self.assertIsInstance(search_res, list)
        self.assertEqual(search_res[0]["id"], "RB-001")
        self.assertIsInstance(all_res, list)
        self.assertEqual(all_res[0]["id"], "RB-001")

        with patch(
            "frontend.services.client._http_json",
            side_effect=lambda m, p, payload=None, **kw: {"status": "ok"} if p == "/health" else {"count": 0, "matches": []},
        ):
            client = SentinelClient(self.state, standalone_mode=False)
            empty_res = client.get_runbooks(query="nonexistent")
        self.assertEqual(empty_res, [])

    def test_backend_mutation_error_is_surfaced_not_silently_fallback(self) -> None:
        def fake_http(method, path, payload=None, **kwargs):
            if path == "/health":
                return {"status": "ok"}
            raise BackendAPIError("Backend HTTP 500 on POST /api/tickets")

        with patch("frontend.services.client._http_json", side_effect=fake_http):
            client = SentinelClient(self.state, standalone_mode=False)
            with self.assertRaises(BackendAPIError):
                client.create_and_triage_incident("Test", "Test desc")
        self.assertEqual(len(self.state.incidents), 0)

    def test_trend_chart_uses_real_timestamps_and_handles_empty(self) -> None:
        self.assertEqual(compute_incident_trend([]), [])
        sample_only = [{"ID": "INC-1", "Created": "Sample (09:45 AM)", "Status": "OPEN"}]
        self.assertEqual(compute_incident_trend(sample_only), [])

        real = [
            {
                "ID": "INC-1",
                "Created": "2026-12-04T10:00:00+00:00",
                "Status": "RESOLVED",
                "resolved_at": "2026-12-06T08:00:00+00:00",
            },
            {"ID": "INC-2", "Created": "2026-12-04T11:00:00+00:00", "Status": "OPEN"},
            {
                "ID": "INC-3",
                "Created": "2026-12-05T09:00:00+00:00",
                "Status": "RESOLVED",
                "resolved_at": "2026-12-05T10:00:00+00:00",
            },
        ]
        trend = compute_incident_trend(real)
        lookup = {(r["Day"], r["Type"]): r["Count"] for r in trend}
        self.assertEqual(lookup[("2026-12-04", "Opened")], 2)
        self.assertEqual(lookup[("2026-12-04", "Resolved")], 0)
        self.assertEqual(lookup[("2026-12-05", "Opened")], 1)
        self.assertEqual(lookup[("2026-12-05", "Resolved")], 1)
        self.assertEqual(lookup[("2026-12-06", "Opened")], 0)
        self.assertEqual(lookup[("2026-12-06", "Resolved")], 1)

    def test_incident_context_and_remediation_approaches(self) -> None:
        rb6 = get_runbook_by_id("RB-006")
        ctx = build_incident_context_and_options(
            ticket={"ID": "INC-6", "Service": "log-storage-node"},
            runbook=rb6,
            service_state=get_infra_state("log-storage-node"),
            tool_registry=TOOL_REGISTRY,
        )
        self.assertEqual(ctx["service"], "log-storage-node")
        self.assertTrue(ctx["root_cause"])
        self.assertTrue(ctx["symptoms"])
        self.assertTrue(ctx["telemetry"])
        tool_names = [o["tool_name"] for o in ctx["options"]]
        self.assertEqual(tool_names, ["check_service_health", "clear_temp_logs", "prune_disk_archives"])
        self.assertEqual(ctx["options"][-1]["risk_level"], "HIGH")
        self.assertIn("Approval", ctx["options"][-1]["tier_label"])

    def test_filter_incidents_handles_all_statuses_whitespace_and_fields(self) -> None:
        sample = [
            {"ID": "INC-1", "Title": "Redis OOM", "Service": "redis-cache", "Category": "Cache", "Priority": "High", "Status": "RESOLVED", "Runbook": "RB-001", "Description": "maxmemory"},
            {"ID": "INC-2", "Title": "Payment 5xx", "Service": "payment-api", "Category": "Deployment", "Priority": "Critical", "Status": "REJECTED", "Runbook": "RB-009", "Description": "v2.14.0"},
            {"ID": "INC-3", "Title": "Pool full", "Service": "postgres-primary", "Category": "Database", "Priority": "Critical", "Status": "IN_PROGRESS", "Runbook": "RB-002", "Description": "too many clients"},
        ]
        self.assertEqual(len(filter_incidents(sample, status="REJECTED")), 1)
        self.assertEqual(len(filter_incidents(sample, status="IN_PROGRESS")), 1)
        self.assertEqual(filter_incidents(sample, search="  rb-001 ")[0]["ID"], "INC-1")
        self.assertEqual(filter_incidents(sample, search="too many clients")[0]["ID"], "INC-3")
        self.assertEqual(len(filter_incidents(sample, severity="CRITICAL")), 2)

    def test_backend_execution_result_is_normalized_for_ui(self) -> None:
        def fake_http(method, path, payload=None, **kwargs):
            if path == "/health":
                return {"status": "ok"}
            if path == "/api/tickets":
                return {"ticket_id": "INC-9002"}
            if path == "/api/tickets/INC-9002/triage":
                return {
                    "ticket_id": "INC-9002",
                    "execution_logs": [
                        {
                            "status": "EXECUTED",
                            "tool_name": "flush_redis_expired_keys",
                            "verification": {"verified": True},
                        }
                    ],
                }
            return {}

        with patch("frontend.services.client._http_json", side_effect=fake_http):
            client = SentinelClient(self.state, standalone_mode=False)
            result = client.create_and_triage_incident(
                "Redis OOM", "OOM on redis-cache", service="redis-cache", auto_execute=True
            )["execution"]
        self.assertEqual(result["tool"], "flush_redis_expired_keys")
        self.assertTrue(result["verification"]["verified"])


class TestP1SafetyAndClassifier(unittest.TestCase):
    def setUp(self) -> None:
        reset_infra_state()
        reset_approvals()

    def test_classifier_table_and_false_positive_protection(self) -> None:
        cases = [
            ("Something happened earlier today", "UNKNOWN", True, "LOW"),
            ("No oom and no packet loss observed", "UNKNOWN", True, "LOW"),
            ("PostgreSQL fatal too many clients in connection pool", "DATABASE", False, "CRITICAL"),
            ("Redis OOM command not allowed when used memory > maxmemory", "SERVER", False, "HIGH"),
            ("HTTP 5xx spike on checkout service", "APPLICATION", False, "CRITICAL"),
            ("Kafka consumer lag exceeded threshold", "APPLICATION", False, "HIGH"),
            ("Elevated network packet loss on core switch", "NETWORK", False, "LOW"),
        ]
        for text, expected_cat, expected_review, expected_prio in cases:
            cls = classify_incident(text)
            prio = detect_priority(text)
            self.assertEqual(cls["category"], expected_cat, f"Failed category for: {text}")
            self.assertEqual(cls["needs_human_review"], expected_review, f"Failed review for: {text}")
            self.assertEqual(prio, expected_prio, f"Failed priority for: {text}")

    def test_planner_validates_executable_steps_and_keeps_rationale_separate(self) -> None:
        plan = create_action_plan(
            {"category": "SERVER", "diagnosis": "Redis OOM", "needs_human_review": False},
            executable_steps=[
                {"tool_name": "flush_redis_expired_keys", "params": {"service": "redis-cache"}},
                {"tool_name": "unsafe_nonexistent_tool", "params": {"service": "redis-cache"}},
            ],
        )
        self.assertEqual(len(plan["executable_steps"]), 1)
        self.assertEqual(plan["executable_steps"][0]["tool_name"], "flush_redis_expired_keys")
        self.assertTrue(all(not step["executable"] for step in plan["steps"]))

    def test_human_review_policy_gate_blocks_remediation_before_approval(self) -> None:
        paused = execute_tool(
            "flush_redis_expired_keys",
            params={"service": "redis-cache"},
            ticket_id="INC-GATE-1",
            force_approval=True,
        )
        self.assertEqual(paused["status"], "AWAITING_APPROVAL")
        self.assertEqual(get_infra_state("redis-cache")["status"], "DEGRADED")

    def test_approval_binding_rejects_changed_parameters_and_replay(self) -> None:
        paused = execute_tool(
            "rollback_deployment",
            params={"service": "payment-api", "target_version": "v2.13.9"},
            ticket_id="INC-BIND-1",
        )
        aid = paused["approval"]["approval_id"]
        self.assertEqual(
            paused["approval"]["plan_hash"],
            compute_plan_hash("INC-BIND-1", "rollback_deployment", {"service": "payment-api", "target_version": "v2.13.9"}),
        )
        approve_request(aid, reviewer="lead-sre")

        # Tampered parameter -> must reject!
        tampered = execute_tool(
            "rollback_deployment",
            params={"service": "payment-api", "target_version": "v1.0.0"},
            ticket_id="INC-BIND-1",
            approval_id=aid,
        )
        self.assertEqual(tampered["status"], "FAILED")
        self.assertIn("Approval mismatch", tampered["error"])
        self.assertEqual(get_infra_state("payment-api")["status"], "CRITICAL")

        # Exact matching parameters -> executes once
        ok = execute_tool(
            "rollback_deployment",
            params={"service": "payment-api", "target_version": "v2.13.9"},
            ticket_id="INC-BIND-1",
            approval_id=aid,
        )
        self.assertEqual(ok["status"], "EXECUTED")

        # Replay of consumed approval -> must reject!
        replay = execute_tool(
            "rollback_deployment",
            params={"service": "payment-api", "target_version": "v2.13.9"},
            ticket_id="INC-BIND-1",
            approval_id=aid,
        )
        self.assertEqual(replay["status"], "FAILED")
        self.assertIn("consumed", replay["error"])

    def test_approved_action_replay_is_blocked_after_manager_reload(self) -> None:
        db_file = PROJECT_ROOT / "tests" / "_tmp_consumed_approval_test.db"
        if db_file.exists():
            db_file.unlink()
        try:
            repo = SentinelRepository(db_path=db_file)
            ticket = repo.create_ticket(
                title="Deployment rollback",
                description="Rollback payment-api to previous version",
                service="payment-api",
                severity="CRITICAL",
                priority="P1",
            )
            ticket_id = ticket["ticket_id"]
            first_orchestrator = SentinelOrchestrator(repo=repo)
            paused = first_orchestrator.execute_single_tool_for_ticket(
                ticket_id=ticket_id,
                tool_name="rollback_deployment",
                params={"service": "payment-api", "target_version": "v2.13.9"},
            )["execution"]
            self.assertEqual(paused["status"], "AWAITING_APPROVAL")
            approval_id = paused["approval"]["approval_id"]
            executed = first_orchestrator.approve_action(approval_id, reviewer="operator")
            self.assertEqual(executed["execution"]["status"], "EXECUTED")

            reset_approvals()  # Simulate process restart: in-memory approval state is gone.
            second_orchestrator = SentinelOrchestrator(repo=SentinelRepository(db_path=db_file))
            replay = second_orchestrator.execute_single_tool_for_ticket(
                ticket_id=ticket_id,
                tool_name="rollback_deployment",
                params={"service": "payment-api", "target_version": "v2.13.9"},
                approval_id=approval_id,
            )["execution"]
            self.assertEqual(replay["status"], "FAILED")
            self.assertIn("consumed", replay["error"])
        finally:
            reset_approvals()
            if db_file.exists():
                db_file.unlink()

    def test_orchestrator_enforces_human_review_on_unknown_incident(self) -> None:
        db_file = PROJECT_ROOT / "tests" / "_tmp_gate_test.db"
        if db_file.exists():
            db_file.unlink()
        try:
            init_db(db_file)
            repo = SentinelRepository(db_path=db_file)
            orch = SentinelOrchestrator(repo=repo)
            detail = orch.create_and_process_ticket(
                title="Something happened",
                description="Unrecognized anomaly on cache tier",
                service="redis-cache",
                auto_triage=True,
                auto_execute=True,
            )
            self.assertEqual(detail["status"], "AWAITING_APPROVAL")
            self.assertEqual(get_infra_state("redis-cache")["status"], "DEGRADED")
        finally:
            if db_file.exists():
                db_file.unlink()

    def test_api_token_dependency_enforced_when_configured(self) -> None:
        try:
            from fastapi import HTTPException
            from backend.dependencies import require_api_token
        except ImportError:
            self.skipTest("fastapi not installed in this environment")
            return

        with patch.dict(os.environ, {"SENTINEL_API_TOKEN": "secret-demo-token"}):
            with self.assertRaises(HTTPException) as ctx:
                require_api_token(x_sentinel_token="wrong")
            self.assertEqual(ctx.exception.status_code, 401)
            require_api_token(x_sentinel_token="secret-demo-token")

    def test_ticket_create_and_triage_routes_require_token_when_configured(self) -> None:
        try:
            from fastapi.testclient import TestClient
            from backend.main import create_app
        except ImportError:
            self.skipTest("FastAPI/httpx not installed in this environment")
            return

        db_file = PROJECT_ROOT / "tests" / "_tmp_route_token_test.db"
        if db_file.exists():
            db_file.unlink()
        try:
            with patch.dict(os.environ, {"SENTINEL_API_TOKEN": "route-token"}):
                with TestClient(create_app(db_path=db_file)) as http:
                    payload = {
                        "title": "Redis OOM",
                        "description": "OOM on redis-cache",
                        "service": "redis-cache",
                        "auto_triage": True,
                        "auto_execute": True,
                    }
                    self.assertEqual(http.post("/api/tickets", json=payload).status_code, 401)
                    created = http.post(
                        "/api/tickets",
                        json=payload,
                        headers={"X-Sentinel-Token": "route-token"},
                    )
                    self.assertEqual(created.status_code, 200)
                    ticket_id = created.json()["ticket_id"]
                    self.assertEqual(http.post(f"/api/tickets/{ticket_id}/triage").status_code, 401)
                    self.assertEqual(
                        http.post(
                            f"/api/tickets/{ticket_id}/triage",
                            json={"auto_execute": False},
                            headers={"X-Sentinel-Token": "route-token"},
                        ).status_code,
                        200,
                    )
        finally:
            if db_file.exists():
                db_file.unlink()


if __name__ == "__main__":
    unittest.main(verbosity=2)
