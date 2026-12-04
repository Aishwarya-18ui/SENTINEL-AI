
def create_action_plan(analysis):
    category = analysis.get("category", "UNKNOWN")
    diagnosis = analysis.get("diagnosis", "")
    requires_review = analysis.get("needs_human_review", False)

    action_plan = []

    # Step 1: Always collect system information
    action_plan.append({
        "step": 1,
        "action": "collect_system_metrics",
        "description": "Collect relevant system health metrics",
        "approval_required": False
    })

    # Step 2: Choose investigation based on incident category
    investigation_actions = {
        "NETWORK": "inspect_network_status",
        "DATABASE": "inspect_database_connections",
        "SERVER": "inspect_server_resources",
        "APPLICATION": "inspect_application_logs",
        "AUTHENTICATION": "inspect_authentication_logs"
    }

    if category in investigation_actions:
        action_plan.append({
            "step": 2,
            "action": investigation_actions[category],
            "description": f"Investigate {category.lower()} incident",
            "approval_required": False
        })

    # Step 3: Retrieve a runbook only for known incidents
    if category != "UNKNOWN":
       action_plan.append({
          "step": len(action_plan) + 1,
          "action": "retrieve_runbook",
          "description": f"Find the relevant runbook for: {diagnosis}",
          "approval_required": False
        })
    

    # Step 4: Require human review for uncertain incidents
    if requires_review or category == "UNKNOWN":
        action_plan.append({
            "step": len(action_plan) + 1,
            "action": "escalate_to_human",
            "description": "Incident requires human investigation",
            "approval_required": True
        })

    return {
        "category": category,
        "steps": action_plan,
        "requires_human_review": requires_review or category == "UNKNOWN"
    }
