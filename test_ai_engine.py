
from ai_engine.ai_engine import analyse_incident

result = analyse_incident(
    description="Production down, all users affected",
    observations={
        "connection_pool_usage": 95
    }
)

print("\n===== SENTINEL AI INCIDENT REPORT =====")

print("Incident:", result["incident"])
print("Category:", result["category"])
print("Priority:", result["priority"])
print("Diagnosis:", result["diagnosis"])
print("Evidence:", result["evidence"])
print("Confidence:", result["confidence"])
print("Human Review:", result["needs_human_review"])

print("\n===== ACTION PLAN =====")

for step in result["action_plan"]:
    print(f"Step {step['step']}: {step['description']}")
    print("Action:", step["action"])
    print("Approval:", step["approval_required"])
    print()

print("Escalation Required:", result["escalation_required"])
