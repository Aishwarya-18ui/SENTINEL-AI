"""Pydantic request and response schemas for the SENTINEL AI REST API."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class TicketCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=200, description="Short alert or incident title")
    description: str = Field(..., min_length=3, description="Detailed alert payload, logs, or symptoms")
    service: str | None = Field(default=None, description="Target service name (optional; auto-detected if omitted)")
    severity: str | None = Field(default=None, description="CRITICAL, HIGH, MEDIUM, or LOW")
    priority: str | None = Field(default=None, description="P1, P2, P3, or P4")
    source: str = Field(default="manual", description="Alert source (e.g., prometheus, pagerduty, manual)")
    reported_by: str = Field(default="sre-operator", description="Reporter identifier")
    auto_triage: bool = Field(default=True, description="Automatically classify, match runbook, and plan")
    auto_execute: bool = Field(default=True, description="Automatically run safe diagnostic/remediation steps")


class TicketUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, min_length=3)
    service: str | None = None
    category: str | None = None
    severity: str | None = None
    priority: str | None = None
    status: str | None = None
    root_cause: str | None = None


class TriageRequest(BaseModel):
    auto_execute: bool = Field(default=True, description="Execute planned safe steps after triage")


class ToolStepSchema(BaseModel):
    tool_name: str = Field(..., min_length=1)
    params: dict[str, Any] = Field(default_factory=dict)
    approval_id: str | None = None


class ToolExecuteRequest(BaseModel):
    tool_name: str = Field(..., min_length=1)
    params: dict[str, Any] = Field(default_factory=dict)
    approval_id: str | None = None
    verify: bool = True
    runbook_id: str | None = None


class PlanExecuteRequest(BaseModel):
    steps: list[ToolStepSchema] = Field(..., min_length=1)
    runbook_id: str | None = None
    verify: bool = True


class ApprovalDecisionRequest(BaseModel):
    reviewer: str = Field(default="sre-oncall", min_length=1)
    comment: str = Field(default="Reviewed by operator.")
    execute_on_approve: bool = Field(
        default=True,
        description="Immediately execute and verify the approved action upon approval",
    )


class RunbookSearchRequest(BaseModel):
    query: str = Field(..., min_length=2)
    top_k: int = Field(default=3, ge=1, le=10)
    category: str | None = None
    service: str | None = None
    min_score: float = Field(default=0.05, ge=0.0, le=1.0)
