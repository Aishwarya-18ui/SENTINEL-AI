
CATEGORIES = {
    "NETWORK": [
        "vpn", "network", "dns", "wifi",
        "internet", "connection", "packet loss"
    ],
    "DATABASE": [
        "database", "sql", "query",
        "connection pool", "db"
    ],
    "SERVER": [
        "cpu", "memory", "server",
        "disk", "storage", "overload","production down", "outage"
    ],
    "AUTHENTICATION": [
        "login", "password", "authentication",
        "access denied", "permission"
    ],
    "APPLICATION": [
        "application", "app", "website",
        "service", "crash", "not responding"
    ]
}


def classify_incident(description):
    text = description.lower()

    scores = {}

    for category, keywords in CATEGORIES.items():
        scores[category] = sum(
            1 for keyword in keywords
            if keyword in text
        )

    best_category = max(scores, key=scores.get)

    if scores[best_category] == 0:
        best_category = "UNKNOWN"

    return {
        "category": best_category,
        "keyword_score": scores.get(best_category, 0),
        "all_scores": scores,
        "needs_human_review": best_category == "UNKNOWN"
    }


def detect_priority(description, observations=None):
    text = description.lower()
    observations = observations or {}

    # Critical business-impact conditions
    if any(word in text for word in [
        "production down",
        "all users affected",
        "complete outage",
        "critical outage"
    ]):
        return "CRITICAL"

    # High-priority incident keywords
    if any(word in text for word in [
        "service unavailable",
        "not responding",
        "blocked",
        "multiple users affected",
        "exhausted"
    ]):
        return "HIGH"

    # Check actual system observations
    if observations.get("connection_pool_usage", 0) >= 90:
        return "HIGH"

    if observations.get("cpu_usage", 0) >= 90:
        return "HIGH"

    if observations.get("packet_loss", 0) >= 10:
        return "HIGH"

    # Medium-priority conditions
    if any(word in text for word in [
        "slow",
        "intermittent",
        "delayed",
        "high latency"
    ]):
        return "MEDIUM"

    return "LOW"
