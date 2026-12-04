"""Token- and phrase-boundary incident classifier and priority detector."""

from __future__ import annotations

import re
from typing import Any

CATEGORIES: dict[str, list[str]] = {
    "NETWORK": [
        "vpn",
        "network",
        "dns",
        "coredns",
        "nxdomain",
        "eai_again",
        "wifi",
        "internet",
        "packet loss",
        "502",
        "bad gateway",
        "upstream",
        "tls",
        "ssl",
        "certificate",
    ],
    "DATABASE": [
        "database",
        "postgres",
        "postgresql",
        "sql",
        "query",
        "connection pool",
        "too many clients",
        "idle in transaction",
        "db",
    ],
    "SERVER": [
        "cpu",
        "memory",
        "oom",
        "maxmemory",
        "redis",
        "server",
        "disk",
        "storage",
        "enospc",
        "no space left",
        "overload",
        "production down",
        "outage",
    ],
    "AUTHENTICATION": [
        "login",
        "password",
        "authentication",
        "auth",
        "jwt",
        "oauth",
        "access denied",
        "permission",
    ],
    "APPLICATION": [
        "application",
        "app",
        "website",
        "crash",
        "crashloopbackoff",
        "not responding",
        "5xx",
        "kafka",
        "consumer lag",
        "deployment",
        "rollback",
    ],
}

_NEGATION_PREFIXES = ("no ", "not ", "without ", "never ", "zero ")


def _compile_phrase_pattern(phrase: str) -> re.Pattern[str]:
    escaped = re.escape(phrase.lower()).replace(r"\ ", r"\s+")
    return re.compile(rf"(?<![a-z0-9_]){escaped}(?![a-z0-9_])")


_COMPILED_CATEGORIES: dict[str, list[tuple[str, re.Pattern[str]]]] = {
    cat: [(kw, _compile_phrase_pattern(kw)) for kw in kws]
    for cat, kws in CATEGORIES.items()
}


def _has_phrase(text: str, phrase: str) -> bool:
    pattern = _compile_phrase_pattern(phrase)
    for match in pattern.finditer(text):
        prefix = text[max(0, match.start() - 12) : match.start()]
        if any(prefix.endswith(neg) for neg in _NEGATION_PREFIXES):
            continue
        return True
    return False


def classify_incident(description: str) -> dict[str, Any]:
    """Classify an incident using boundary-aware token/phrase matching."""
    text = (description or "").lower()

    scores: dict[str, int] = {}
    matched_keywords: dict[str, list[str]] = {}
    for category, patterns in _COMPILED_CATEGORIES.items():
        hits: list[str] = []
        for kw, pattern in patterns:
            for match in pattern.finditer(text):
                prefix = text[max(0, match.start() - 12) : match.start()]
                if any(prefix.endswith(neg) for neg in _NEGATION_PREFIXES):
                    continue
                hits.append(kw)
                break
        matched_keywords[category] = hits
        scores[category] = len(hits)

    max_score = max(scores.values(), default=0)
    top_categories = [cat for cat, sc in scores.items() if sc == max_score and sc > 0]

    # Ambiguous tie with weak evidence -> UNKNOWN + human review
    if max_score == 0 or (len(top_categories) > 1 and max_score == 1):
        best_category = "UNKNOWN"
    else:
        best_category = max(scores, key=lambda c: scores[c])

    return {
        "category": best_category,
        "keyword_score": scores.get(best_category, 0),
        "all_scores": scores,
        "matched_keywords": matched_keywords.get(best_category, []),
        "needs_human_review": best_category == "UNKNOWN",
    }


def detect_priority(description: str, observations: dict[str, Any] | None = None) -> str:
    """Detect incident priority from boundary-matched signals and telemetry observations."""
    text = (description or "").lower()
    observations = observations or {}

    if any(
        _has_phrase(text, phrase)
        for phrase in (
            "production down",
            "all users affected",
            "complete outage",
            "critical outage",
            "too many clients",
            "crashloopbackoff",
            "5xx",
        )
    ):
        return "CRITICAL"

    if any(
        _has_phrase(text, phrase)
        for phrase in (
            "service unavailable",
            "not responding",
            "blocked",
            "multiple users affected",
            "exhausted",
            "oom",
            "maxmemory",
            "consumer lag",
            "no space left",
            "enospc",
            "bad gateway",
        )
    ):
        return "HIGH"

    if observations.get("connection_pool_usage", 0) >= 90:
        return "HIGH"
    if observations.get("cpu_usage", 0) >= 90:
        return "HIGH"
    if observations.get("packet_loss", 0) >= 10:
        return "HIGH"

    if any(
        _has_phrase(text, phrase)
        for phrase in ("slow", "slowly", "intermittent", "delayed", "high latency", "latency")
    ):
        return "MEDIUM"

    return "LOW"
