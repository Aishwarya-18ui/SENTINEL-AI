"""FastAPI dependency providers for repository and integration orchestrator."""

from __future__ import annotations

from fastapi import Request

from backend.services.integration import SentinelOrchestrator
from database.repository import SentinelRepository


def get_repository(request: Request) -> SentinelRepository:
    """Return the SentinelRepository bound to the running FastAPI app instance."""
    repo = getattr(request.app.state, "repo", None)
    if repo is None:
        db_path = getattr(request.app.state, "db_path", None)
        repo = SentinelRepository(db_path=db_path)
        request.app.state.repo = repo
    return repo


def get_orchestrator(request: Request) -> SentinelOrchestrator:
    """Return the SentinelOrchestrator bound to the running FastAPI app instance."""
    orchestrator = getattr(request.app.state, "orchestrator", None)
    if orchestrator is None:
        orchestrator = SentinelOrchestrator(repo=get_repository(request))
        request.app.state.orchestrator = orchestrator
    return orchestrator
