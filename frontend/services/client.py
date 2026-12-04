"""Unified client bridging FastAPI backend and in-process RAG/Agent modules."""

from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import sys
from typing import Any
from urllib.error import URLError
from urllib.request import Request, urlopen

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agent.approval import (
    approve_request,
    get_audit_log,
    list_pending_approvals,
    reject_request,
    reset_approvals,
)
from agent.executor import execute_approved_action, execute_tool
from agent.tools import get_infra_state, list_tools, reset_infra_state
from rag.rag_engine import get_runbook_by_id, list_all_runbooks, retrieve_runbook


DEFAULT_API_URL = os.environ.get("SENTINEL_API_URL", "http://127.0.0.1:8000").rstrip("/")


def _http_json(
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
    timeout: float = 1.5,
    base_url: str = DEFAULT_API_URL,
) -> Any:
    url = f"{base_url}{path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = Request(url, data=data, headers=headers, method=method)
    with urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw else {}


def is_backend_online(base_url: str = DEFAULT_API_URL) -> bool:
    """Return True if the FastAPI backend /health endpoint responds."""
    try:
        res = _http_json("GET", "/health", timeout=0.45, base_url=base_url)
        return isinstance(res, dict) and res.get("status") == "ok"
    except (URLError, OSError, ValueError):
        return False


def _now_label() -> str:
    return datetime.now().strftime("%I:%M %p")


