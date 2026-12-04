"""Post-remediation health and metric verification checks against INFRA_STATE."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from agent.tools import INFRA_STATE


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def verify_remediation(
    service: str,
    expected_checks: dict[str, Any] | None = None,
    runbook_id: str | None = None,
) -> dict[str, Any]:
    """Verify that a service has recovered to healthy thresholds after remediation."""
    if service not in INFRA_STATE:
        return {
            "verified": False,
            "service": service,
            "runbook_id": runbook_id,
            "status": "UNKNOWN",
            "checks_passed": [],
            "checks_failed": [f"Service '{service}' not found in INFRA_STATE"],
            "metrics_snapshot": {},
            "timestamp": _utc_now(),
        }

    state = INFRA_STATE[service]
    passed: list[str] = []
    failed: list[str] = []

    if state.get("status") == "HEALTHY":
        passed.append("status == HEALTHY")
    else:
        failed.append(f"status is {state.get('status')} (expected HEALTHY)")

    if "memory_pct" in state:
        if state["memory_pct"] < 80.0:
            passed.append(f"memory_pct ({state['memory_pct']}%) < 80%")
        else:
            failed.append(f"memory_pct ({state['memory_pct']}%) >= 80%")

    if "disk_used_pct" in state:
        if state["disk_used_pct"] < 80.0:
            passed.append(f"disk_used_pct ({state['disk_used_pct']}%) < 80%")
        else:
            failed.append(f"disk_used_pct ({state['disk_used_pct']}%) >= 80%")

    if "connections_active" in state and "connections_max" in state:
        threshold = state["connections_max"] * 0.85
        if state["connections_active"] < threshold:
            passed.append(
                f"connections_active ({state['connections_active']}) < {threshold:.0f}"
            )
        else:
            failed.append(
                f"connections_active ({state['connections_active']}) >= {threshold:.0f}"
            )

    if "error_rate_5xx" in state:
        if state["error_rate_5xx"] < 1.0:
            passed.append(f"error_rate_5xx ({state['error_rate_5xx']}%) < 1.0%")
        else:
            failed.append(f"error_rate_5xx ({state['error_rate_5xx']}%) >= 1.0%")

    if "restart_count" in state:
        if state["restart_count"] == 0:
            passed.append("restart_count == 0")
        else:
            failed.append(f"restart_count ({state['restart_count']}) > 0")

    if "cert_days_remaining" in state:
        if state["cert_days_remaining"] > 30:
            passed.append(f"cert_days_remaining ({state['cert_days_remaining']}d) > 30d")
        else:
            failed.append(f"cert_days_remaining ({state['cert_days_remaining']}d) <= 30d")

    if "consumer_lag" in state:
        if state["consumer_lag"] < 100:
            passed.append(f"consumer_lag ({state['consumer_lag']}) < 100")
        else:
            failed.append(f"consumer_lag ({state['consumer_lag']}) >= 100")

    if "p99_latency_ms" in state:
        if state["p99_latency_ms"] < 250:
            passed.append(f"p99_latency_ms ({state['p99_latency_ms']}ms) < 250ms")
        else:
            failed.append(f"p99_latency_ms ({state['p99_latency_ms']}ms) >= 250ms")

    if "dns_error_rate" in state:
        if state["dns_error_rate"] < 0.5:
            passed.append(f"dns_error_rate ({state['dns_error_rate']}%) < 0.5%")
        else:
            failed.append(f"dns_error_rate ({state['dns_error_rate']}%) >= 0.5%")

    if expected_checks:
        for key, expected_val in expected_checks.items():
            actual_val = state.get(key)
            if actual_val == expected_val:
                passed.append(f"{key} == {expected_val}")
            else:
                failed.append(f"{key} is {actual_val} (expected {expected_val})")

    return {
        "verified": len(failed) == 0,
        "service": service,
        "runbook_id": runbook_id,
        "status": state.get("status", "UNKNOWN"),
        "checks_passed": passed,
        "checks_failed": failed,
        "metrics_snapshot": dict(state),
        "timestamp": _utc_now(),
    }
