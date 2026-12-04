"""Real timestamp-derived analytics helpers for the SENTINEL AI dashboard."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any


def parse_incident_date(raw_ts: Any) -> str | None:
    """Parse an ISO-8601 timestamp into YYYY-MM-DD, or return None if unavailable."""
    if not raw_ts or not isinstance(raw_ts, str):
        return None
    text = raw_ts.strip()
    if not text:
        return None
    try:
        # Handle trailing 'Z' in UTC ISO timestamps
        normalized = text[:-1] + "+00:00" if text.endswith("Z") else text
        dt = datetime.fromisoformat(normalized)
        return dt.strftime("%Y-%m-%d")
    except ValueError:
        return None


def compute_incident_trend(incidents: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate real incident counts by day (Opened vs Resolved) from stored timestamps.

    Returns an empty list when no incidents have parseable ISO timestamps.
    """
    by_day: dict[str, dict[str, int]] = defaultdict(lambda: {"Opened": 0, "Resolved": 0})
    for inc in incidents:
        raw_value = inc.get("raw")
        raw = raw_value if isinstance(raw_value, dict) else {}
        ts = inc.get("created_at") or raw.get("created_at") or inc.get("Created")
        day = parse_incident_date(ts)
        if day is None:
            continue
        by_day[day]["Opened"] += 1
        resolved_at = inc.get("resolved_at") or raw.get("resolved_at")
        resolved_day = parse_incident_date(resolved_at)
        if resolved_day is not None:
            by_day[resolved_day]["Resolved"] += 1

    rows: list[dict[str, Any]] = []
    for day in sorted(by_day):
        rows.append({"Day": day, "Type": "Opened", "Count": by_day[day]["Opened"]})
        rows.append({"Day": day, "Type": "Resolved", "Count": by_day[day]["Resolved"]})
    return rows


def build_incident_context_and_options(
    ticket: dict[str, Any],
    runbook: dict[str, Any] | None,
    service_state: dict[str, Any] | None,
    tool_registry: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Build structured error context and ranked remediation approaches for a ticket."""
    service = ticket.get("Service") or (runbook.get("service") if runbook else "unknown")
    sections = (runbook or {}).get("sections") or {}
    root_cause = (
        sections.get("Overview & Root Cause", "").strip()
        or ticket.get("RootCause")
        or ticket.get("Description")
        or "Root cause pending analysis."
    )
    symptoms = list((runbook or {}).get("symptoms") or [])
    verification_criteria = sections.get("Verification & Recovery Criteria", "").strip()

    options: list[dict[str, Any]] = []
    for idx, tool_name in enumerate((runbook or {}).get("recommended_tools") or [], start=1):
        spec = tool_registry.get(tool_name)
        if not spec:
            continue
        risk = spec.get("risk_level", "LOW")
        is_rem = bool(spec.get("is_remediation", False))
        if not is_rem:
            tier_label = "Step / Diagnostic (Read-Only)"
        elif risk == "HIGH":
            tier_label = "Escalation Option (Requires Human Approval)"
        elif idx <= 2:
            tier_label = "Recommended Approach"
        else:
            tier_label = "Alternative Approach"

        params = {"service": service} if "service" in spec.get("required_params", []) else {}
        options.append(
            {
                "tool_name": tool_name,
                "risk_level": risk,
                "is_remediation": is_rem,
                "tier_label": tier_label,
                "description": spec.get("description", ""),
                "params": params,
            }
        )

    return {
        "service": service,
        "root_cause": root_cause,
        "symptoms": symptoms,
        "verification_criteria": verification_criteria,
        "telemetry": dict(service_state or {}),
        "options": options,
    }


def filter_incidents(
    tickets: list[dict[str, Any]],
    search: str = "",
    status: str = "All",
    severity: str = "All",
) -> list[dict[str, Any]]:
    """Filter normalized incident dicts by search text, status, and severity."""
    q = (search or "").strip().lower()
    target_status = (status or "All").strip().upper()
    target_sev = (severity or "All").strip().upper()

    filtered: list[dict[str, Any]] = []
    for ticket in tickets:
        if q:
            haystack = " ".join(
                str(ticket.get(field) or "")
                for field in ("ID", "Title", "Service", "Category", "Runbook", "Description")
            ).lower()
            if q not in haystack:
                continue

        if target_status != "ALL" and str(ticket.get("Status") or "").upper() != target_status:
            continue

        if target_sev != "ALL" and str(ticket.get("Priority") or "").upper() != target_sev:
            continue

        filtered.append(ticket)
    return filtered
