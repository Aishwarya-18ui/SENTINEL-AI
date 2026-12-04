"""FastAPI application entrypoint for SENTINEL AI."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.routes.approvals import router as approvals_router
from backend.routes.infra import router as infra_router
from backend.routes.runbooks import router as runbooks_router
from backend.routes.tickets import router as tickets_router
from backend.services.integration import SentinelOrchestrator
from database.db import init_db
from database.repository import SentinelRepository


def create_app(db_path: str | Path | None = None) -> FastAPI:
    """Create and configure the SENTINEL AI FastAPI application."""

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        resolved_db = init_db(application.state.db_path)
        application.state.repo = SentinelRepository(db_path=resolved_db)
        application.state.orchestrator = SentinelOrchestrator(repo=application.state.repo)
        yield

    application = FastAPI(
        title="SENTINEL AI Backend",
        description="Autonomous IT Incident Triage, Runbook RAG & Safe Remediation API",
        version="1.0.0",
        lifespan=lifespan,
    )
    application.state.db_path = db_path
    application.state.repo = SentinelRepository(db_path=db_path)
    application.state.orchestrator = SentinelOrchestrator(repo=application.state.repo)

    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(tickets_router)
    application.include_router(approvals_router)
    application.include_router(runbooks_router)
    application.include_router(infra_router)

    @application.get("/health", tags=["Health"])
    def health_check() -> dict[str, Any]:
        return {
            "status": "ok",
            "service": "sentinel-ai-backend",
            "database": str(application.state.repo._resolved_path()),
        }

    return application


app = create_app()
