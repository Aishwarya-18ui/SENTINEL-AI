"""End-to-end verification tests for Member 2 (RAG & Runbook Execution Engine)."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agent.approval import (
    ApprovalStatus,
    approve_request,
    get_audit_log,
    list_pending_approvals,
    reject_request,
    reset_approvals,
)
from agent.executor import execute_approved_action, execute_plan, execute_tool
from agent.tools import TOOL_REGISTRY, get_infra_state, reset_infra_state
from rag.rag_engine import get_runbook_by_id, list_all_runbooks, reload_runbooks, retrieve_runbook


class TestMember2RAGAndExecution(unittest.TestCase):
    def setUp(self) -> None:
        reset_infra_state()
        reset_approvals()

    def test_all_10_runbooks_loaded_and_valid(self) -> None:
        runbooks = list_all_runbooks()
        self.assertEqual(len(runbooks), 10)
        expected_ids = {f"RB-{i:03d}" for i in range(1, 11)}
        self.assertEqual({rb["id"] for rb in runbooks}, expected_ids)

        for rb in runbooks:
            self.assertTrue(rb["title"])
            self.assertTrue(rb["service"])
            self.assertTrue(rb["recommended_tools"])
            for tool_name in rb["recommended_tools"]:
                self.assertIn(
                    tool_name,
                    TOOL_REGISTRY,
                    f"Runbook {rb['id']} references unknown tool '{tool_name}'",
                )

        rb1 = get_runbook_by_id("RB-001")
        self.assertIsNotNone(rb1)
        self.assertEqual(rb1["service"], "redis-cache")

    def test_tool_registry_has_at_least_12_tools(self) -> None:
        self.assertGreaterEqual(len(TOOL_REGISTRY), 12)

    def test_rag_retrieval_matches_all_10_incident_scenarios(self) -> None:
        scenarios = [
            ("OOM command not allowed when used memory > maxmemory on redis-cache", "RB-001"),
            ("FATAL: sorry, too many clients already on postgres connection pool", "RB-002"),
            ("HTTP 502 Bad Gateway upstream prematurely closed connection on api-gateway", "RB-003"),
            ("Kubernetes pod CrashLoopBackOff exit code 137 on checkout-service", "RB-004"),
            ("x509: certificate has expired or expires in 2 days on ingress-tls", "RB-005"),
            ("No space left on device ENOSPC disk usage 95% on log-storage-node", "RB-006"),
            ("Kafka consumer group lag exceeded 50000 messages on orders.events", "RB-007"),
            ("auth-service p99 latency exceeds 1200ms with 93% CPU saturation", "RB-008"),
            ("5xx error rate spiked immediately after v2.14.0 deployment on payment-api", "RB-009"),
            ("Temporary failure in name resolution EAI_AGAIN NXDOMAIN in coredns", "RB-010"),
        ]
        for query, expected_id in scenarios:
            matches = retrieve_runbook(query, top_k=3)
            self.assertTrue(matches, f"No matches returned for query: {query}")
            self.assertEqual(
                matches[0]["id"],
                expected_id,
                f"Expected {expected_id} as top match for '{query}', got {matches[0]['id']}",
            )

    def test_safe_remediation_and_verification_across_low_medium_scenarios(self) -> None:
        safe_cases = [
            ("flush_redis_expired_keys", {"service": "redis-cache"}, "RB-001"),
            ("reset_db_connection_pool", {"service": "postgres-primary", "terminate_idle": True}, "RB-002"),
            ("restart_service", {"service": "api-gateway", "graceful": True}, "RB-003"),
            ("restart_k8s_pod", {"service": "checkout-service", "namespace": "production"}, "RB-004"),
            ("renew_ssl_certificate", {"service": "ingress-tls", "domain": "api.sentinel.internal"}, "RB-005"),
            ("rebalance_kafka_consumers", {"service": "kafka-orders-consumer", "topic": "orders.events"}, "RB-007"),
            ("scale_service_replicas", {"service": "auth-service", "target_replicas": 6}, "RB-008"),
            ("flush_dns_cache", {"service": "coredns"}, "RB-010"),
        ]

        for tool_name, params, rb_id in safe_cases:
            res = execute_tool(tool_name, params=params, ticket_id=f"INC-{rb_id}", runbook_id=rb_id)
            self.assertEqual(res["status"], "EXECUTED", f"{tool_name} failed: {res}")
            self.assertIsNotNone(res["verification"])
            self.assertTrue(
                res["verification"]["verified"],
                f"Verification failed for {params['service']}: {res['verification']}",
            )
            self.assertEqual(get_infra_state(params["service"])["status"], "HEALTHY")

    def test_high_risk_rollback_requires_approval_and_executes_when_approved(self) -> None:
        # Step 1: Attempt HIGH-risk rollback without approval -> must pause
        paused = execute_tool(
            "rollback_deployment",
            params={"service": "payment-api", "target_version": "v2.13.9"},
            ticket_id="INC-009",
            runbook_id="RB-009",
        )
        self.assertEqual(paused["status"], "AWAITING_APPROVAL")
        self.assertIsNotNone(paused["approval"])
        approval_id = paused["approval"]["approval_id"]

        # Verify state was NOT mutated yet
        self.assertEqual(get_infra_state("payment-api")["status"], "CRITICAL")
        self.assertEqual(get_infra_state("payment-api")["version"], "v2.14.0")
        self.assertEqual(len(list_pending_approvals("INC-009")), 1)

        # Step 2: Operator approves and resumes execution
        approved = approve_request(approval_id, reviewer="lead-sre", comment="Verified bad release")
        self.assertEqual(approved["status"], ApprovalStatus.APPROVED)

        executed = execute_approved_action(approval_id, runbook_id="RB-009")
        self.assertEqual(executed["status"], "EXECUTED")
        self.assertTrue(executed["verification"]["verified"])
        self.assertEqual(get_infra_state("payment-api")["version"], "v2.13.9")
        self.assertEqual(get_infra_state("payment-api")["status"], "HEALTHY")

        audit = get_audit_log("INC-009")
        self.assertEqual([entry["event"] for entry in audit], ["APPROVAL_REQUESTED", "APPROVAL_GRANTED"])

    def test_high_risk_prune_disk_archives_blocked_when_rejected(self) -> None:
        paused = execute_tool(
            "prune_disk_archives",
            params={"service": "log-storage-node", "force": True},
            ticket_id="INC-006",
            runbook_id="RB-006",
        )
        self.assertEqual(paused["status"], "AWAITING_APPROVAL")
        approval_id = paused["approval"]["approval_id"]

        rejected = reject_request(approval_id, reviewer="sec-ops", reason="Need backup first")
        self.assertEqual(rejected["status"], ApprovalStatus.REJECTED)

        blocked = execute_approved_action(approval_id, runbook_id="RB-006")
        self.assertEqual(blocked["status"], "REJECTED")
        self.assertEqual(get_infra_state("log-storage-node")["status"], "CRITICAL")

    def test_parameter_validation_and_unknown_tool_errors(self) -> None:
        unknown = execute_tool("non_existent_tool", params={"service": "redis-cache"})
        self.assertEqual(unknown["status"], "FAILED")

        missing = execute_tool("check_service_health", params={})
        self.assertEqual(missing["status"], "FAILED")

        extra = execute_tool("check_service_health", params={"service": "redis-cache", "bad": 1})
        self.assertEqual(extra["status"], "FAILED")

    def test_llm_stringified_parameter_coercion(self) -> None:
        scaled = execute_tool(
            "scale_service_replicas",
            params={"service": "auth-service", "target_replicas": "6"},
            ticket_id="INC-COERCE-1",
        )
        self.assertEqual(scaled["status"], "EXECUTED")
        self.assertEqual(get_infra_state("auth-service")["replicas"], 6)

        db_reset = execute_tool(
            "reset_db_connection_pool",
            params={"service": "postgres-primary", "terminate_idle": "true"},
            ticket_id="INC-COERCE-2",
        )
        self.assertEqual(db_reset["status"], "EXECUTED")
        self.assertEqual(get_infra_state("postgres-primary")["idle_in_transaction"], 0)

        bad_int = execute_tool(
            "scale_service_replicas",
            params={"service": "auth-service", "target_replicas": "six"},
        )
        self.assertEqual(bad_int["status"], "FAILED")

        bad_bool = execute_tool(
            "restart_service",
            params={"service": "api-gateway", "graceful": "maybe"},
        )
        self.assertEqual(bad_bool["status"], "FAILED")

    def test_short_noisy_alert_retrieval(self) -> None:
        noisy_alerts = [
            ("[ALERT] redis cache OOM maxmemory", "RB-001"),
            ("[P1] postgres too many clients", "RB-002"),
            ("[WARN] 502 bad gateway nginx", "RB-003"),
            ("pod CrashLoopBackOff oomkilled", "RB-004"),
            ("ssl cert expired x509", "RB-005"),
            ("disk full ENOSPC /var/log", "RB-006"),
            ("kafka consumer lag high", "RB-007"),
            ("auth jwt latency spike cpu", "RB-008"),
            ("bad deployment rollback v2.14", "RB-009"),
            ("coredns NXDOMAIN dns timeout", "RB-010"),
        ]
        for alert_text, expected_id in noisy_alerts:
            matches = retrieve_runbook(alert_text, top_k=1)
            self.assertEqual(
                matches[0]["id"],
                expected_id,
                f"Expected {expected_id} for noisy alert '{alert_text}', got {matches[0]['id']}",
            )

    def test_multistep_diagnostic_remediation_and_reset(self) -> None:
        diag = execute_tool("check_pod_logs", params={"service": "checkout-service", "tail_lines": "10"})
        self.assertEqual(diag["status"], "EXECUTED")
        self.assertIsNone(diag["verification"])

        rem = execute_tool("restart_k8s_pod", params={"service": "checkout-service"}, runbook_id="RB-004")
        self.assertEqual(rem["status"], "EXECUTED")
        self.assertTrue(rem["verification"]["verified"])
        self.assertEqual(get_infra_state("checkout-service")["status"], "HEALTHY")

        reset_infra_state()
        self.assertEqual(get_infra_state("checkout-service")["status"], "CRASHLOOP")

    def test_execute_plan_and_reload_runbooks(self) -> None:
        engine = reload_runbooks()
        self.assertEqual(len(engine.list_all_runbooks()), 10)

        plan_ok = execute_plan(
            steps=[
                {"tool_name": "check_service_health", "params": {"service": "redis-cache"}},
                {"tool_name": "flush_redis_expired_keys", "params": {"service": "redis-cache"}},
            ],
            ticket_id="INC-PLAN-1",
            runbook_id="RB-001",
        )
        self.assertEqual(plan_ok["status"], "EXECUTED")
        self.assertEqual(plan_ok["steps_completed"], 2)
        self.assertTrue(plan_ok["final_verification"]["verified"])

        plan_gated = execute_plan(
            steps=[
                {"tool_name": "check_pod_logs", "params": {"service": "payment-api"}},
                {"tool_name": "rollback_deployment", "params": {"service": "payment-api", "target_version": "v2.13.9"}},
            ],
            ticket_id="INC-PLAN-2",
            runbook_id="RB-009",
        )
        self.assertEqual(plan_gated["status"], "AWAITING_APPROVAL")
        self.assertEqual(plan_gated["steps_completed"], 1)
        self.assertIsNotNone(plan_gated["pending_approval"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
