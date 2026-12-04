"""FastAPI dependency providers for repository and integration orchestrator."""

from __future__ import annotations

import hmac
import os

from fastapi import Header, HTTPException, Request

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


def require_api_token(
    x_sentinel_token: str | None = Header(default=None, alias="X-Sentinel-Token"),
) -> None:
    """Require X-Sentinel-Token header on sensitive mutations when SENTINEL_API_TOKEN is set."""
    expected = os.environ.get("SENTINEL_API_TOKEN", "").strip()
    if not expected:
        return
    if not x_sentinel_token or not hmac.compare_digest(x_sentinel_token, expected):
        raise HTTPException(
            status_code=401,
            detail="Missing or invalid X-Sentinel-Token header.",
        )
