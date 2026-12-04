# SENTINEL AI — Autonomous IT Incident Triage & Runbook Execution Agent
**Hyperion 2026 | Theme 02: Agentic AI for Everyday Workflows (PS 2.1)**

SENTINEL AI is an autonomous IT operations and SRE assistant that ingests incoming server/application alerts, classifies severity and root cause, retrieves matching troubleshooting runbooks via RAG, executes safe remediation tools (with human-in-the-loop approval for high-risk actions), verifies recovery, and updates a real-time Streamlit Command Center.

---

## 1. System Architecture & Workflow
```text
[Streamlit UI (frontend/)] 
       │  (1) Submit / Trigger Alert
       ▼
[FastAPI + SQLite (backend/ & database/)]
       │  (2) Persist Ticket (OPEN) & Dispatch
       ▼
[AI Engine (ai_engine/)]  ◄───►  [RAG Engine (rag/)]
       │  (3) Classify, RCA, & Match Runbook
       ▼
[Agent Orchestrator (agent/)]
       ├──► Safe Tools (tools.py -> executor.py -> verifier.py) ──► RESOLVED
       └──► High-Risk Tools (approval.py) ──► AWAITING_APPROVAL ──► User Approves ──► RESOLVED
```

---

## 2. Member 2 Specification — RAG & Runbook Execution Engine (`SENTINEL-AI`)
**Role:** RAG & Runbook Execution Lead  
**Owned Paths:** `rag/` and `agent/tools.py`, `agent/executor.py`, `agent/verifier.py`, `agent/approval.py`  
**Core Deliverable:** Complete knowledge retrieval engine (10 SRE runbooks + RAG matcher) and deterministic IT infrastructure simulation + safe execution, verification, and approval-gating pipeline.

### Owned Directory & File Responsibilities
```text
SENTINEL-AI/
├── rag/
│   ├── rag_engine.py         # Main public interface called by AI/Agent & Backend
│   ├── retriever.py          # Hybrid TF-IDF / keyword + metadata scoring engine
│   ├── document_loader.py    # Parses Markdown runbooks + YAML/header metadata
│   └── runbooks/             # 10 structured SRE troubleshooting runbooks (*.md)
│       ├── 01_redis_oom.md
│       ├── 02_postgres_connection_pool.md
│       ├── 03_api_502_bad_gateway.md
│       ├── 04_k8s_crashloop_backoff.md
│       ├── 05_ssl_certificate_expiry.md
│       ├── 06_disk_space_exhaustion.md
│       ├── 07_kafka_consumer_lag.md
│       ├── 08_auth_service_latency.md
│       ├── 09_bad_deployment_rollback.md
│       └── 10_dns_resolution_failure.md
│
└── agent/
    ├── tools.py              # Simulated IT infrastructure state + 14 diagnostic & remediation tools
    ├── executor.py           # Safe execution wrapper, parameter validation & step logging
    ├── verifier.py           # Post-remediation health & metric verification checks
    └── approval.py           # Human-in-the-loop gate for HIGH-risk / destructive actions
```

---

## 3. Member 2 Integration Contract (For Members 1, 3 & 4)

### 3.1 RAG Engine (`rag.rag_engine`)
- `retrieve_runbook(query: str, top_k: int = 3, category: str | None = None, service: str | None = None, min_score: float = 0.05) -> list[dict]`
  - Returns ranked runbooks with `id`, `title`, `category`, `severity_default`, `service`, `tags`, `symptoms`, `recommended_tools`, `risk_level`, `score`, `score_breakdown`, `content`, `sections`.
- `list_all_runbooks() -> list[dict]`
- `get_runbook_by_id(runbook_id: str) -> dict | None`
- `reload_runbooks(runbooks_dir: Path | str | None = None) -> RAGEngine`

### 3.2 Safe Execution & Verification (`agent.executor` & `agent.verifier`)
- `execute_tool(tool_name: str, params: dict | None = None, ticket_id: str = "INC-000", approval_id: str | None = None, verify: bool = True, runbook_id: str | None = None) -> dict`
  - Returns `status` in `{"EXECUTED", "AWAITING_APPROVAL", "REJECTED", "FAILED"}` along with `tool_result`, `verification`, `approval`, and `execution_log`.
- `execute_approved_action(approval_id: str, verify: bool = True, runbook_id: str | None = None) -> dict`
- `execute_plan(steps: list[dict], ticket_id: str = "INC-000", runbook_id: str | None = None, verify: bool = True) -> dict`
- `verify_remediation(service: str, expected_checks: dict | None = None, runbook_id: str | None = None) -> dict`

### 3.3 Human-in-the-Loop Approval (`agent.approval`)
- `approve_request(approval_id: str, reviewer: str = "sre-oncall", comment: str = "Approved by operator.") -> dict`
- `reject_request(approval_id: str, reviewer: str = "sre-oncall", reason: str = "Rejected by operator.") -> dict`
- `list_pending_approvals(ticket_id: str | None = None) -> list[dict]`
- `get_audit_log(ticket_id: str | None = None) -> list[dict]`

### 3.4 Infrastructure State & Tool Metadata (`agent.tools`)
- `get_infra_state(service: str | None = None) -> dict`
- `list_tools() -> list[dict]`
- `reset_infra_state() -> dict`

### 3.5 Standalone Verification
```bash
python -m unittest tests/test_member2_rag_execution.py -v
```
