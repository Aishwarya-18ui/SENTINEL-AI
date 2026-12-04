"""Infrastructure telemetry, tool registry, and dashboard summary API routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from agent.approval import reset_approvals
from agent.tools import get_infra_state, list_tools, reset_infra_state
from backend.dependencies import get_orchestrator, get_repository, require_api_token
from backend.services.integration import SentinelOrchestrator
from database.db import reset_db
from database.repository import SentinelRepository

router = APIRouter(prefix="/api", tags=["Infrastructure & Dashboard"])


@router.get("/infra/state")
def get_all_infra_state() -> dict[str, Any]:
    """Return current simulated infrastructure telemetry for all services."""
    services = get_infra_state()
    return {"count": len(services), "services": services}


@router.get("/infra/state/{service}")
def get_service_infra_state(service: str) -> dict[str, Any]:
    """Return simulated infrastructure telemetry for a single service."""
    try:
        return {"service": service, "state": get_infra_state(service)}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/infra/reset", dependencies=[Depends(require_api_token)])
def reset_environment(
    include_db: bool = Query(default=False, description="Also clear SQLite tickets, approvals, and audit logs"),
    repo: SentinelRepository = Depends(get_repository),
) -> dict[str, Any]:
    """Reset simulated infrastructure state (and optionally database/approvals for demo reset)."""
    state = reset_infra_state()
    reset_approvals()
    if include_db:
        reset_db(repo.db_path)
    return {
        "status": "RESET",
        "database_cleared": include_db,
        "services_count": len(state),
    }


@router.get("/tools")
def get_registered_tools() -> dict[str, Any]:
    """List all registered diagnostic and remediation tools with risk levels and schemas."""
    tools = list_tools()
    return {"count": len(tools), "tools": tools}


@router.get("/dashboard/summary")
def get_dashboard_summary(
    orchestrator: SentinelOrchestrator = Depends(get_orchestrator),
) -> dict[str, Any]:
    """Return aggregated KPIs, service health counts, recent tickets, and audit activity."""
    return orchestrator.get_dashboard_summary()
