"""Unified client bridging FastAPI backend and deliberate standalone demo mode."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import time
from typing import Any, Callable
from urllib.error import HTTPError, URLError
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
from agent.tools import TOOL_REGISTRY, get_infra_state, list_tools, reset_infra_state
from rag.rag_engine import get_runbook_by_id, list_all_runbooks, retrieve_runbook


DEFAULT_API_URL = os.environ.get("SENTINEL_API_URL", "http://127.0.0.1:8000").rstrip("/")
DEFAULT_API_TOKEN = os.environ.get("SENTINEL_API_TOKEN", "").strip()


class BackendAPIError(RuntimeError):
    """Raised when a backend API call fails so the UI surfaces the real error."""


def _http_json(
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
    timeout: float = 2.0,
    base_url: str = DEFAULT_API_URL,
    api_token: str = DEFAULT_API_TOKEN,
) -> Any:
    url = f"{base_url}{path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers: dict[str, str] = {}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if api_token:
        headers["X-Sentinel-Token"] = api_token
    req = Request(url, data=data, headers=headers, method=method)
    try:
        with urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except HTTPError as exc:
        detail = ""
        try:
            body = json.loads(exc.read().decode("utf-8"))
            detail = body.get("detail") or str(body)
        except Exception:
            detail = exc.reason or str(exc)
        raise BackendAPIError(f"Backend HTTP {exc.code} on {method} {path}: {detail}") from exc
    except (URLError, OSError, ValueError) as exc:
        raise BackendAPIError(f"Backend unreachable on {method} {path}: {exc}") from exc


def is_backend_online(base_url: str = DEFAULT_API_URL) -> bool:
    """Return True if the FastAPI backend /health endpoint responds."""
    try:
        res = _http_json("GET", "/health", timeout=0.25, base_url=base_url)
        return isinstance(res, dict) and res.get("status") == "ok"
    except BackendAPIError:
        return False


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _now_label() -> str:
    return datetime.now().strftime("%I:%M %p")


def _normalize_execution(raw: dict[str, Any] | None) -> dict[str, Any] | None:
    """Normalize backend execution_logs entries and SafeExecutor outputs to one shape."""
    if not raw or not isinstance(raw, dict):
        return None
    normalized = dict(raw)
    normalized["tool"] = raw.get("tool") or raw.get("tool_name") or "unknown"
    if "verification" not in normalized and "verification_result" in raw:
        normalized["verification"] = raw.get("verification_result")
    if "approval" not in normalized and raw.get("approval_id"):
        normalized["approval"] = {"approval_id": raw.get("approval_id")}
    return normalized


def _normalize_ticket(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize either backend Ticket schema or standalone session ticket into UI dict."""
    ticket_id = raw.get("ticket_id") or raw.get("ID") or "INC-000"
    severity = str(raw.get("severity") or raw.get("Priority") or "MEDIUM").upper()
    status = str(raw.get("status") or raw.get("Status") or "OPEN").upper()
    created_at = raw.get("created_at") or raw.get("Created") or _now_iso()
    return {
        "ID": ticket_id,
        "Title": raw.get("title") or raw.get("Title") or "Untitled Incident",
        "Service": raw.get("service") or raw.get("Service") or "unknown",
        "Category": str(raw.get("category") or raw.get("Category") or "general").title(),
        "Priority": severity.title(),
        "Status": status,
        "Runbook": raw.get("matched_runbook_id") or raw.get("Runbook") or "—",
        "Created": created_at,
        "Description": raw.get("description") or raw.get("Description") or "",
        "RootCause": raw.get("root_cause") or raw.get("RootCause") or "",
        "is_sample": bool(raw.get("is_sample", False)),
        "raw": raw,
    }


