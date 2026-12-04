"""Integration orchestrator bridging Member 1 (ai_engine), Member 2 (rag & agent), and Member 4 (database)."""

from __future__ import annotations

from copy import deepcopy
import importlib
from typing import Any

from agent.approval import (
    ApprovalStatus,
    approval_manager,
    approve_request,
    compute_plan_hash,
    get_approval_status,
    reject_request,
)
from agent.executor import execute_approved_action, execute_tool
from agent.tools import INFRA_STATE, TOOL_REGISTRY, get_infra_state, list_tools, reset_infra_state
from database.repository import SentinelRepository
from rag.rag_engine import get_runbook_by_id, list_all_runbooks, retrieve_runbook

SEVERITY_TO_PRIORITY = {
    "CRITICAL": "P1",
    "HIGH": "P2",
    "MEDIUM": "P3",
    "LOW": "P4",
}

VALID_SEVERITIES = set(SEVERITY_TO_PRIORITY.keys())


def _map_priority(severity: str, explicit_priority: str | None = None) -> str:
    if explicit_priority:
        return explicit_priority.upper()
    return SEVERITY_TO_PRIORITY.get(severity.upper(), "P3")


def _infer_service(text: str, explicit_service: str | None, top_runbook: dict[str, Any] | None) -> str | None:
    if explicit_service:
        return explicit_service
    lowered = text.lower()
    for svc in INFRA_STATE:
        if svc.lower() in lowered:
            return svc
    if top_runbook and top_runbook.get("service"):
        return top_runbook["service"]
    return None


def _infer_severity(
    text: str, explicit_severity: str | None, top_runbook: dict[str, Any] | None
) -> str:
    if explicit_severity and explicit_severity.upper() in VALID_SEVERITIES:
        return explicit_severity.upper()
    lowered = text.lower()
    if any(k in lowered for k in ("critical", "crashloop", "down", "outage", "no space left", "5xx", "too many clients")):
        return "CRITICAL"
    if any(k in lowered for k in ("oom", "maxmemory", "expired", "expires", "lag", "latency", "high")):
        return "HIGH"
    if top_runbook and top_runbook.get("severity_default"):
        candidate = str(top_runbook["severity_default"]).upper()
        if candidate in VALID_SEVERITIES:
            return candidate
    return "MEDIUM"


def _build_default_steps(runbook: dict[str, Any] | None, service: str | None) -> list[dict[str, Any]]:
    """Construct an ordered diagnostic -> remediation tool plan from a matched runbook."""
    if not runbook or not service:
        if service and service in INFRA_STATE:
            return [{"tool_name": "check_service_health", "params": {"service": service}}]
        return []

    tools = runbook.get("recommended_tools") or []
    diagnostics: list[dict[str, Any]] = []
    remediations: list[dict[str, Any]] = []

    for tool_name in tools:
        spec = TOOL_REGISTRY.get(tool_name)
        if spec is None:
            continue
        params: dict[str, Any] = {}
        if "service" in spec["required_params"]:
            params["service"] = service
        step = {"tool_name": tool_name, "params": params}
        if spec["is_remediation"]:
            remediations.append(step)
        else:
            diagnostics.append(step)

    return diagnostics + remediations


