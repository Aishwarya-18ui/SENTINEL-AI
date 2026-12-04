"""Incident action planner producing validated executable steps and rationale."""

from __future__ import annotations

from typing import Any

from agent.tools import TOOL_REGISTRY


def validate_executable_steps(steps: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Filter and normalize proposed tool steps against TOOL_REGISTRY."""
    validated: list[dict[str, Any]] = []
    if not steps:
        return validated

    for idx, step in enumerate(steps, start=1):
        if not isinstance(step, dict):
            continue
        tool_name = step.get("tool_name")
        if not tool_name or tool_name not in TOOL_REGISTRY:
            continue
        spec = TOOL_REGISTRY[tool_name]
        params = dict(step.get("params") or {})
        missing = [req for req in spec["required_params"] if req not in params or params[req] in (None, "")]
        if missing:
            continue
        validated.append(
            {
                "step": idx,
                "tool_name": tool_name,
                "params": params,
                "risk_level": spec["risk_level"],
                "description": step.get("description") or spec["description"],
                "approval_required": spec["risk_level"] == "HIGH",
                "executable": True,
            }
        )
    return validated


def create_action_plan(
    analysis: dict[str, Any],
    executable_steps: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Create a structured action plan separating conceptual rationale from executable steps."""
    category = analysis.get("category", "UNKNOWN")
    diagnosis = analysis.get("diagnosis", "")
    requires_review = bool(analysis.get("needs_human_review", False))

    conceptual_steps: list[dict[str, Any]] = [
        {
            "step": 1,
            "action": "collect_system_metrics",
            "description": "Collect relevant system health metrics",
            "approval_required": False,
            "executable": False,
        }
    ]

    investigation_actions = {
        "NETWORK": "inspect_network_status",
        "DATABASE": "inspect_database_connections",
        "SERVER": "inspect_server_resources",
        "APPLICATION": "inspect_application_logs",
        "AUTHENTICATION": "inspect_authentication_logs",
    }

    if category in investigation_actions:
        conceptual_steps.append(
            {
                "step": 2,
                "action": investigation_actions[category],
                "description": f"Investigate {category.lower()} incident",
                "approval_required": False,
                "executable": False,
            }
        )

    if category != "UNKNOWN":
        conceptual_steps.append(
            {
                "step": len(conceptual_steps) + 1,
                "action": "retrieve_runbook",
                "description": f"Find the relevant runbook for: {diagnosis}",
                "approval_required": False,
                "executable": False,
            }
        )

    if requires_review or category == "UNKNOWN":
        conceptual_steps.append(
            {
                "step": len(conceptual_steps) + 1,
                "action": "escalate_to_human",
                "description": "Incident requires human investigation",
                "approval_required": True,
                "executable": False,
            }
        )

    validated_exec = validate_executable_steps(executable_steps)

    return {
        "category": category,
        "steps": conceptual_steps,
        "executable_steps": validated_exec,
        "requires_human_review": requires_review or category == "UNKNOWN",
    }
