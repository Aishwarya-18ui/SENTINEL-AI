"""Deterministic IT infrastructure state and SRE diagnostic/remediation tools."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from typing import Any, Callable


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


_INITIAL_INFRA_STATE: dict[str, dict[str, Any]] = {
    "redis-cache": {
        "status": "DEGRADED",
        "memory_pct": 96.4,
        "memory_limit_gb": 8,
        "evicted_keys_per_sec": 420,
        "cpu_pct": 48.0,
        "error_message": "OOM command not allowed when used memory > 'maxmemory'",
    },
    "postgres-primary": {
        "status": "CRITICAL",
        "connections_active": 198,
        "connections_max": 200,
        "idle_in_transaction": 64,
        "cpu_pct": 76.0,
        "error_message": "FATAL: sorry, too many clients already",
    },
    "api-gateway": {
        "status": "CRITICAL",
        "error_rate_5xx": 12.4,
        "cpu_pct": 68.0,
        "memory_pct": 71.0,
        "error_message": "upstream prematurely closed connection while reading response header",
    },
    "checkout-service": {
        "status": "CRASHLOOP",
        "restart_count": 7,
        "memory_pct": 94.0,
        "cpu_pct": 62.0,
        "pod_phase": "CrashLoopBackOff",
        "recent_logs": [
            "INFO Starting checkout-service v1.8.2",
            "WARN Memory pressure detected near cgroup limit",
            "ERROR fatal error: runtime: out of memory (exit code 137)",
        ],
    },
    "ingress-tls": {
        "status": "DEGRADED",
        "cert_days_remaining": 2,
        "domain": "api.sentinel.internal",
        "tls_handshake_errors": 35,
        "error_message": "x509: certificate expires in 2 days",
    },
    "log-storage-node": {
        "status": "CRITICAL",
        "disk_used_pct": 95.8,
        "temp_logs_gb": 18.5,
        "archives_gb": 42.0,
        "error_message": "OSError: [Errno 28] No space left on device",
    },
    "kafka-orders-consumer": {
        "status": "DEGRADED",
        "consumer_lag": 64200,
        "active_consumers": 3,
        "topic": "orders.events",
        "error_message": "Consumer group lag exceeded 50000 threshold",
    },
    "auth-service": {
        "status": "DEGRADED",
        "p99_latency_ms": 1480,
        "cpu_pct": 93.5,
        "replicas": 2,
        "error_message": "auth-service p99 latency > 1200ms",
    },
    "payment-api": {
        "status": "CRITICAL",
        "version": "v2.14.0",
        "previous_stable_version": "v2.13.9",
        "error_rate_5xx": 18.7,
        "recent_logs": [
            "INFO Booting payment-api v2.14.0",
            "ERROR KeyError: 'merchant_settlement_id' in /v1/payments/charge",
            "ERROR HTTP 500 Internal Server Error returned to gateway",
        ],
    },
    "coredns": {
        "status": "DEGRADED",
        "dns_error_rate": 8.2,
        "cache_entries": 14200,
        "cpu_pct": 54.0,
        "error_message": "Temporary failure in name resolution / EAI_AGAIN",
    },
}

def _copy_service_state(state: dict[str, Any]) -> dict[str, Any]:
    """Fast shallow-plus-list copy for flat service telemetry dicts."""
    copied = dict(state)
    if "recent_logs" in copied and isinstance(copied["recent_logs"], list):
        copied["recent_logs"] = list(copied["recent_logs"])
    return copied


INFRA_STATE: dict[str, dict[str, Any]] = {
    svc: _copy_service_state(state) for svc, state in _INITIAL_INFRA_STATE.items()
}


def reset_infra_state() -> dict[str, dict[str, Any]]:
    """Reset INFRA_STATE to the deterministic initial incident baseline."""
    INFRA_STATE.clear()
    INFRA_STATE.update(
        {svc: _copy_service_state(state) for svc, state in _INITIAL_INFRA_STATE.items()}
    )
    return INFRA_STATE


def get_infra_state(service: str | None = None) -> dict[str, Any]:
    """Return a copy of the current infrastructure state for one or all services."""
    if service is None:
        return {svc: _copy_service_state(state) for svc, state in INFRA_STATE.items()}
    if service not in INFRA_STATE:
        raise KeyError(f"Unknown service: '{service}'")
    return _copy_service_state(INFRA_STATE[service])


def _require_service(service: str) -> dict[str, Any]:
    if service not in INFRA_STATE:
        raise ValueError(
            f"Unknown service '{service}'. Available: {', '.join(sorted(INFRA_STATE))}"
        )
    return INFRA_STATE[service]


def check_service_health(service: str) -> dict[str, Any]:
    """Inspect current health status and telemetry metrics for a service."""
    state = _require_service(service)
    return {
        "success": True,
        "tool": "check_service_health",
        "service": service,
        "message": f"Health snapshot retrieved for {service} (status={state.get('status')}).",
        "metrics": deepcopy(state),
        "timestamp": _utc_now(),
    }


def check_pod_logs(service: str, tail_lines: int = 50) -> dict[str, Any]:
    """Retrieve recent container/pod log lines for a service."""
    state = _require_service(service)
    logs = state.get(
        "recent_logs",
        [f"INFO {service} status={state.get('status')} cpu={state.get('cpu_pct', 'n/a')}"],
    )
    return {
        "success": True,
        "tool": "check_pod_logs",
        "service": service,
        "message": f"Fetched last {min(tail_lines, len(logs))} log lines for {service}.",
        "logs": list(logs[-tail_lines:]),
        "timestamp": _utc_now(),
    }


def flush_redis_expired_keys(service: str = "redis-cache") -> dict[str, Any]:
    """Purge expired/stale keys from Redis to reclaim memory without dropping active data."""
    state = _require_service(service)
    before = deepcopy(state)
    state["memory_pct"] = round(max(42.0, state.get("memory_pct", 95.0) - 28.0), 1)
    state["evicted_keys_per_sec"] = 0
    state["status"] = "HEALTHY" if state["memory_pct"] < 80.0 else "DEGRADED"
    state.pop("error_message", None)
    return {
        "success": True,
        "tool": "flush_redis_expired_keys",
        "service": service,
        "message": f"Flushed expired keys on {service}; memory_pct={state['memory_pct']}%.",
        "before": before,
        "after": deepcopy(state),
        "timestamp": _utc_now(),
    }


def scale_redis_memory(service: str = "redis-cache", target_gb: int = 16) -> dict[str, Any]:
    """Increase Redis maxmemory ceiling to target_gb."""
    if target_gb <= 0:
        raise ValueError("target_gb must be a positive integer.")
    state = _require_service(service)
    before = deepcopy(state)
    current_gb = state.get("memory_limit_gb", 8)
    ratio = current_gb / max(target_gb, 1)
    state["memory_limit_gb"] = target_gb
    state["memory_pct"] = round(state.get("memory_pct", 90.0) * ratio, 1)
    state["evicted_keys_per_sec"] = 0
    state["status"] = "HEALTHY" if state["memory_pct"] < 80.0 else "DEGRADED"
    state.pop("error_message", None)
    return {
        "success": True,
        "tool": "scale_redis_memory",
        "service": service,
        "message": f"Scaled {service} memory limit from {current_gb}GB to {target_gb}GB.",
        "before": before,
        "after": deepcopy(state),
        "timestamp": _utc_now(),
    }


def reset_db_connection_pool(
    service: str = "postgres-primary", terminate_idle: bool = True
) -> dict[str, Any]:
    """Recycle database connection pool and optionally terminate idle-in-transaction sessions."""
    state = _require_service(service)
    before = deepcopy(state)
    if terminate_idle:
        state["idle_in_transaction"] = 0
        state["connections_active"] = 48
    else:
        state["connections_active"] = 95
    state["cpu_pct"] = 34.0
    state["status"] = "HEALTHY"
    state.pop("error_message", None)
    return {
        "success": True,
        "tool": "reset_db_connection_pool",
        "service": service,
        "message": (
            f"Reset connection pool on {service}; active connections reduced to "
            f"{state['connections_active']}/{state['connections_max']}."
        ),
        "before": before,
        "after": deepcopy(state),
        "timestamp": _utc_now(),
    }


def restart_service(service: str, graceful: bool = True) -> dict[str, Any]:
    """Perform a graceful or immediate service restart to clear wedged workers/sockets."""
    state = _require_service(service)
    before = deepcopy(state)
    state["status"] = "HEALTHY"
    if "error_rate_5xx" in state:
        state["error_rate_5xx"] = 0.2
    if "dns_error_rate" in state:
        state["dns_error_rate"] = 0.1
    if "cpu_pct" in state:
        state["cpu_pct"] = min(state["cpu_pct"], 35.0)
    state.pop("error_message", None)
    return {
        "success": True,
        "tool": "restart_service",
        "service": service,
        "message": f"Service {service} restarted (graceful={graceful}) and is now HEALTHY.",
        "before": before,
        "after": deepcopy(state),
        "timestamp": _utc_now(),
    }


def restart_k8s_pod(
    service: str = "checkout-service", namespace: str = "production"
) -> dict[str, Any]:
    """Delete stuck CrashLoopBackOff pod so ReplicaSet schedules a clean healthy pod."""
    state = _require_service(service)
    before = deepcopy(state)
    state["status"] = "HEALTHY"
    state["pod_phase"] = "Running"
    state["restart_count"] = 0
    state["memory_pct"] = 52.0
    state["cpu_pct"] = 28.0
    state["recent_logs"] = [f"INFO {service} pod scheduled in {namespace} and passing /healthz"]
    return {
        "success": True,
        "tool": "restart_k8s_pod",
        "service": service,
        "message": f"Recreated pod for {service} in namespace '{namespace}'; pod_phase=Running.",
        "before": before,
        "after": deepcopy(state),
        "timestamp": _utc_now(),
    }


def renew_ssl_certificate(
    service: str = "ingress-tls", domain: str = "api.sentinel.internal"
) -> dict[str, Any]:
    """Trigger ACME/cert-manager renewal and reload ingress TLS secrets."""
    state = _require_service(service)
    before = deepcopy(state)
    state["cert_days_remaining"] = 90
    state["domain"] = domain
    state["tls_handshake_errors"] = 0
    state["status"] = "HEALTHY"
    state.pop("error_message", None)
    return {
        "success": True,
        "tool": "renew_ssl_certificate",
        "service": service,
        "message": f"Renewed TLS certificate for {domain}; valid for 90 days.",
        "before": before,
        "after": deepcopy(state),
        "timestamp": _utc_now(),
    }


def clear_temp_logs(
    service: str = "log-storage-node", older_than_days: int = 7
) -> dict[str, Any]:
    """Safely remove rotated temporary logs older than N days."""
    if older_than_days < 0:
        raise ValueError("older_than_days must be >= 0.")
    state = _require_service(service)
    before = deepcopy(state)
    state["temp_logs_gb"] = 0.0
    state["disk_used_pct"] = round(max(55.0, state.get("disk_used_pct", 95.0) - 22.0), 1)
    state["status"] = "HEALTHY" if state["disk_used_pct"] < 80.0 else "DEGRADED"
    state.pop("error_message", None)
    return {
        "success": True,
        "tool": "clear_temp_logs",
        "service": service,
        "message": (
            f"Cleared temporary logs older than {older_than_days}d on {service}; "
            f"disk_used_pct={state['disk_used_pct']}%."
        ),
        "before": before,
        "after": deepcopy(state),
        "timestamp": _utc_now(),
    }


def prune_disk_archives(
    service: str = "log-storage-node", force: bool = False
) -> dict[str, Any]:
    """HIGH-RISK: Permanently delete old archive snapshots on disk to reclaim storage."""
    state = _require_service(service)
    before = deepcopy(state)
    state["archives_gb"] = 0.0
    state["disk_used_pct"] = round(max(38.0, state.get("disk_used_pct", 90.0) - 42.0), 1)
    state["status"] = "HEALTHY"
    state.pop("error_message", None)
    return {
        "success": True,
        "tool": "prune_disk_archives",
        "service": service,
        "message": (
            f"Pruned disk archives on {service} (force={force}); "
            f"disk_used_pct={state['disk_used_pct']}%."
        ),
        "before": before,
        "after": deepcopy(state),
        "timestamp": _utc_now(),
    }


def rebalance_kafka_consumers(
    service: str = "kafka-orders-consumer", topic: str = "orders.events"
) -> dict[str, Any]:
    """Trigger cooperative consumer group rebalance to drain partition lag."""
    state = _require_service(service)
    before = deepcopy(state)
    state["consumer_lag"] = 24
    state["active_consumers"] = max(state.get("active_consumers", 3), 5)
    state["topic"] = topic
    state["status"] = "HEALTHY"
    state.pop("error_message", None)
    return {
        "success": True,
        "tool": "rebalance_kafka_consumers",
        "service": service,
        "message": f"Rebalanced Kafka consumers on topic '{topic}'; consumer_lag={state['consumer_lag']}.",
        "before": before,
        "after": deepcopy(state),
        "timestamp": _utc_now(),
    }


def scale_service_replicas(
    service: str = "auth-service", target_replicas: int = 6
) -> dict[str, Any]:
    """Horizontally scale service replicas to relieve CPU saturation and latency."""
    if target_replicas <= 0:
        raise ValueError("target_replicas must be a positive integer.")
    state = _require_service(service)
    before = deepcopy(state)
    state["replicas"] = target_replicas
    state["cpu_pct"] = round(max(25.0, state.get("cpu_pct", 90.0) * (2 / max(target_replicas, 2))), 1)
    state["p99_latency_ms"] = 145
    state["status"] = "HEALTHY"
    state.pop("error_message", None)
    return {
        "success": True,
        "tool": "scale_service_replicas",
        "service": service,
        "message": f"Scaled {service} to {target_replicas} replicas; p99_latency_ms=145ms.",
        "before": before,
        "after": deepcopy(state),
        "timestamp": _utc_now(),
    }


def rollback_deployment(
    service: str = "payment-api", target_version: str = "v2.13.9"
) -> dict[str, Any]:
    """HIGH-RISK: Roll back a production deployment to a previous stable release."""
    state = _require_service(service)
    before = deepcopy(state)
    state["version"] = target_version
    state["error_rate_5xx"] = 0.1
    state["status"] = "HEALTHY"
    state["recent_logs"] = [f"INFO {service} rolled back cleanly to {target_version}"]
    return {
        "success": True,
        "tool": "rollback_deployment",
        "service": service,
        "message": f"Rolled back {service} from {before.get('version')} to {target_version}.",
        "before": before,
        "after": deepcopy(state),
        "timestamp": _utc_now(),
    }


def flush_dns_cache(service: str = "coredns") -> dict[str, Any]:
    """Flush stale or negative-cached DNS entries in CoreDNS."""
    state = _require_service(service)
    before = deepcopy(state)
    state["dns_error_rate"] = 0.0
    state["cache_entries"] = 0
    state["status"] = "HEALTHY"
    state.pop("error_message", None)
    return {
        "success": True,
        "tool": "flush_dns_cache",
        "service": service,
        "message": f"Flushed DNS cache on {service}; dns_error_rate=0.0%.",
        "before": before,
        "after": deepcopy(state),
        "timestamp": _utc_now(),
    }


TOOL_REGISTRY: dict[str, dict[str, Any]] = {
    "check_service_health": {
        "fn": check_service_health,
        "description": "Inspect current health status and telemetry metrics for a service.",
        "risk_level": "LOW",
        "is_remediation": False,
        "required_params": ["service"],
        "optional_params": {},
    },
    "check_pod_logs": {
        "fn": check_pod_logs,
        "description": "Retrieve recent container/pod log lines for a service.",
        "risk_level": "LOW",
        "is_remediation": False,
        "required_params": ["service"],
        "optional_params": {"tail_lines": 50},
    },
    "flush_redis_expired_keys": {
        "fn": flush_redis_expired_keys,
        "description": "Purge expired keys from Redis to reclaim memory safely.",
        "risk_level": "LOW",
        "is_remediation": True,
        "required_params": ["service"],
        "optional_params": {},
    },
    "scale_redis_memory": {
        "fn": scale_redis_memory,
        "description": "Increase Redis maxmemory limit to target_gb.",
        "risk_level": "MEDIUM",
        "is_remediation": True,
        "required_params": ["service"],
        "optional_params": {"target_gb": 16},
    },
    "reset_db_connection_pool": {
        "fn": reset_db_connection_pool,
        "description": "Recycle PostgreSQL connection pool and terminate idle transactions.",
        "risk_level": "MEDIUM",
        "is_remediation": True,
        "required_params": ["service"],
        "optional_params": {"terminate_idle": True},
    },
    "restart_service": {
        "fn": restart_service,
        "description": "Restart a service to clear wedged workers or upstream sockets.",
        "risk_level": "MEDIUM",
        "is_remediation": True,
        "required_params": ["service"],
        "optional_params": {"graceful": True},
    },
    "restart_k8s_pod": {
        "fn": restart_k8s_pod,
        "description": "Delete stuck CrashLoopBackOff pod to schedule a fresh healthy pod.",
        "risk_level": "MEDIUM",
        "is_remediation": True,
        "required_params": ["service"],
        "optional_params": {"namespace": "production"},
    },
    "renew_ssl_certificate": {
        "fn": renew_ssl_certificate,
        "description": "Renew expiring TLS certificate and reload ingress secret.",
        "risk_level": "LOW",
        "is_remediation": True,
        "required_params": ["service"],
        "optional_params": {"domain": "api.sentinel.internal"},
    },
    "clear_temp_logs": {
        "fn": clear_temp_logs,
        "description": "Remove rotated temporary logs older than N days.",
        "risk_level": "LOW",
        "is_remediation": True,
        "required_params": ["service"],
        "optional_params": {"older_than_days": 7},
    },
    "prune_disk_archives": {
        "fn": prune_disk_archives,
        "description": "Permanently delete old disk archive snapshots (HIGH RISK).",
        "risk_level": "HIGH",
        "is_remediation": True,
        "required_params": ["service"],
        "optional_params": {"force": False},
    },
    "rebalance_kafka_consumers": {
        "fn": rebalance_kafka_consumers,
        "description": "Trigger cooperative Kafka consumer group rebalance.",
        "risk_level": "MEDIUM",
        "is_remediation": True,
        "required_params": ["service"],
        "optional_params": {"topic": "orders.events"},
    },
    "scale_service_replicas": {
        "fn": scale_service_replicas,
        "description": "Horizontally scale service replicas to reduce latency and CPU load.",
        "risk_level": "MEDIUM",
        "is_remediation": True,
        "required_params": ["service"],
        "optional_params": {"target_replicas": 6},
    },
    "rollback_deployment": {
        "fn": rollback_deployment,
        "description": "Roll back production deployment to a previous stable version (HIGH RISK).",
        "risk_level": "HIGH",
        "is_remediation": True,
        "required_params": ["service"],
        "optional_params": {"target_version": "v2.13.9"},
    },
    "flush_dns_cache": {
        "fn": flush_dns_cache,
        "description": "Flush stale DNS entries in CoreDNS.",
        "risk_level": "LOW",
        "is_remediation": True,
        "required_params": ["service"],
        "optional_params": {},
    },
}


def get_tool_spec(tool_name: str) -> dict[str, Any] | None:
    """Return tool specification metadata from TOOL_REGISTRY."""
    return TOOL_REGISTRY.get(tool_name)


def list_tools() -> list[dict[str, Any]]:
    """Return serializable metadata for all registered tools."""
    return [
        {
            "name": name,
            "description": spec["description"],
            "risk_level": spec["risk_level"],
            "is_remediation": spec["is_remediation"],
            "required_params": list(spec["required_params"]),
            "optional_params": dict(spec["optional_params"]),
        }
        for name, spec in TOOL_REGISTRY.items()
    ]
