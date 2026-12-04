"""Ticket management, triage, and tool execution API routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status

from backend.dependencies import get_orchestrator, get_repository, require_api_token
from backend.schemas import (
    PlanExecuteRequest,
    TicketCreateRequest,
    TicketUpdateRequest,
    ToolExecuteRequest,
    TriageRequest,
)
from backend.services.integration import SentinelOrchestrator
from database.repository import SentinelRepository

router = APIRouter(prefix="/api/tickets", tags=["Tickets"])


@router.post("", status_code=status.HTTP_201_CREATED)
def create_ticket(
    payload: TicketCreateRequest,
    _token: None = Depends(require_api_token),
    orchestrator: SentinelOrchestrator = Depends(get_orchestrator),
) -> dict[str, Any]:
    """Create a new incident ticket and optionally run autonomous triage and safe remediation."""
    return orchestrator.create_and_process_ticket(
        title=payload.title,
        description=payload.description,
        service=payload.service,
        severity=payload.severity,
        priority=payload.priority,
        source=payload.source,
        reported_by=payload.reported_by,
        auto_triage=payload.auto_triage,
        auto_execute=payload.auto_execute,
    )


@router.get("")
def list_tickets(
    ticket_status: str | None = Query(default=None, alias="status"),
    severity: str | None = Query(default=None),
    service: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    repo: SentinelRepository = Depends(get_repository),
) -> dict[str, Any]:
    """List persisted incident tickets with optional status, severity, and service filters."""
    items = repo.list_tickets(
        status=ticket_status,
        severity=severity,
        service=service,
        limit=limit,
        offset=offset,
    )
    return {"count": len(items), "tickets": items}


@router.get("/{ticket_id}")
def get_ticket(
    ticket_id: str,
    orchestrator: SentinelOrchestrator = Depends(get_orchestrator),
) -> dict[str, Any]:
    """Retrieve full ticket details including matched runbook, execution logs, approvals, and audit log."""
    detail = orchestrator.get_ticket_detail(ticket_id)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"Ticket '{ticket_id}' not found.")
    return detail


@router.patch("/{ticket_id}")
def update_ticket(
    ticket_id: str,
    payload: TicketUpdateRequest,
    repo: SentinelRepository = Depends(get_repository),
) -> dict[str, Any]:
    """Update editable fields on an existing ticket."""
    updates = payload.model_dump(exclude_none=True)
    updated = repo.update_ticket(ticket_id, **updates)
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Ticket '{ticket_id}' not found.")
    repo.add_audit_entry(
        event="TICKET_UPDATED",
        ticket_id=ticket_id,
        actor="operator",
        status=updated["status"],
        comment=f"Updated fields: {', '.join(sorted(updates.keys()))}",
        details=updates,
    )
    return updated


@router.post("/{ticket_id}/triage")
def triage_ticket(
    ticket_id: str,
    payload: TriageRequest | None = None,
    _token: None = Depends(require_api_token),
    orchestrator: SentinelOrchestrator = Depends(get_orchestrator),
) -> dict[str, Any]:
    """Run AI/RAG classification, runbook matching, and optional execution on an existing ticket."""
    auto_execute = payload.auto_execute if payload else True
    try:
        return orchestrator.triage_ticket(ticket_id=ticket_id, auto_execute=auto_execute)
    except KeyError:
        raise HTTPException(status_code=404, detail="Ticket or requested resource not found.") from None


@router.post("/{ticket_id}/execute", dependencies=[Depends(require_api_token)])
def execute_ticket_tool(
    ticket_id: str,
    payload: ToolExecuteRequest,
    orchestrator: SentinelOrchestrator = Depends(get_orchestrator),
) -> dict[str, Any]:
    """Execute a specific diagnostic or remediation tool for a ticket."""
    try:
        return orchestrator.execute_single_tool_for_ticket(
            ticket_id=ticket_id,
            tool_name=payload.tool_name,
            params=payload.params,
            approval_id=payload.approval_id,
            verify=payload.verify,
            runbook_id=payload.runbook_id,
        )
    except KeyError:
        raise HTTPException(status_code=404, detail="Ticket or requested resource not found.") from None


@router.post("/{ticket_id}/execute-plan", dependencies=[Depends(require_api_token)])
def execute_ticket_plan(
    ticket_id: str,
    payload: PlanExecuteRequest,
    orchestrator: SentinelOrchestrator = Depends(get_orchestrator),
) -> dict[str, Any]:
    """Execute an ordered multi-step remediation plan for a ticket."""
    try:
        steps = [step.model_dump() for step in payload.steps]
        return orchestrator.execute_plan_for_ticket(
            ticket_id=ticket_id,
            steps=steps,
            runbook_id=payload.runbook_id,
            verify=payload.verify,
        )
    except KeyError:
        raise HTTPException(status_code=404, detail="Ticket or requested resource not found.") from None
