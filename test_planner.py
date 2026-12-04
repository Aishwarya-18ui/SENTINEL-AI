
from ai_engine.planner import create_action_plan

analysis = {
    "category": "UNKNOWN",
    "diagnosis": "Root cause could not be determined",
    "needs_human_review": True
}

plan = create_action_plan(analysis)

print("INCIDENT CATEGORY:", plan["category"])
print("HUMAN REVIEW REQUIRED:", plan["requires_human_review"])

print("\nACTION PLAN:")

for step in plan["steps"]:
    print(f"\nStep {step['step']}: {step['description']}")
    print("Action:", step["action"])
    print("Approval required:", step["approval_required"])