def _try_member1_ai_engine(
    title: str,
    description: str,
    service: str | None,
    runbooks: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Invoke Member 1's ai_engine module if present in the workspace, else return None."""
    full_description = f"{title}\n{description}".strip()
    observations: dict[str, Any] = {}
    if service and service in INFRA_STATE:
        svc_state = INFRA_STATE[service]
        observations = dict(svc_state)
        if "cpu_pct" in svc_state:
            observations["cpu_usage"] = svc_state["cpu_pct"]
        if "connections_active" in svc_state and svc_state.get("connections_max"):
            observations["connection_pool_usage"] = round(
                (svc_state["connections_active"] / svc_state["connections_max"]) * 100, 1
            )

    # Support Member 1's actual module: ai_engine.ai_engine.analyse_incident
    try:
        sub_mod = importlib.import_module("ai_engine.ai_engine")
        analyse_fn = getattr(sub_mod, "analyse_incident", None)
        if callable(analyse_fn):
            raw = analyse_fn(full_description, observations=observations)
            if isinstance(raw, dict):
                return {
                    "category": raw.get("category"),
                    "severity": raw.get("priority"),
                    "root_cause": raw.get("diagnosis"),
                    "evidence": raw.get("evidence"),
                    "confidence": raw.get("confidence"),
                    "needs_human_review": raw.get("needs_human_review"),
                    "conceptual_plan": raw.get("action_plan"),
                    "steps": raw.get("steps"),
                }
    except ImportError:
        pass
    except Exception:
        pass

    # Also support package-level entrypoint if provided
    try:
        ai_mod = importlib.import_module("ai_engine")
    except ImportError:
        return None

    payload = {
        "title": title,
        "description": description,
        "service": service,
        "runbooks": runbooks,
    }
    for fn_name in ("triage_incident", "analyze_incident", "analyse_incident", "run_triage"):
        fn = getattr(ai_mod, fn_name, None)
        if callable(fn):
            try:
                result = fn(payload) if fn.__code__.co_argcount == 1 else fn(
                    title=title, description=description, service=service, runbooks=runbooks
                )
                if isinstance(result, dict):
                    return result
            except Exception:
                return None
    return None


class SentinelOrchestrator:
    """Coordinates ticket lifecycle, AI/RAG triage, safe tool execution, approvals, and SQLite storage."""

    def __init__(self, repo: SentinelRepository) -> None:
        self.repo = repo

    def _hydrate_approval_manager(self, approval_id: str) -> dict[str, Any] | None:
        """Ensure an approval record persisted in SQLite is also loaded in ApprovalManager."""
        existing = get_approval_status(approval_id)
        if existing is not None:
            return existing
        db_record = self.repo.get_approval(approval_id)
        if db_record is None:
            return None
        approval_manager._requests[approval_id] = {
            "approval_id": db_record["approval_id"],
            "ticket_id": db_record["ticket_id"],
            "tool_name": db_record["tool_name"],
            "params": deepcopy(db_record["params"]),
            "plan_hash": db_record.get("plan_hash") or compute_plan_hash(
                db_record["ticket_id"], db_record["tool_name"], db_record["params"]
            ),
            "consumed": bool(db_record.get("consumed", False)),
            "risk_level": db_record["risk_level"],
            "reason": db_record["reason"],
            "requested_by": db_record["requested_by"],
            "status": db_record["status"],
            "reviewer": db_record["reviewer"],
            "decision_comment": db_record["decision_comment"],
            "created_at": db_record["created_at"],
            "updated_at": db_record["updated_at"],
        }
        return get_approval_status(approval_id)

    def create_and_process_ticket(
        self,
        title: str,
        description: str,
        service: str | None = None,
        severity: str | None = None,
        priority: str | None = None,
        source: str = "manual",
        reported_by: str = "sre-operator",
        auto_triage: bool = True,
        auto_execute: bool = True,
    ) -> dict[str, Any]:
        initial_sev = severity.upper() if severity and severity.upper() in VALID_SEVERITIES else "MEDIUM"
        initial_prio = _map_priority(initial_sev, priority)

        ticket = self.repo.create_ticket(
            title=title,
            description=description,
            service=service,
            severity=initial_sev,
            priority=initial_prio,
            status="OPEN",
            source=source,
            reported_by=reported_by,
        )
        self.repo.add_audit_entry(
            event="TICKET_CREATED",
            ticket_id=ticket["ticket_id"],
            actor=reported_by,
            status="OPEN",
            comment=f"Ticket created from source '{source}': {title}",
        )

        if auto_triage:
            return self.triage_ticket(
                ticket_id=ticket["ticket_id"],
                auto_execute=auto_execute,
                explicit_severity=severity,
                explicit_priority=priority,
            )
        return self.get_ticket_detail(ticket["ticket_id"])  # type: ignore[return-value]

    def triage_ticket(
        self,
        ticket_id: str,
        auto_execute: bool = True,
        explicit_severity: str | None = None,
        explicit_priority: str | None = None,
    ) -> dict[str, Any]:
        ticket = self.repo.get_ticket(ticket_id)
        if ticket is None:
            raise KeyError(f"Ticket '{ticket_id}' not found.")

        query = f"{ticket['title']}\n{ticket['description']}"
        matches = retrieve_runbook(query=query, top_k=3, service=ticket.get("service"))
        if not matches and ticket.get("service"):
            matches = retrieve_runbook(query=query, top_k=3)

        top_runbook = matches[0] if matches else None

        resolved_service_hint = _infer_service(query, ticket.get("service"), top_runbook)
        ai_result = _try_member1_ai_engine(
            title=ticket["title"],
            description=ticket["description"],
            service=resolved_service_hint,
            runbooks=matches,
        )

        extra_ai_fields: dict[str, Any] = {}
        if ai_result:
            resolved_service = ai_result.get("service") or resolved_service_hint
            ai_sev = str(ai_result.get("severity") or "").upper()
            resolved_severity = (
                explicit_severity.upper()
                if explicit_severity and explicit_severity.upper() in VALID_SEVERITIES
                else (
                    ai_sev
                    if ai_sev in VALID_SEVERITIES and not (ai_sev == "LOW" and top_runbook)
                    else _infer_severity(query, None, top_runbook)
                )
            )
            resolved_priority = _map_priority(
                resolved_severity, explicit_priority or ai_result.get("priority")
            )
            raw_cat = ai_result.get("category")
            if raw_cat and str(raw_cat).upper() != "UNKNOWN":
                category = str(raw_cat)
            else:
                category = top_runbook.get("category") if top_runbook else "general"
            root_cause = ai_result.get("root_cause") or (
                top_runbook["sections"].get("Overview & Root Cause") if top_runbook else None
            )
            candidate_steps = ai_result.get("steps")
            if isinstance(candidate_steps, list) and any(
                isinstance(s, dict) and s.get("tool_name") in TOOL_REGISTRY for s in candidate_steps
            ):
                plan = candidate_steps
            else:
                plan = _build_default_steps(top_runbook, resolved_service)
            analysis_source = "ai_engine"
            for extra_key in ("evidence", "confidence", "needs_human_review", "conceptual_plan"):
                if ai_result.get(extra_key) is not None:
                    extra_ai_fields[extra_key] = ai_result[extra_key]
        else:
            resolved_service = resolved_service_hint
            resolved_severity = _infer_severity(query, explicit_severity, top_runbook)
            resolved_priority = _map_priority(resolved_severity, explicit_priority)
            category = top_runbook.get("category") if top_runbook else "general"
            root_cause = None
            if top_runbook:
                overview = (top_runbook.get("sections") or {}).get("Overview & Root Cause", "").strip()
                root_cause = overview or top_runbook.get("title")
            plan = _build_default_steps(top_runbook, resolved_service)
            analysis_source = "rag_fallback_triage"

        ai_analysis = {
            "analysis_source": analysis_source,
            "service": resolved_service,
            "category": category,
            "severity": resolved_severity,
            "priority": resolved_priority,
            **extra_ai_fields,
            "matched_runbooks": [
                {
                    "id": rb["id"],
                    "title": rb["title"],
                    "service": rb["service"],
                    "score": rb.get("score"),
                    "risk_level": rb.get("risk_level"),
                }
                for rb in matches
            ],
        }

        runbook_id = top_runbook["id"] if top_runbook else None
        runbook_score = top_runbook.get("score") if top_runbook else None

        self.repo.update_ticket(
            ticket_id,
            service=resolved_service,
            category=category,
            severity=resolved_severity,
            priority=resolved_priority,
            status="IN_PROGRESS",
            root_cause=root_cause,
            matched_runbook_id=runbook_id,
            runbook_score=runbook_score,
            ai_analysis=ai_analysis,
            remediation_plan=plan,
        )
        self.repo.add_audit_entry(
            event="TICKET_TRIAGED",
            ticket_id=ticket_id,
            actor=analysis_source,
            status="IN_PROGRESS",
            comment=(
                f"Classified as {resolved_severity}/{resolved_priority} on service '{resolved_service}'. "
                f"Matched runbook: {runbook_id or 'none'}."
            ),
            details={"runbook_id": runbook_id, "plan_steps": len(plan)},
        )

        if auto_execute and plan:
            require_review_gate = bool(ai_analysis.get("needs_human_review"))
            self._run_planned_steps(
                ticket_id=ticket_id,
                steps=plan,
                runbook_id=runbook_id,
                require_human_review=require_review_gate,
            )


        return self.get_ticket_detail(ticket_id)  # type: ignore[return-value]

    def _run_planned_steps(
        self,
        ticket_id: str,
        steps: list[dict[str, Any]],
        runbook_id: str | None = None,
        verify: bool = True,
        require_human_review: bool = False,
    ) -> list[dict[str, Any]]:
        """Execute planned steps sequentially, persisting each step and stopping once verified or gated."""
        existing_count = len(self.repo.get_execution_logs(ticket_id))
        step_results: list[dict[str, Any]] = []
        final_status = "IN_PROGRESS"
        final_verification: dict[str, Any] | None = None

        for idx, step in enumerate(steps):
            tool_name = step.get("tool_name", "")
            params = step.get("params") or {}
            spec = TOOL_REGISTRY.get(tool_name)
            gate_step = bool(
                require_human_review and spec and spec.get("is_remediation", False)
            )
            res = execute_tool(
                tool_name=tool_name,
                params=params,
                ticket_id=ticket_id,
                approval_id=step.get("approval_id"),
                verify=verify,
                runbook_id=runbook_id,
                force_approval=gate_step,
            )
            self.repo.add_execution_log(ticket_id, res, step_index=existing_count + idx)
            step_results.append(res)

            if res.get("approval"):
                self.repo.upsert_approval(res["approval"], runbook_id=runbook_id)

            if res["status"] == "AWAITING_APPROVAL":
                approval_id = res["approval"]["approval_id"]
                self.repo.add_audit_entry(
                    event="APPROVAL_REQUESTED",
                    ticket_id=ticket_id,
                    approval_id=approval_id,
                    tool_name=tool_name,
                    actor="sentinel-agent",
                    status="PENDING",
                    comment=res["approval"].get("reason"),
                )
                final_status = "AWAITING_APPROVAL"
                break

            if res["status"] == "REJECTED":
                final_status = "REJECTED"
                break

            if res["status"] == "FAILED":
                self.repo.add_audit_entry(
                    event="TOOL_EXECUTION_FAILED",
                    ticket_id=ticket_id,
                    tool_name=tool_name,
                    actor="sentinel-agent",
                    status="FAILED",
                    comment=res.get("error"),
                )
                final_status = "FAILED"
                break

            self.repo.add_audit_entry(
                event="TOOL_EXECUTED",
                ticket_id=ticket_id,
                tool_name=tool_name,
                actor="sentinel-agent",
                status="EXECUTED",
                comment=(res.get("tool_result") or {}).get("message"),
            )

            verification = res.get("verification")
            if verification is not None:
                final_verification = verification
                if verification.get("verified"):
                    final_status = "RESOLVED"
                    break

        if final_status == "IN_PROGRESS" and final_verification and final_verification.get("verified"):
            final_status = "RESOLVED"

        self.repo.update_ticket(
            ticket_id,
            status=final_status,
            verification_result=final_verification,
        )
        return step_results

    def execute_single_tool_for_ticket(
        self,
        ticket_id: str,
        tool_name: str,
        params: dict[str, Any] | None = None,
        approval_id: str | None = None,
        verify: bool = True,
        runbook_id: str | None = None,
    ) -> dict[str, Any]:
        ticket = self.repo.get_ticket(ticket_id)
        if ticket is None:
            raise KeyError(f"Ticket '{ticket_id}' not found.")

        resolved_params = dict(params or {})
        spec = TOOL_REGISTRY.get(tool_name)
        if spec and "service" in spec["required_params"] and "service" not in resolved_params and ticket.get("service"):
            resolved_params["service"] = ticket["service"]

        if approval_id:
            self._hydrate_approval_manager(approval_id)

        resolved_runbook = runbook_id or ticket.get("matched_runbook_id")
        res = execute_tool(
            tool_name=tool_name,
            params=resolved_params,
            ticket_id=ticket_id,
            approval_id=approval_id,
            verify=verify,
            runbook_id=resolved_runbook,
        )
        step_index = len(self.repo.get_execution_logs(ticket_id))
        self.repo.add_execution_log(ticket_id, res, step_index=step_index)

        if res.get("approval"):
            self.repo.upsert_approval(res["approval"], runbook_id=resolved_runbook)

        new_status = ticket["status"]
        verification = res.get("verification")
        if res["status"] == "AWAITING_APPROVAL":
            new_status = "AWAITING_APPROVAL"
            self.repo.add_audit_entry(
                event="APPROVAL_REQUESTED",
                ticket_id=ticket_id,
                approval_id=res["approval"]["approval_id"],
                tool_name=tool_name,
                actor="sentinel-agent",
                status="PENDING",
                comment=res["approval"].get("reason"),
            )
        elif res["status"] == "REJECTED":
            new_status = "REJECTED"
        elif res["status"] == "FAILED":
            new_status = "FAILED"
            self.repo.add_audit_entry(
                event="TOOL_EXECUTION_FAILED",
                ticket_id=ticket_id,
                tool_name=tool_name,
                actor="sentinel-agent",
                status="FAILED",
                comment=res.get("error"),
            )
        elif res["status"] == "EXECUTED":
            self.repo.add_audit_entry(
                event="TOOL_EXECUTED",
                ticket_id=ticket_id,
                tool_name=tool_name,
                actor="sentinel-agent",
                status="EXECUTED",
                comment=(res.get("tool_result") or {}).get("message"),
            )
            if verification and verification.get("verified"):
                new_status = "RESOLVED"
            elif verification is None and spec and not spec["is_remediation"]:
                new_status = "IN_PROGRESS"

        self.repo.update_ticket(
            ticket_id,
            status=new_status,
            verification_result=verification if verification is not None else ticket.get("verification_result"),
        )
        return {
            "execution": res,
            "ticket": self.get_ticket_detail(ticket_id),
        }

    def execute_plan_for_ticket(
        self,
        ticket_id: str,
        steps: list[dict[str, Any]],
        runbook_id: str | None = None,
        verify: bool = True,
    ) -> dict[str, Any]:
        ticket = self.repo.get_ticket(ticket_id)
        if ticket is None:
            raise KeyError(f"Ticket '{ticket_id}' not found.")
        resolved_runbook = runbook_id or ticket.get("matched_runbook_id")
        self.repo.update_ticket(ticket_id, remediation_plan=steps, status="IN_PROGRESS")
        results = self._run_planned_steps(
            ticket_id=ticket_id,
            steps=steps,
            runbook_id=resolved_runbook,
            verify=verify,
        )
        return {
            "step_results": results,
            "ticket": self.get_ticket_detail(ticket_id),
        }

    def approve_action(
        self,
        approval_id: str,
        reviewer: str = "sre-oncall",
        comment: str = "Approved by operator.",
        execute_on_approve: bool = True,
    ) -> dict[str, Any]:
        hydrated = self._hydrate_approval_manager(approval_id)
        if hydrated is None:
            raise KeyError(f"Approval request '{approval_id}' not found.")

        db_approval = self.repo.get_approval(approval_id) or {}
        runbook_id = db_approval.get("runbook_id")
        ticket_id = hydrated["ticket_id"]

        approved = approve_request(approval_id, reviewer=reviewer, comment=comment)
        self.repo.upsert_approval(approved, runbook_id=runbook_id)
        self.repo.add_audit_entry(
            event="APPROVAL_GRANTED",
            ticket_id=ticket_id,
            approval_id=approval_id,
            tool_name=approved["tool_name"],
            actor=reviewer,
            status=ApprovalStatus.APPROVED,
            comment=comment,
        )

        execution_res: dict[str, Any] | None = None
        if execute_on_approve:
            ticket = self.repo.get_ticket(ticket_id)
            effective_runbook = runbook_id or (ticket.get("matched_runbook_id") if ticket else None)
            execution_res = execute_approved_action(
                approval_id=approval_id,
                verify=True,
                runbook_id=effective_runbook,
            )
            step_index = len(self.repo.get_execution_logs(ticket_id))
            self.repo.add_execution_log(ticket_id, execution_res, step_index=step_index)
            if execution_res.get("approval", {}).get("consumed"):
                self.repo.upsert_approval(execution_res["approval"], runbook_id=runbook_id)

            verification = execution_res.get("verification")
            if execution_res["status"] == "EXECUTED" and (
                verification is None or verification.get("verified")
            ):
                new_status = "RESOLVED"
            elif execution_res["status"] == "FAILED":
                new_status = "FAILED"
            else:
                new_status = "IN_PROGRESS"

            self.repo.update_ticket(
                ticket_id,
                status=new_status,
                verification_result=verification,
            )
            self.repo.add_audit_entry(
                event="APPROVED_ACTION_EXECUTED" if execution_res["status"] == "EXECUTED" else "TOOL_EXECUTION_FAILED",
                ticket_id=ticket_id,
                approval_id=approval_id,
                tool_name=approved["tool_name"],
                actor=reviewer,
                status=execution_res["status"],
                comment=(execution_res.get("tool_result") or {}).get("message") or execution_res.get("error"),
            )

        return {
            "approval": self.repo.get_approval(approval_id),
            "execution": execution_res,
            "ticket": self.get_ticket_detail(ticket_id),
        }

    def reject_action(
        self,
        approval_id: str,
        reviewer: str = "sre-oncall",
        reason: str = "Rejected by operator.",
    ) -> dict[str, Any]:
        hydrated = self._hydrate_approval_manager(approval_id)
        if hydrated is None:
            raise KeyError(f"Approval request '{approval_id}' not found.")

        db_approval = self.repo.get_approval(approval_id) or {}
        runbook_id = db_approval.get("runbook_id")
        ticket_id = hydrated["ticket_id"]

        rejected = reject_request(approval_id, reviewer=reviewer, reason=reason)
        self.repo.upsert_approval(rejected, runbook_id=runbook_id)
        self.repo.add_audit_entry(
            event="APPROVAL_REJECTED",
            ticket_id=ticket_id,
            approval_id=approval_id,
            tool_name=rejected["tool_name"],
            actor=reviewer,
            status=ApprovalStatus.REJECTED,
            comment=reason,
        )
        self.repo.update_ticket(ticket_id, status="REJECTED")
        return {
            "approval": self.repo.get_approval(approval_id),
            "ticket": self.get_ticket_detail(ticket_id),
        }

    def get_ticket_detail(self, ticket_id: str) -> dict[str, Any] | None:
        ticket = self.repo.get_ticket(ticket_id)
        if ticket is None:
            return None
        matched_runbook = (
            get_runbook_by_id(ticket["matched_runbook_id"])
            if ticket.get("matched_runbook_id")
            else None
        )
        return {
            **ticket,
            "matched_runbook": matched_runbook,
            "execution_logs": self.repo.get_execution_logs(ticket_id),
            "approvals": self.repo.list_approvals(ticket_id=ticket_id),
            "audit_log": self.repo.get_audit_log(ticket_id=ticket_id),
        }

    def get_dashboard_summary(self) -> dict[str, Any]:
        counts = self.repo.get_dashboard_counts()
        infra = get_infra_state()
        healthy_services = sum(1 for state in infra.values() if state.get("status") == "HEALTHY")
        degraded_services = len(infra) - healthy_services
        return {
            **counts,
            "total_runbooks": len(list_all_runbooks()),
            "total_tools": len(list_tools()),
            "infra_summary": {
                "total_services": len(infra),
                "healthy": healthy_services,
                "unhealthy": degraded_services,
                "services": infra,
            },
            "recent_tickets": self.repo.list_tickets(limit=5),
            "recent_audit_log": self.repo.get_audit_log(limit=10),
        }

    @staticmethod
    def reset_infra() -> dict[str, Any]:
        return reset_infra_state()
