
from ai_engine.classifier import classify_incident, detect_priority

incidents = [
    "Production down, all users affected",
    "Database service unavailable",
    "Application is running slowly",
    "Minor login issue"
]

for incident in incidents:
    category = classify_incident(incident)
    priority = detect_priority(incident)

    print("\nIncident:", incident)
    print("Category:", category["category"])
    print("Needs human review:", category["needs_human_review"])
    print("Priority:", priority)
