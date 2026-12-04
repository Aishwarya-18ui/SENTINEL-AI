
from ai_engine.classifier import (
    classify_incident,
    detect_priority
)

from ai_engine.diagnosis import diagnose_incident
from ai_engine.planner import create_action_plan


def analyse_incident(description, observations=None):

    observations = observations or {}

    # STEP 1: Classify the incident
    classification = classify_incident(description)

    category = classification["category"]

    # STEP 2: Detect incident priority
    priority = detect_priority(description, observations)

    # STEP 3: Diagnose the possible cause
    diagnosis = diagnose_incident(
        category=category,
        description=description,
        observations=observations
    )

    # STEP 4: Create an action plan
    analysis = {
        "category": category,
        "diagnosis": diagnosis["diagnosis"],
        "needs_human_review": classification["needs_human_review"] or priority == "CRITICAL"
    }

    plan = create_action_plan(analysis)

    # STEP 5: Return the complete analysis
    return {
        "incident": description,
        "category": category,
        "priority": priority,
        "diagnosis": diagnosis["diagnosis"],
        "evidence": diagnosis["evidence"],
        "confidence": diagnosis["confidence"],
        "needs_human_review": plan["requires_human_review"],
        "action_plan": plan["steps"],
        "escalation_required": plan["requires_human_review"]
    }
