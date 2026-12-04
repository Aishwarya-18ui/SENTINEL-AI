"""Human-in-the-loop approval and audit trail API routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.dependencies import get_orchestrator, get_repository, require_api_token
from backend.schemas import ApprovalDecisionRequest
from backend.services.integration import SentinelOrchestrator
from database.repository import SentinelRepository

router = APIRouter(prefix="/api", tags=["Approvals & Audit"])


@router.get("/approvals")
def list_approvals(
    status: str | None = Query(default=None),
    ticket_id: str | None = Query(default=None),
    repo: SentinelRepository = Depends(get_repository),
) -> dict[str, Any]:
    """List approval requests, optionally filtered by status (PENDING/APPROVED/REJECTED) or ticket_id."""
    items = repo.list_approvals(status=status, ticket_id=ticket_id)
    return {"count": len(items), "approvals": items}


@router.get("/approvals/{approval_id}")
def get_approval(
    approval_id: str,
    repo: SentinelRepository = Depends(get_repository),
) -> dict[str, Any]:
    """Fetch a single approval request by ID."""
    record = repo.get_approval(approval_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Approval '{approval_id}' not found.")
    return record


@router.post("/approvals/{approval_id}/approve", dependencies=[Depends(require_api_token)])
def approve_action(
    approval_id: str,
    payload: ApprovalDecisionRequest | None = None,
    orchestrator: SentinelOrchestrator = Depends(get_orchestrator),
) -> dict[str, Any]:
    """Approve a pending HIGH-risk action and execute + verify it by default."""
    decision = payload or ApprovalDecisionRequest()
    try:
        return orchestrator.approve_action(
            approval_id=approval_id,
            reviewer=decision.reviewer,
            comment=decision.comment,
            execute_on_approve=decision.execute_on_approve,
        )
    except KeyError:
        raise HTTPException(status_code=404, detail="Approval not found.") from None
    except ValueError:
        raise HTTPException(status_code=409, detail="Approval request cannot be processed.") from None


@router.post("/approvals/{approval_id}/reject", dependencies=[Depends(require_api_token)])
def reject_action(
    approval_id: str,
    payload: ApprovalDecisionRequest | None = None,
    orchestrator: SentinelOrchestrator = Depends(get_orchestrator),
) -> dict[str, Any]:
    """Reject a pending HIGH-risk action and block execution."""
    decision = payload or ApprovalDecisionRequest(comment="Rejected by operator.")
    try:
        return orchestrator.reject_action(
            approval_id=approval_id,
            reviewer=decision.reviewer,
            reason=decision.comment,
        )
    except KeyError:
        raise HTTPException(status_code=404, detail="Approval not found.") from None
    except ValueError:
        raise HTTPException(status_code=409, detail="Approval request cannot be processed.") from None


@router.get("/audit-log")
def get_audit_log(
    ticket_id: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    repo: SentinelRepository = Depends(get_repository),
) -> dict[str, Any]:
    """Return immutable audit trail entries, optionally filtered by ticket_id."""
    entries = repo.get_audit_log(ticket_id=ticket_id, limit=limit)
    return {"count": len(entries), "audit_log": entries}
