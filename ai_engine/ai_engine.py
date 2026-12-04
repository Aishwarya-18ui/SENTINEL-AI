"""Top-level AI incident analysis entrypoint."""

from __future__ import annotations

from typing import Any

from ai_engine.classifier import classify_incident, detect_priority
from ai_engine.diagnosis import diagnose_incident
from ai_engine.planner import create_action_plan


def analyse_incident(
    description: str,
    observations: dict[str, Any] | None = None,
    executable_steps: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Classify, prioritize, diagnose, and plan remediation for an incident."""
    observations = observations or {}

    classification = classify_incident(description)
    category = classification["category"]
    priority = detect_priority(description, observations)

    diagnosis = diagnose_incident(
        category=category,
        description=description,
        observations=observations,
    )

    analysis = {
        "category": category,
        "diagnosis": diagnosis["diagnosis"],
        "needs_human_review": classification["needs_human_review"],
    }

    plan = create_action_plan(analysis, executable_steps=executable_steps)

    return {
        "incident": description,
        "category": category,
        "priority": priority,
        "diagnosis": diagnosis["diagnosis"],
        "evidence": diagnosis["evidence"],
        "confidence": diagnosis["confidence"],
        "needs_human_review": plan["requires_human_review"],
        "action_plan": plan["steps"],
        "executable_steps": plan["executable_steps"],
        "escalation_required": plan["requires_human_review"],
    }
