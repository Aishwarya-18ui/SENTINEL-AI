"""Safe tool execution orchestrator combining parameter validation, approval gating, and verification."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from agent.approval import ApprovalManager, ApprovalStatus, approval_manager
from agent.tools import TOOL_REGISTRY
from agent.verifier import verify_remediation


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _coerce_params(
    call_params: dict[str, Any], optional_defaults: dict[str, Any]
) -> dict[str, Any]:
    """Coerce stringified LLM parameters (bool/int) based on tool default types."""
    coerced = dict(call_params)
    for key, val in coerced.items():
        if key not in optional_defaults or not isinstance(val, str):
            continue
        default_val = optional_defaults[key]
        stripped = val.strip()
        if isinstance(default_val, bool):
            lowered = stripped.lower()
            if lowered in {"true", "1", "yes"}:
                coerced[key] = True
            elif lowered in {"false", "0", "no"}:
                coerced[key] = False
            else:
                raise ValueError(f"Invalid boolean value '{val}' for parameter '{key}'.")
        elif isinstance(default_val, int):
            try:
                coerced[key] = int(stripped)
            except ValueError as exc:
                raise ValueError(
                    f"Invalid integer value '{val}' for parameter '{key}'."
                ) from exc
    return coerced


class SafeExecutor:
    """Validates, gates, executes, and verifies SRE diagnostic/remediation tools."""

    def __init__(self, approvals: ApprovalManager | None = None) -> None:
        self.approvals = approvals or approval_manager

    def execute_tool(
        self,
        tool_name: str,
        params: dict[str, Any] | None = None,
        ticket_id: str = "INC-000",
        approval_id: str | None = None,
        verify: bool = True,
        runbook_id: str | None = None,
    ) -> dict[str, Any]:
        """Execute a registered tool with parameter validation, approval gating, and verification."""
        log: list[str] = []
        call_params = dict(params or {})

        spec = TOOL_REGISTRY.get(tool_name)
        if spec is None:
            return {
                "status": "FAILED",
                "tool": tool_name,
                "params": call_params,
                "risk_level": "UNKNOWN",
                "error": f"Unknown tool '{tool_name}'.",
                "tool_result": None,
                "verification": None,
                "approval": None,
                "execution_log": [f"ERROR: Unknown tool '{tool_name}'."],
                "timestamp": _utc_now(),
            }

        risk_level = spec["risk_level"]
        log.append(f"Validated tool '{tool_name}' (risk_level={risk_level}).")

        # Validate required parameters
        missing = [
            req
            for req in spec["required_params"]
            if req not in call_params or call_params[req] in (None, "")
        ]
        if missing:
            err = f"Missing required parameter(s) for '{tool_name}': {', '.join(missing)}"
            log.append(f"ERROR: {err}")
            return {
                "status": "FAILED",
                "tool": tool_name,
                "params": call_params,
                "risk_level": risk_level,
                "error": err,
                "tool_result": None,
                "verification": None,
                "approval": None,
                "execution_log": log,
                "timestamp": _utc_now(),
            }

        # Reject unknown parameters to prevent unexpected kwargs
        allowed_keys = set(spec["required_params"]) | set(spec["optional_params"].keys())
        unknown_keys = set(call_params.keys()) - allowed_keys
        if unknown_keys:
            err = f"Unsupported parameter(s) for '{tool_name}': {', '.join(sorted(unknown_keys))}"
            log.append(f"ERROR: {err}")
            return {
                "status": "FAILED",
                "tool": tool_name,
                "params": call_params,
                "risk_level": risk_level,
                "error": err,
                "tool_result": None,
                "verification": None,
                "approval": None,
                "execution_log": log,
                "timestamp": _utc_now(),
            }

        try:
            call_params = _coerce_params(call_params, spec["optional_params"])
        except ValueError as exc:
            err = str(exc)
            log.append(f"ERROR: {err}")
            return {
                "status": "FAILED",
                "tool": tool_name,
                "params": call_params,
                "risk_level": risk_level,
                "error": err,
                "tool_result": None,
                "verification": None,
                "approval": None,
                "execution_log": log,
                "timestamp": _utc_now(),
            }

        # Human-in-the-loop approval gate for HIGH-risk tools
        approval_record: dict[str, Any] | None = None
        if self.approvals.requires_approval(tool_name, risk_level=risk_level):
            if approval_id is None:
                approval_record = self.approvals.request_approval(
                    ticket_id=ticket_id,
                    tool_name=tool_name,
                    params=call_params,
                )
                log.append(
                    f"Paused: '{tool_name}' is HIGH risk. Created approval request "
                    f"{approval_record['approval_id']} (AWAITING_APPROVAL)."
                )
                return {
                    "status": "AWAITING_APPROVAL",
                    "tool": tool_name,
                    "params": call_params,
                    "risk_level": risk_level,
                    "tool_result": None,
                    "verification": None,
                    "approval": approval_record,
                    "execution_log": log,
                    "timestamp": _utc_now(),
                }

            approval_record = self.approvals.get_approval_status(approval_id)
            if approval_record is None:
                err = f"Approval ID '{approval_id}' not found."
                log.append(f"ERROR: {err}")
                return {
                    "status": "FAILED",
                    "tool": tool_name,
                    "params": call_params,
                    "risk_level": risk_level,
                    "error": err,
                    "tool_result": None,
                    "verification": None,
                    "approval": None,
                    "execution_log": log,
                    "timestamp": _utc_now(),
                }

            if approval_record["status"] == ApprovalStatus.REJECTED:
                log.append(f"Blocked: approval {approval_id} was REJECTED.")
                return {
                    "status": "REJECTED",
                    "tool": tool_name,
                    "params": call_params,
                    "risk_level": risk_level,
                    "tool_result": None,
                    "verification": None,
                    "approval": approval_record,
                    "execution_log": log,
                    "timestamp": _utc_now(),
                }

            if approval_record["status"] != ApprovalStatus.APPROVED:
                log.append(f"Blocked: approval {approval_id} is {approval_record['status']}.")
                return {
                    "status": "AWAITING_APPROVAL",
                    "tool": tool_name,
                    "params": call_params,
                    "risk_level": risk_level,
                    "tool_result": None,
                    "verification": None,
                    "approval": approval_record,
                    "execution_log": log,
                    "timestamp": _utc_now(),
                }

            log.append(f"Approval {approval_id} verified (APPROVED by {approval_record['reviewer']}).")

        # Execute tool safely
        try:
            tool_result = spec["fn"](**call_params)
            log.append(f"Executed '{tool_name}': {tool_result.get('message', 'OK')}")
        except Exception as exc:
            err = f"Tool execution error in '{tool_name}': {exc}"
            log.append(f"ERROR: {err}")
            return {
                "status": "FAILED",
                "tool": tool_name,
                "params": call_params,
                "risk_level": risk_level,
                "error": err,
                "tool_result": None,
                "verification": None,
                "approval": approval_record,
                "execution_log": log,
                "timestamp": _utc_now(),
            }

        # Run post-remediation verification when applicable
        verification: dict[str, Any] | None = None
        if verify and spec["is_remediation"] and "service" in call_params:
            verification = verify_remediation(
                service=call_params["service"],
                runbook_id=runbook_id,
            )
            log.append(
                f"Post-remediation verification for '{call_params['service']}': "
                f"verified={verification['verified']} (status={verification['status']})."
            )

        return {
            "status": "EXECUTED",
            "tool": tool_name,
            "params": call_params,
            "risk_level": risk_level,
            "tool_result": tool_result,
            "verification": verification,
            "approval": approval_record,
            "execution_log": log,
            "timestamp": _utc_now(),
        }

    def execute_approved_action(
        self,
        approval_id: str,
        verify: bool = True,
        runbook_id: str | None = None,
    ) -> dict[str, Any]:
        """Resume and execute a previously approved HIGH-risk tool request."""
        record = self.approvals.get_approval_status(approval_id)
        if record is None:
            return {
                "status": "FAILED",
                "tool": None,
                "params": {},
                "risk_level": "HIGH",
                "error": f"Approval ID '{approval_id}' not found.",
                "tool_result": None,
                "verification": None,
                "approval": None,
                "execution_log": [f"ERROR: Approval ID '{approval_id}' not found."],
                "timestamp": _utc_now(),
            }

        return self.execute_tool(
            tool_name=record["tool_name"],
            params=record["params"],
            ticket_id=record["ticket_id"],
            approval_id=approval_id,
            verify=verify,
            runbook_id=runbook_id,
        )

    def execute_plan(
        self,
        steps: list[dict[str, Any]],
        ticket_id: str = "INC-000",
        runbook_id: str | None = None,
        verify: bool = True,
    ) -> dict[str, Any]:
        """Execute a multi-step tool sequence, pausing cleanly on AWAITING_APPROVAL or errors."""
        results: list[dict[str, Any]] = []
        overall_status = "EXECUTED"
        pending_approval: dict[str, Any] | None = None
        final_verification: dict[str, Any] | None = None

        for step in steps:
            tool_name = step.get("tool_name", "")
            params = step.get("params") or {}
            res = self.execute_tool(
                tool_name=tool_name,
                params=params,
                ticket_id=ticket_id,
                approval_id=step.get("approval_id"),
                verify=verify,
                runbook_id=runbook_id,
            )
            results.append(res)
            if res.get("verification") is not None:
                final_verification = res["verification"]
            if res["status"] != "EXECUTED":
                overall_status = res["status"]
                pending_approval = res.get("approval")
                break

        return {
            "status": overall_status,
            "ticket_id": ticket_id,
            "runbook_id": runbook_id,
            "steps_completed": sum(1 for r in results if r["status"] == "EXECUTED"),
            "steps_total": len(steps),
            "step_results": results,
            "pending_approval": pending_approval,
            "final_verification": final_verification,
            "timestamp": _utc_now(),
        }


_DEFAULT_EXECUTOR = SafeExecutor()


def execute_tool(
    tool_name: str,
    params: dict[str, Any] | None = None,
    ticket_id: str = "INC-000",
    approval_id: str | None = None,
    verify: bool = True,
    runbook_id: str | None = None,
) -> dict[str, Any]:
    """Execute a tool through the default SafeExecutor."""
    return _DEFAULT_EXECUTOR.execute_tool(
        tool_name=tool_name,
        params=params,
        ticket_id=ticket_id,
        approval_id=approval_id,
        verify=verify,
        runbook_id=runbook_id,
    )


def execute_approved_action(
    approval_id: str,
    verify: bool = True,
    runbook_id: str | None = None,
) -> dict[str, Any]:
    """Execute an approved HIGH-risk action through the default SafeExecutor."""
    return _DEFAULT_EXECUTOR.execute_approved_action(
        approval_id=approval_id,
        verify=verify,
        runbook_id=runbook_id,
    )


def execute_plan(
    steps: list[dict[str, Any]],
    ticket_id: str = "INC-000",
    runbook_id: str | None = None,
    verify: bool = True,
) -> dict[str, Any]:
    """Execute a multi-step tool sequence through the default SafeExecutor."""
    return _DEFAULT_EXECUTOR.execute_plan(
        steps=steps,
        ticket_id=ticket_id,
        runbook_id=runbook_id,
        verify=verify,
    )