def _normalize_ticket(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize either backend Ticket schema or standalone session ticket into UI dict."""
    ticket_id = raw.get("ticket_id") or raw.get("ID") or "INC-000"
    severity = str(raw.get("severity") or raw.get("Priority") or "MEDIUM").upper()
    status = str(raw.get("status") or raw.get("Status") or "OPEN").upper()
    return {
        "ID": ticket_id,
        "Title": raw.get("title") or raw.get("Title") or "Untitled Incident",
        "Service": raw.get("service") or raw.get("Service") or "unknown",
        "Category": str(raw.get("category") or raw.get("Category") or "general").title(),
        "Priority": severity.title(),
        "Status": status,
        "Runbook": raw.get("matched_runbook_id") or raw.get("Runbook") or "—",
        "Created": raw.get("created_at") or raw.get("Created") or _now_label(),
        "Description": raw.get("description") or raw.get("Description") or "",
        "RootCause": raw.get("root_cause") or raw.get("RootCause") or "",
        "raw": raw,
    }


class SentinelClient:
    """Provides a single, smooth interface for all Streamlit pages."""

    def __init__(self, session_state: Any, base_url: str = DEFAULT_API_URL) -> None:
        self.state = session_state
        self.base_url = base_url
        self.backend_online = is_backend_online(base_url)

    def get_runbooks(self, query: str = "", top_k: int = 10) -> list[dict[str, Any]]:
        if self.backend_online:
            try:
                if query.strip():
                    data = _http_json(
                        "POST",
                        "/api/runbooks/search",
                        {"query": query.strip(), "top_k": top_k},
                        base_url=self.base_url,
                    )
                    return data.get("results", data) if isinstance(data, dict) else data
                data = _http_json("GET", "/api/runbooks", base_url=self.base_url)
                return data.get("runbooks", data) if isinstance(data, dict) else data
            except Exception:
                pass
        if query.strip():
            return retrieve_runbook(query.strip(), top_k=top_k)
        return list_all_runbooks()

    def get_runbook(self, runbook_id: str) -> dict[str, Any] | None:
        if self.backend_online:
            try:
                return _http_json("GET", f"/api/runbooks/{runbook_id}", base_url=self.base_url)
            except Exception:
                pass
        return get_runbook_by_id(runbook_id)

    def get_infra(self) -> dict[str, dict[str, Any]]:
        if self.backend_online:
            try:
                data = _http_json("GET", "/api/infra/state", base_url=self.base_url)
                return data.get("services", data) if isinstance(data, dict) else data
            except Exception:
                pass
        return get_infra_state()

    def reset_demo(self) -> None:
        if self.backend_online:
            try:
                _http_json("POST", "/api/infra/reset", {}, base_url=self.base_url)
            except Exception:
                pass
        reset_infra_state()
        reset_approvals()

    def get_tools(self) -> list[dict[str, Any]]:
        if self.backend_online:
            try:
                data = _http_json("GET", "/api/tools", base_url=self.base_url)
                return data.get("tools", data) if isinstance(data, dict) else data
            except Exception:
                pass
        return list_tools()

    def get_tickets(self) -> list[dict[str, Any]]:
        if self.backend_online:
            try:
                data = _http_json("GET", "/api/tickets", base_url=self.base_url)
                items = data.get("tickets", data) if isinstance(data, dict) else data
                return [_normalize_ticket(item) for item in items]
            except Exception:
                pass
        return [_normalize_ticket(item) for item in self.state.get("incidents", [])]

    def create_and_triage_incident(
        self,
        title: str,
        description: str,
        service: str | None = None,
        severity: str = "HIGH",
        auto_execute: bool = True,
    ) -> dict[str, Any]:
        """Create an incident, match its runbook via RAG, and optionally run remediation."""
        if self.backend_online:
            try:
                created = _http_json(
                    "POST",
                    "/api/tickets",
                    {
                        "title": title,
                        "description": description,
                        "service": service,
                        "severity": severity.upper(),
                    },
                    base_url=self.base_url,
                )
                ticket_id = created.get("ticket_id")
                triaged = _http_json(
                    "POST",
                    f"/api/tickets/{ticket_id}/triage",
                    {"auto_execute": auto_execute},
                    timeout=5.0,
                    base_url=self.base_url,
                )
                return {"ticket": _normalize_ticket(triaged), "execution": triaged}
            except Exception:
                pass

        # In-process standalone fallback using Member 2 RAG + SafeExecutor
        query = f"{title} {description} {service or ''}".strip()
        matches = retrieve_runbook(query, top_k=1, service=service)
        top_rb = matches[0] if matches else None

        ticket_id = f"INC-{self.state.counter}"
        self.state.counter += 1

        resolved_service = service or (top_rb["service"] if top_rb else "unknown")
        resolved_category = top_rb["category"] if top_rb else "general"
        matched_rb_id = top_rb["id"] if top_rb else "—"

        exec_result: dict[str, Any] | None = None
        new_status = "OPEN"

        if auto_execute and top_rb and top_rb.get("recommended_tools"):
            # Pick the first remediation tool (skipping diagnostic-only if a remediation tool exists)
            tools = top_rb["recommended_tools"]
            target_tool = next(
                (t for t in tools if not t.startswith("check_")),
                tools[0],
            )
            exec_result = execute_tool(
                tool_name=target_tool,
                params={"service": resolved_service},
                ticket_id=ticket_id,
                runbook_id=matched_rb_id,
            )
            if exec_result["status"] == "EXECUTED":
                new_status = "RESOLVED"
            elif exec_result["status"] == "AWAITING_APPROVAL":
                new_status = "AWAITING_APPROVAL"
            else:
                new_status = "INVESTIGATING"

        ticket = {
            "ID": ticket_id,
            "Title": title,
            "Service": resolved_service,
            "Category": resolved_category.title(),
            "Priority": severity.title(),
            "Status": new_status,
            "Runbook": matched_rb_id,
            "Created": _now_label(),
            "Description": description,
            "RootCause": top_rb["title"] if top_rb else "Pending analysis",
        }
        self.state.incidents.insert(0, ticket)

        self.state.logs.insert(
            0,
            {
                "time": _now_label(),
                "type": "Triage & RAG",
                "message": (
                    f"{ticket_id} matched {matched_rb_id} ({resolved_service}) "
                    f"→ status={new_status}."
                ),
            },
        )
        return {"ticket": _normalize_ticket(ticket), "execution": exec_result, "runbook": top_rb}

    def run_tool(
        self,
        tool_name: str,
        params: dict[str, Any],
        ticket_id: str = "INC-MANUAL",
    ) -> dict[str, Any]:
        result = execute_tool(tool_name=tool_name, params=params, ticket_id=ticket_id)
        self.state.logs.insert(
            0,
            {
                "time": _now_label(),
                "type": f"Tool ({result['status']})",
                "message": f"{tool_name}({params.get('service', '')}) → {result['status']}",
            },
        )
        return result

    def get_pending_approvals(self) -> list[dict[str, Any]]:
        if self.backend_online:
            try:
                data = _http_json("GET", "/api/approvals?status=PENDING", base_url=self.base_url)
                return data.get("approvals", data) if isinstance(data, dict) else data
            except Exception:
                pass
        return list_pending_approvals()

    def approve_and_execute(
        self, approval_id: str, reviewer: str = "sre-oncall", comment: str = "Approved in UI"
    ) -> dict[str, Any]:
        if self.backend_online:
            try:
                return _http_json(
                    "POST",
                    f"/api/approvals/{approval_id}/approve",
                    {"reviewer": reviewer, "comment": comment},
                    timeout=5.0,
                    base_url=self.base_url,
                )
            except Exception:
                pass
        approve_request(approval_id, reviewer=reviewer, comment=comment)
        res = execute_approved_action(approval_id)
        # Update matching ticket status in standalone session state
        ticket_id = (res.get("approval") or {}).get("ticket_id")
        if ticket_id:
            for item in self.state.incidents:
                if item.get("ID") == ticket_id:
                    item["Status"] = "RESOLVED" if res["status"] == "EXECUTED" else item["Status"]
        self.state.logs.insert(
            0,
            {
                "time": _now_label(),
                "type": "Approval Granted",
                "message": f"{approval_id} approved by {reviewer} → {res['status']}",
            },
        )
        return res

    def reject(
        self, approval_id: str, reviewer: str = "sre-oncall", reason: str = "Rejected in UI"
    ) -> dict[str, Any]:
        if self.backend_online:
            try:
                return _http_json(
                    "POST",
                    f"/api/approvals/{approval_id}/reject",
                    {"reviewer": reviewer, "reason": reason},
                    base_url=self.base_url,
                )
            except Exception:
                pass
        res = reject_request(approval_id, reviewer=reviewer, reason=reason)
        ticket_id = res.get("ticket_id")
        if ticket_id:
            for item in self.state.incidents:
                if item.get("ID") == ticket_id:
                    item["Status"] = "ESCALATED"
        self.state.logs.insert(
            0,
            {
                "time": _now_label(),
                "type": "Approval Rejected",
                "message": f"{approval_id} rejected by {reviewer}: {reason}",
            },
        )
        return res

    def get_audit_entries(self) -> list[dict[str, Any]]:
        if self.backend_online:
            try:
                data = _http_json("GET", "/api/audit-log", base_url=self.base_url)
                return data.get("audit_log", data) if isinstance(data, dict) else data
            except Exception:
                pass
        return get_audit_log()
