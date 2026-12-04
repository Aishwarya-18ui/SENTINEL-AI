"""SENTINEL AI agent execution, verification, and approval-gating package."""

from agent.approval import (
    ApprovalManager,
    ApprovalStatus,
    approval_manager,
    approve_request,
    get_approval_status,
    get_audit_log,
    list_pending_approvals,
    reject_request,
    request_approval,
    requires_approval,
    reset_approvals,
)
from agent.executor import SafeExecutor, execute_approved_action, execute_plan, execute_tool
from agent.tools import (
    INFRA_STATE,
    TOOL_REGISTRY,
    get_infra_state,
    get_tool_spec,
    list_tools,
    reset_infra_state,
)
from agent.verifier import verify_remediation

__all__ = [
    "ApprovalManager",
    "ApprovalStatus",
    "INFRA_STATE",
    "SafeExecutor",
    "TOOL_REGISTRY",
    "approval_manager",
    "approve_request",
    "execute_approved_action",
    "execute_plan",
    "execute_tool",
    "get_approval_status",
    "get_audit_log",
    "get_infra_state",
    "get_tool_spec",
    "list_pending_approvals",
    "list_tools",
    "reject_request",
    "request_approval",
    "requires_approval",
    "reset_approvals",
    "reset_infra_state",
    "verify_remediation",
]
