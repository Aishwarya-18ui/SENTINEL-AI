
from ai_engine.diagnosis import diagnose_incident

result = diagnose_incident(
    category="NETWORK",
    description="Employees are experiencing network connectivity issues",
    observations={
        "packet_loss": 12
    }
)

print("DIAGNOSIS:", result["diagnosis"])
print("EVIDENCE:", result["evidence"])
print("CONFIDENCE:", result["confidence"])