class SentinelClient:
    """Provides a single, honest interface for all Streamlit pages."""

    def __init__(
        self,
        session_state: Any,
        base_url: str = DEFAULT_API_URL,
        api_token: str = DEFAULT_API_TOKEN,
        standalone_mode: bool | None = None,
    ) -> None:
        self.state = session_state
        self.base_url = base_url
        self.api_token = api_token
        if standalone_mode is True:
            self.backend_online = False
        elif hasattr(session_state, "__dict__") or isinstance(session_state, dict):
            # Cache backend probe briefly in session_state to avoid TCP timeout lag on every UI click
            cache_key = f"_backend_probe_{base_url}"
            now_ts = datetime.now(timezone.utc).timestamp()
            cached = (
                session_state.get(cache_key)
                if isinstance(session_state, dict)
                else getattr(session_state, cache_key, None)
            )
            if isinstance(cached, tuple) and len(cached) == 2 and (now_ts - cached[1]) < 10.0:
                self.backend_online = bool(cached[0])
            else:
                self.backend_online = is_backend_online(base_url)
                if isinstance(session_state, dict):
                    session_state[cache_key] = (self.backend_online, now_ts)
                else:
                    setattr(session_state, cache_key, (self.backend_online, now_ts))
        else:
            self.backend_online = is_backend_online(base_url)
        if standalone_mode is None:
            self.standalone_mode = not self.backend_online
        else:
            self.standalone_mode = standalone_mode
        self.last_error: str | None = None

    def _use_backend(self) -> bool:
        return not self.standalone_mode

    def get_runbooks(self, query: str = "", top_k: int = 10) -> list[dict[str, Any]]:
        if self._use_backend():
            try:
                if query.strip():
                    data = _http_json(
                        "POST",
                        "/api/runbooks/search",
                        {"query": query.strip(), "top_k": top_k},
                        base_url=self.base_url,
                        api_token=self.api_token,
                    )
                    if isinstance(data, dict):
                        return list(data.get("matches", []))
                    return list(data) if isinstance(data, list) else []
                data = _http_json(
                    "GET",
                    "/api/runbooks",
                    base_url=self.base_url,
                    api_token=self.api_token,
                )
                if isinstance(data, dict):
                    return list(data.get("runbooks", []))
                return list(data) if isinstance(data, list) else []
            except BackendAPIError as exc:
                self.last_error = str(exc)
                return []

        if query.strip():
            return retrieve_runbook(query.strip(), top_k=top_k)
        return list_all_runbooks()

    def get_runbook(self, runbook_id: str) -> dict[str, Any] | None:
        if self._use_backend():
            try:
                return _http_json(
                    "GET",
                    f"/api/runbooks/{runbook_id}",
                    base_url=self.base_url,
                    api_token=self.api_token,
                )
            except BackendAPIError as exc:
                self.last_error = str(exc)
                return None
        return get_runbook_by_id(runbook_id)

    def get_infra(self) -> dict[str, dict[str, Any]]:
        if self._use_backend():
            try:
                data = _http_json(
                    "GET",
                    "/api/infra/state",
                    base_url=self.base_url,
                    api_token=self.api_token,
                )
                return dict(data.get("services", {})) if isinstance(data, dict) else {}
            except BackendAPIError as exc:
                self.last_error = str(exc)
                return {}
        return get_infra_state()

    def reset_demo(self, include_db: bool = False) -> None:
        if self._use_backend():
            suffix = "?include_db=true" if include_db else ""
            _http_json(
                "POST",
                f"/api/infra/reset{suffix}",
                {},
                base_url=self.base_url,
                api_token=self.api_token,
            )
            return
        reset_infra_state()
        reset_approvals()

    def get_tools(self) -> list[dict[str, Any]]:
        if self._use_backend():
            try:
                data = _http_json(
                    "GET",
                    "/api/tools",
                    base_url=self.base_url,
                    api_token=self.api_token,
                )
                return list(data.get("tools", [])) if isinstance(data, dict) else []
            except BackendAPIError as exc:
                self.last_error = str(exc)
                return []
        return list_tools()

    def get_tickets(self) -> list[dict[str, Any]]:
        if self._use_backend():
            try:
                data = _http_json(
                    "GET",
                    "/api/tickets",
                    base_url=self.base_url,
                    api_token=self.api_token,
                )
                items = data.get("tickets", []) if isinstance(data, dict) else []
                return [_normalize_ticket(item) for item in items]
            except BackendAPIError as exc:
                self.last_error = str(exc)
                return []
        return [_normalize_ticket(item) for item in self.state.incidents]

    def create_and_triage_incident(
        self,
        title: str,
        description: str,
        service: str | None = None,
        severity: str = "HIGH",
        auto_execute: bool = True,
        on_step: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        """Create an incident without side effects, then run triage exactly once."""
        pid = os.getpid()
        trace: list[dict[str, Any]] = []

        def _record(step: dict[str, Any]) -> None:
            trace.append(step)
            if on_step is not None:
                on_step(step)

        if self._use_backend():
            t0 = time.perf_counter()
            created = _http_json(
                "POST",
                "/api/tickets",
                {
                    "title": title,
                    "description": description,
                    "service": service,
                    "severity": severity.upper(),
                    "auto_triage": False,
                    "auto_execute": False,
                },
                base_url=self.base_url,
                api_token=self.api_token,
            )
            t1 = time.perf_counter()
            ticket_id = created.get("ticket_id")
            _record(
                {
                    "Stage": "1. Ticket Ingest & SQLite Persist",
                    "Module": "backend/routes/tickets.py -> database/repository.py",
                    "Runtime": f"FastAPI ({self.base_url})",
                    "PID": pid,
                    "Status": "DONE",
                    "Duration (ms)": round((t1 - t0) * 1000, 2),
                    "Output": f"Created {ticket_id} in SQLite tickets table",
                }
            )

            t2 = time.perf_counter()
            triaged = _http_json(
                "POST",
                f"/api/tickets/{ticket_id}/triage",
                {"auto_execute": auto_execute},
                timeout=5.0,
                base_url=self.base_url,
                api_token=self.api_token,
            )
            t3 = time.perf_counter()
            exec_logs = triaged.get("execution_logs") or []
            last_exec = _normalize_execution(exec_logs[-1]) if exec_logs else None
            ai_analysis = triaged.get("ai_analysis") or {}
            _record(
                {
                    "Stage": "2. AI Engine + RAG Triage",
                    "Module": "ai_engine/ai_engine.py + rag/retriever.py",
                    "Runtime": f"FastAPI ({self.base_url})",
                    "PID": pid,
                    "Status": "DONE",
                    "Duration (ms)": round((t3 - t2) * 1000, 2),
                    "Output": (
                        f"category={triaged.get('category')} · "
                        f"runbook={triaged.get('matched_runbook_id') or 'none'} · "
                        f"confidence={ai_analysis.get('confidence', 'n/a')}"
                    ),
                }
            )
            if last_exec:
                ver = last_exec.get("verification") or {}
                _record(
                    {
                        "Stage": "3. SafeExecutor & Verifier",
                        "Module": "agent/executor.py -> agent/verifier.py",
                        "Runtime": f"FastAPI ({self.base_url})",
                        "PID": pid,
                        "Status": str(last_exec.get("status", "DONE")),
                        "Duration (ms)": 0.0,
                        "Output": (
                            f"tool={last_exec.get('tool')} · "
                            f"verified={ver.get('verified', 'pending')}"
                        ),
                    }
                )
            return {
                "ticket": _normalize_ticket(triaged),
                "execution": last_exec,
                "trace": trace,
            }

        # Standalone mode: execute Member 1 (AI Engine) + Member 2 (RAG + SafeExecutor) directly
        t0 = time.perf_counter()
        ai_result: dict[str, Any] = {}
        try:
            from ai_engine.ai_engine import analyse_incident  # type: ignore

            ai_result = analyse_incident(f"{title}\n{description}".strip()) or {}
        except Exception:
            ai_result = {}
        t1 = time.perf_counter()
        _record(
            {
                "Stage": "1. AI Engine Triage",
                "Module": "ai_engine/classifier.py + diagnosis.py + planner.py",
                "Runtime": "Local Python Runtime",
                "PID": pid,
                "Status": "DONE",
                "Duration (ms)": round((t1 - t0) * 1000, 2),
                "Output": (
                    f"category={ai_result.get('category', 'auto')} · "
                    f"severity={ai_result.get('severity', severity)} · "
                    f"confidence={ai_result.get('confidence', 'rag-fallback')}"
                ),
            }
        )

        t2 = time.perf_counter()
        query = f"{title} {description} {service or ''}".strip()
        matches = retrieve_runbook(query, top_k=1, service=service)
        top_rb = matches[0] if matches else None
        t3 = time.perf_counter()
        _record(
            {
                "Stage": "2. Hybrid RAG Retrieval",
                "Module": "rag/retriever.py -> retrieve_runbook()",
                "Runtime": "Local Python Runtime",
                "PID": pid,
                "Status": "DONE" if top_rb else "NO_MATCH",
                "Duration (ms)": round((t3 - t2) * 1000, 2),
                "Output": (
                    f"matched={top_rb['id']} (score={top_rb.get('score', 'n/a')})"
                    if top_rb
                    else "No matching runbook"
                ),
            }
        )

        ticket_id = f"INC-{self.state.counter}"
        self.state.counter += 1

        resolved_service = service or (top_rb["service"] if top_rb else "unknown")
        resolved_category = top_rb["category"] if top_rb else str(ai_result.get("category") or "general")
        matched_rb_id = top_rb["id"] if top_rb else "—"

        exec_result: dict[str, Any] | None = None
        new_status = "IN_PROGRESS" if top_rb else "OPEN"

        if auto_execute and top_rb and top_rb.get("recommended_tools"):
            tools = top_rb["recommended_tools"]
            target_tool = next((t for t in tools if not t.startswith("check_")), tools[0])
            spec = TOOL_REGISTRY.get(target_tool, {})
            params = {"service": resolved_service} if "service" in spec.get("required_params", []) else {}
            t4 = time.perf_counter()
            exec_result = execute_tool(
                tool_name=target_tool,
                params=params,
                ticket_id=ticket_id,
                runbook_id=matched_rb_id,
            )
            t5 = time.perf_counter()
            if exec_result["status"] == "EXECUTED":
                new_status = "RESOLVED"
            elif exec_result["status"] == "AWAITING_APPROVAL":
                new_status = "AWAITING_APPROVAL"
            else:
                new_status = "INVESTIGATING"

            ver = exec_result.get("verification") or {}
            _record(
                {
                    "Stage": "3. Risk Gate & SafeExecutor",
                    "Module": "agent/executor.py -> SafeExecutor.execute_tool()",
                    "Runtime": "Local Python Runtime",
                    "PID": pid,
                    "Status": exec_result["status"],
                    "Duration (ms)": round((t5 - t4) * 1000, 2),
                    "Output": (
                        f"tool={target_tool} · risk={exec_result.get('risk_level')} · "
                        f"verified={ver.get('verified', 'awaiting_approval')}"
                    ),
                }
            )
        else:
            _record(
                {
                    "Stage": "3. Risk Gate & SafeExecutor",
                    "Module": "agent/executor.py -> SafeExecutor.execute_tool()",
                    "Runtime": "Local Python Runtime",
                    "PID": pid,
                    "Status": "SKIPPED",
                    "Duration (ms)": 0.0,
                    "Output": "auto_execute=False or no recommended tools",
                }
            )

        ticket = {
            "ID": ticket_id,
            "Title": title,
            "Service": resolved_service,
            "Category": resolved_category.title(),
            "Priority": severity.title(),
            "Status": new_status,
            "Runbook": matched_rb_id,
            "Created": _now_iso(),
            "Description": description,
            "RootCause": top_rb["title"] if top_rb else (ai_result.get("root_cause") or "Pending analysis"),
            "is_sample": False,
        }
        self.state.incidents.insert(0, ticket)
        self.state.logs.insert(
            0,
            {
                "time": _now_label(),
                "type": "Triage & RAG",
                "message": f"{ticket_id} matched {matched_rb_id} ({resolved_service}) → status={new_status}.",
            },
        )
        return {
            "ticket": _normalize_ticket(ticket),
            "execution": exec_result,
            "runbook": top_rb,
            "trace": trace,
        }

    def run_tool(
        self,
        tool_name: str,
        params: dict[str, Any],
        ticket_id: str = "INC-MANUAL",
    ) -> dict[str, Any]:
        pid = os.getpid()
        t0 = time.perf_counter()
        if self._use_backend():
            data = _http_json(
                "POST",
                f"/api/tickets/{ticket_id}/execute",
                {"tool_name": tool_name, "params": params},
                timeout=5.0,
                base_url=self.base_url,
                api_token=self.api_token,
            )
            t1 = time.perf_counter()
            res = data.get("execution", data) if isinstance(data, dict) else data
            if isinstance(res, dict):
                res["pipeline_trace"] = [
                    {
                        "Stage": "1. HTTP Tool Dispatch & SafeExecutor",
                        "Module": "backend/routes/tickets.py -> agent/executor.py",
                        "Runtime": f"FastAPI ({self.base_url})",
                        "PID": pid,
                        "Status": str(res.get("status", "DONE")),
                        "Duration (ms)": round((t1 - t0) * 1000, 2),
                        "Output": f"{tool_name}({params.get('service', '')}) -> {res.get('status')}",
                    }
                ]
            return res

        result = execute_tool(tool_name=tool_name, params=params, ticket_id=ticket_id)
        t1 = time.perf_counter()
        ver = result.get("verification") or {}
        result["pipeline_trace"] = [
            {
                "Stage": "1. Parameter & Risk Validation",
                "Module": "agent/executor.py -> SafeExecutor.execute_tool()",
                "Runtime": "Local Python Runtime",
                "PID": pid,
                "Status": str(result.get("status", "DONE")),
                "Duration (ms)": round((t1 - t0) * 1000, 2),
                "Output": f"tool={tool_name} · risk={result.get('risk_level')}",
            },
            {
                "Stage": "2. Verifier & Audit",
                "Module": "agent/verifier.py -> verify_remediation()",
                "Runtime": "Local Python Runtime",
                "PID": pid,
                "Status": "VERIFIED" if ver.get("verified") else str(result.get("status", "PENDING")),
                "Duration (ms)": 0.0,
                "Output": f"checks_passed={len(ver.get('checks_passed') or [])}",
            },
        ]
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
        if self._use_backend():
            try:
                data = _http_json(
                    "GET",
                    "/api/approvals?status=PENDING",
                    base_url=self.base_url,
                    api_token=self.api_token,
                )
                return list(data.get("approvals", [])) if isinstance(data, dict) else []
            except BackendAPIError as exc:
                self.last_error = str(exc)
                return []
        return list_pending_approvals()

    def approve_and_execute(
        self, approval_id: str, reviewer: str = "sre-oncall", comment: str = "Approved in UI"
    ) -> dict[str, Any]:
        if self._use_backend():
            return _http_json(
                "POST",
                f"/api/approvals/{approval_id}/approve",
                {"reviewer": reviewer, "comment": comment, "execute_on_approve": True},
                timeout=5.0,
                base_url=self.base_url,
                api_token=self.api_token,
            )

        approve_request(approval_id, reviewer=reviewer, comment=comment)
        res = execute_approved_action(approval_id)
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
        if self._use_backend():
            return _http_json(
                "POST",
                f"/api/approvals/{approval_id}/reject",
                {"reviewer": reviewer, "comment": reason},
                base_url=self.base_url,
                api_token=self.api_token,
            )

        res = reject_request(approval_id, reviewer=reviewer, reason=reason)
        ticket_id = res.get("ticket_id")
        if ticket_id:
            for item in self.state.incidents:
                if item.get("ID") == ticket_id:
                    item["Status"] = "REJECTED"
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
        if self._use_backend():
            try:
                data = _http_json(
                    "GET",
                    "/api/audit-log",
                    base_url=self.base_url,
                    api_token=self.api_token,
                )
                return list(data.get("audit_log", [])) if isinstance(data, dict) else []
            except BackendAPIError as exc:
                self.last_error = str(exc)
                return []
        return get_audit_log()
