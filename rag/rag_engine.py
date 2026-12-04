"""Public RAG interface for retrieving SRE troubleshooting runbooks."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from rag.document_loader import RunbookDocument, load_all_runbooks
from rag.retriever import HybridRetriever


class RAGEngine:
    """Loads runbooks from disk and serves hybrid similarity search queries."""

    def __init__(self, runbooks_dir: Path | str | None = None) -> None:
        self.documents: list[RunbookDocument] = load_all_runbooks(runbooks_dir)
        self.retriever = HybridRetriever(self.documents)
        self._by_id: dict[str, RunbookDocument] = {
            doc.id.upper(): doc for doc in self.documents
        }

    def retrieve_runbook(
        self,
        query: str,
        top_k: int = 3,
        category: str | None = None,
        service: str | None = None,
        min_score: float = 0.05,
    ) -> list[dict[str, Any]]:
        """Return top-k matching runbooks ranked by hybrid similarity score."""
        scored = self.retriever.score(query=query, category=category, service=service)
        matches: list[dict[str, Any]] = []
        for doc, score, breakdown in scored:
            if score < min_score:
                continue
            payload = doc.to_dict()
            payload["score"] = score
            payload["score_breakdown"] = breakdown
            matches.append(payload)
            if len(matches) >= top_k:
                break
        return matches

    def list_all_runbooks(self) -> list[dict[str, Any]]:
        """Return metadata and content for all loaded runbooks."""
        return [doc.to_dict() for doc in self.documents]

    def get_runbook_by_id(self, runbook_id: str) -> dict[str, Any] | None:
        """Fetch a specific runbook by its ID (e.g., 'RB-001')."""
        doc = self._by_id.get(runbook_id.strip().upper())
        return doc.to_dict() if doc else None


_DEFAULT_ENGINE: RAGEngine | None = None


def _get_engine() -> RAGEngine:
    global _DEFAULT_ENGINE
    if _DEFAULT_ENGINE is None:
        _DEFAULT_ENGINE = RAGEngine()
    return _DEFAULT_ENGINE


def retrieve_runbook(
    query: str,
    top_k: int = 3,
    category: str | None = None,
    service: str | None = None,
    min_score: float = 0.05,
) -> list[dict[str, Any]]:
    """Retrieve the top-k matching SRE runbooks for an incident description."""
    return _get_engine().retrieve_runbook(
        query=query,
        top_k=top_k,
        category=category,
        service=service,
        min_score=min_score,
    )


def list_all_runbooks() -> list[dict[str, Any]]:
    """List all available SRE runbooks."""
    return _get_engine().list_all_runbooks()


def get_runbook_by_id(runbook_id: str) -> dict[str, Any] | None:
    """Retrieve a single SRE runbook by its runbook ID."""
    return _get_engine().get_runbook_by_id(runbook_id)


def reload_runbooks(runbooks_dir: Path | str | None = None) -> RAGEngine:
    """Reload runbooks from disk and refresh the cached default RAG engine."""
    global _DEFAULT_ENGINE
    _DEFAULT_ENGINE = RAGEngine(runbooks_dir=runbooks_dir)
    return _DEFAULT_ENGINE
