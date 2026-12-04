"""Human-in-the-loop approval gate and audit log for HIGH-risk remediation tools."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from typing import Any
import uuid

from agent.tools import get_tool_spec


class ApprovalStatus:
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


def compute_plan_hash(
    ticket_id: str, tool_name: str, params: dict[str, Any]
) -> str:
    """Compute a deterministic SHA-256 hash binding approval to exact action and parameters."""
    canonical = json.dumps(
        {"ticket_id": ticket_id, "tool_name": tool_name, "params": params},
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def _copy_record(record: dict[str, Any]) -> dict[str, Any]:
    copied = dict(record)
    copied["params"] = dict(record.get("params", {}))
    return copied


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ApprovalManager:
    """Manages approval requests, reviewer decisions, and immutable audit logs."""

    def __init__(self) -> None:
        self._requests: dict[str, dict[str, Any]] = {}
        self._audit_log: list[dict[str, Any]] = []

    def requires_approval(self, tool_name: str, risk_level: str | None = None) -> bool:
        """Return True if the tool is classified as HIGH risk and requires human approval."""
        resolved_risk = risk_level
        if resolved_risk is None:
            spec = get_tool_spec(tool_name)
            resolved_risk = spec["risk_level"] if spec else "HIGH"
        return str(resolved_risk).upper() == "HIGH"

    def request_approval(
        self,
        ticket_id: str,
        tool_name: str,
        params: dict[str, Any],
        reason: str = "",
        requested_by: str = "sentinel-agent",
    ) -> dict[str, Any]:
        """Create a PENDING approval request and record it in the audit log."""
        approval_id = f"APR-{uuid.uuid4().hex[:8].upper()}"
        spec = get_tool_spec(tool_name)
        risk_level = spec["risk_level"] if spec else "HIGH"

        plan_hash = compute_plan_hash(ticket_id, tool_name, params)
        record = {
            "approval_id": approval_id,
            "ticket_id": ticket_id,
            "tool_name": tool_name,
            "params": deepcopy(params),
            "plan_hash": plan_hash,
            "consumed": False,
            "risk_level": risk_level,
            "reason": reason or f"Execution of tool '{tool_name}' requires human approval.",
            "requested_by": requested_by,
            "status": ApprovalStatus.PENDING,
            "reviewer": None,
            "decision_comment": None,
            "created_at": _utc_now(),
            "updated_at": _utc_now(),
        }
        self._requests[approval_id] = record
        self._append_audit("APPROVAL_REQUESTED", record)
        return deepcopy(record)

    def approve_request(
        self,
        approval_id: str,
        reviewer: str = "sre-oncall",
        comment: str = "Approved by operator.",
    ) -> dict[str, Any]:
        """Approve a pending request so the executor can proceed."""
        record = self._get_or_raise(approval_id)
        if record["status"] != ApprovalStatus.PENDING:
            raise ValueError(
                f"Approval '{approval_id}' is already {record['status']} and cannot be approved."
            )
        record["status"] = ApprovalStatus.APPROVED
        record["reviewer"] = reviewer
        record["decision_comment"] = comment
        record["updated_at"] = _utc_now()
        self._append_audit("APPROVAL_GRANTED", record)
        return deepcopy(record)

    def reject_request(
        self,
        approval_id: str,
        reviewer: str = "sre-oncall",
        reason: str = "Rejected by operator.",
    ) -> dict[str, Any]:
        """Reject a pending request and block execution."""
        record = self._get_or_raise(approval_id)
        if record["status"] != ApprovalStatus.PENDING:
            raise ValueError(
                f"Approval '{approval_id}' is already {record['status']} and cannot be rejected."
            )
        record["status"] = ApprovalStatus.REJECTED
        record["reviewer"] = reviewer
        record["decision_comment"] = reason
        record["updated_at"] = _utc_now()
        self._append_audit("APPROVAL_REJECTED", record)
        return _copy_record(record)

    def get_approval_status(self, approval_id: str) -> dict[str, Any] | None:
        """Fetch an approval record by approval_id."""
        record = self._requests.get(approval_id)
        return _copy_record(record) if record else None

    def list_pending_approvals(self, ticket_id: str | None = None) -> list[dict[str, Any]]:
        """List all PENDING approval requests, optionally filtered by ticket_id."""
        return [
            _copy_record(req)
            for req in self._requests.values()
            if req["status"] == ApprovalStatus.PENDING
            and (ticket_id is None or req["ticket_id"] == ticket_id)
        ]

    def get_audit_log(self, ticket_id: str | None = None) -> list[dict[str, Any]]:
        """Return audit log entries, optionally filtered by ticket_id."""
        if ticket_id is None:
            return [dict(entry) for entry in self._audit_log]
        return [
            dict(entry)
            for entry in self._audit_log
            if entry.get("ticket_id") == ticket_id
        ]

    def verify_binding(
        self,
        approval_id: str,
        ticket_id: str,
        tool_name: str,
        params: dict[str, Any],
    ) -> tuple[bool, str]:
        """Verify an approval is APPROVED, unconsumed, and bound to the exact tool/params."""
        record = self._requests.get(approval_id)
        if record is None:
            return False, f"Approval ID '{approval_id}' not found."
        if record["status"] == ApprovalStatus.REJECTED:
            return False, f"Approval '{approval_id}' was REJECTED."
        if record["status"] != ApprovalStatus.APPROVED:
            return False, f"Approval '{approval_id}' is {record['status']}."
        if record.get("consumed", False):
            return False, f"Approval '{approval_id}' has already been consumed."
        expected_hash = record.get("plan_hash") or compute_plan_hash(
            record["ticket_id"], record["tool_name"], record.get("params", {})
        )
        actual_hash = compute_plan_hash(ticket_id, tool_name, params)
        if expected_hash != actual_hash:
            return (
                False,
                f"Approval mismatch for '{approval_id}': proposed action or parameters changed since approval.",
            )
        return True, "OK"

    def mark_consumed(self, approval_id: str) -> None:
        """Mark an approved request as consumed so it cannot be replayed."""
        if approval_id in self._requests:
            self._requests[approval_id]["consumed"] = True
            self._requests[approval_id]["updated_at"] = _utc_now()

    def reset(self) -> None:
        """Clear all stored approval requests and audit log entries."""
        self._requests.clear()
        self._audit_log.clear()

    def _get_or_raise(self, approval_id: str) -> dict[str, Any]:
        if approval_id not in self._requests:
            raise KeyError(f"Approval request '{approval_id}' not found.")
        return self._requests[approval_id]

    def _append_audit(self, event: str, record: dict[str, Any]) -> None:
        self._audit_log.append(
            {
                "event": event,
                "approval_id": record["approval_id"],
                "ticket_id": record["ticket_id"],
                "tool_name": record["tool_name"],
                "status": record["status"],
                "reviewer": record["reviewer"],
                "comment": record["decision_comment"] or record["reason"],
                "timestamp": _utc_now(),
            }
        )


approval_manager = ApprovalManager()


def requires_approval(tool_name: str, risk_level: str | None = None) -> bool:
    return approval_manager.requires_approval(tool_name, risk_level=risk_level)


def request_approval(
    ticket_id: str,
    tool_name: str,
    params: dict[str, Any],
    reason: str = "",
    requested_by: str = "sentinel-agent",
) -> dict[str, Any]:
    return approval_manager.request_approval(
        ticket_id=ticket_id,
        tool_name=tool_name,
        params=params,
        reason=reason,
        requested_by=requested_by,
    )


def approve_request(
    approval_id: str, reviewer: str = "sre-oncall", comment: str = "Approved by operator."
) -> dict[str, Any]:
    return approval_manager.approve_request(
        approval_id=approval_id, reviewer=reviewer, comment=comment
    )


def reject_request(
    approval_id: str, reviewer: str = "sre-oncall", reason: str = "Rejected by operator."
) -> dict[str, Any]:
    return approval_manager.reject_request(
        approval_id=approval_id, reviewer=reviewer, reason=reason
    )


def get_approval_status(approval_id: str) -> dict[str, Any] | None:
    return approval_manager.get_approval_status(approval_id)


def list_pending_approvals(ticket_id: str | None = None) -> list[dict[str, Any]]:
    return approval_manager.list_pending_approvals(ticket_id=ticket_id)


def get_audit_log(ticket_id: str | None = None) -> list[dict[str, Any]]:
    return approval_manager.get_audit_log(ticket_id=ticket_id)


def reset_approvals() -> None:
    approval_manager.reset()
