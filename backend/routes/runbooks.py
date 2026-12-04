"""Runbook listing and RAG retrieval API routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from backend.schemas import RunbookSearchRequest
from rag.rag_engine import get_runbook_by_id, list_all_runbooks, retrieve_runbook

router = APIRouter(prefix="/api/runbooks", tags=["Runbooks"])


@router.get("")
def get_all_runbooks() -> dict[str, Any]:
    """Return all available SRE troubleshooting runbooks."""
    runbooks = list_all_runbooks()
    return {"count": len(runbooks), "runbooks": runbooks}


@router.post("/search")
def search_runbooks(payload: RunbookSearchRequest) -> dict[str, Any]:
    """Search SRE runbooks using the hybrid RAG retriever."""
    matches = retrieve_runbook(
        query=payload.query,
        top_k=payload.top_k,
        category=payload.category,
        service=payload.service,
        min_score=payload.min_score,
    )
    return {"count": len(matches), "matches": matches}


@router.get("/{runbook_id}")
def get_runbook(runbook_id: str) -> dict[str, Any]:
    """Fetch a single runbook by ID (e.g., RB-001)."""
    runbook = get_runbook_by_id(runbook_id)
    if runbook is None:
        raise HTTPException(status_code=404, detail=f"Runbook '{runbook_id}' not found.")
    return runbook
