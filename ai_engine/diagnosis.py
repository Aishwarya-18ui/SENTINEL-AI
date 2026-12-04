
def diagnose_incident(category, description, observations=None):
    observations = observations or {}

    diagnosis = "Root cause could not be determined"
    evidence = []
    confidence = "LOW"

    if category == "DATABASE":
        diagnosis = "Possible database connectivity or connection pool issue"

        if "connection_pool_usage" in observations:
            usage = observations["connection_pool_usage"]
            evidence.append(
                f"Connection pool usage: {usage}%"
            )

            if usage >= 90:
                diagnosis = "Database connection pool may be exhausted"
                confidence = "HIGH"
            else:
                confidence = "MEDIUM"

    elif category == "NETWORK":
        diagnosis = "Possible network connectivity or DNS issue"

        if "packet_loss" in observations:
            loss = observations["packet_loss"]
            evidence.append(f"Packet loss: {loss}%")

            if loss > 5:
                diagnosis = "Elevated network packet loss detected"
                confidence = "HIGH"
            else:
                confidence = "MEDIUM"

    elif category == "SERVER":
        diagnosis = "Possible server resource exhaustion"

        if "cpu_usage" in observations:
            cpu = observations["cpu_usage"]
            evidence.append(f"CPU usage: {cpu}%")

            if cpu >= 90:
                diagnosis = "High CPU utilization detected"
                confidence = "HIGH"
            else:
                confidence = "MEDIUM"

    elif category == "APPLICATION":
        diagnosis = "Possible application service or runtime issue"

    elif category == "AUTHENTICATION":
        diagnosis = "Possible authentication or access permission issue"

    return {
        "category": category,
        "diagnosis": diagnosis,
        "evidence": evidence,
        "confidence": confidence,
        "description": description
    }
