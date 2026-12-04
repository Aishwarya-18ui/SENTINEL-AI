# SENTINEL AI — Autonomous IT Incident Triage & Runbook Execution Agent
**Hyperion 2026 | Theme 02: Agentic AI for Everyday Workflows (PS 2.1)**

SENTINEL AI is an autonomous IT operations and SRE assistant that ingests incoming server/application alerts, retrieves matching troubleshooting runbooks via RAG, executes safe remediation tools (with human-in-the-loop approval for `HIGH`-risk actions), verifies recovery against live infrastructure telemetry, persists tickets and audit trails in SQLite, and surfaces everything in a real-time Streamlit Command Center.

---

## 1. System Architecture & Workflow
```text
[Streamlit Command Center (frontend/)]
       │  (1) Trigger Demo Alert / Submit Incident
       ▼
[FastAPI REST API + SQLite (backend/ & database/)]
       │  (2) Persist Ticket (OPEN) & Dispatch Orchestrator
       ▼
[RAG Engine (rag/)] ◄───► 10 Structured SRE Runbooks (rag/runbooks/)
       │  (3) Hybrid TF-IDF + Metadata Matching
       ▼
[Safe Execution Pipeline (agent/)]
       ├──► LOW / MEDIUM Tools (tools.py -> executor.py -> verifier.py) ──► RESOLVED
       └──► HIGH-Risk Tools (approval.py) ──► AWAITING_APPROVAL ──► Operator Approves ──► RESOLVED
```

*(Note: `frontend/services/client.py` automatically connects to the FastAPI backend when running on `http://127.0.0.1:8000` and seamlessly falls back in-process to `rag/` and `agent/` for zero-setup standalone demos.)*

---

## 2. Repository Structure
```text
SENTINEL-AI/
├── frontend/                         # Streamlit Operations Command Center
│   ├── app.py                        # 5-page dashboard (Command Center, Incidents, Agent Monitor, Runbooks, Approvals)
│   ├── services/
│   │   ├── __init__.py
│   │   └── client.py                 # Unified FastAPI + standalone RAG/Agent client
│   ├── components/
│   │   ├── __init__.py
│   │   ├── sidebar.py                # Theme switcher (6 themes), navigation, live approval badge
│   │   ├── metrics.py                # KPI metric cards
│   │   └── incident_table.py         # Formatted ticket queue table
│   └── assets/
│       └── style.css
│
├── backend/                          # FastAPI REST API & Integration Orchestrator
│   ├── main.py                       # App factory, CORS, lifespan DB init, /health
│   ├── dependencies.py               # FastAPI dependency injection
│   ├── schemas.py                    # Pydantic request/response models
│   ├── routes/
│   │   ├── tickets.py                # /api/tickets endpoints
│   │   ├── approvals.py              # /api/approvals & /api/audit-log endpoints
│   │   ├── runbooks.py               # /api/runbooks endpoints
│   │   └── infra.py                  # /api/infra, /api/tools, /api/dashboard/summary
│   └── services/
│       └── integration.py            # SentinelOrchestrator bridging RAG, Agent & SQLite
│
├── database/                         # SQLite Persistence Layer
│   ├── db.py                         # Schema & connection management (tickets, execution_logs, approvals, audit_logs)
│   └── repository.py                 # SentinelRepository CRUD & audit queries
│
├── rag/                              # RAG Knowledge & Runbook Retrieval Engine
│   ├── __init__.py
│   ├── document_loader.py            # Pure-Python YAML frontmatter + Markdown section parser
│   ├── retriever.py                  # Hybrid weighted TF-IDF + tag/service/category scorer
│   ├── rag_engine.py                 # RAGEngine, retrieve_runbook(), list_all_runbooks(), get_runbook_by_id(), reload_runbooks()
│   └── runbooks/                     # 10 structured SRE troubleshooting runbooks (RB-001 .. RB-010)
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
├── agent/                            # Deterministic Execution, Verification & Approval Gate
│   ├── __init__.py
│   ├── tools.py                      # INFRA_STATE (10 services) + TOOL_REGISTRY (14 diagnostic/remediation tools)
│   ├── verifier.py                   # Post-remediation health & metric threshold verification
│   ├── approval.py                   # Human-in-the-loop gate & immutable audit log for HIGH-risk tools
│   └── executor.py                   # SafeExecutor: validation, LLM param coercion, gating & execute_plan()
│
├── tests/
│   ├── test_member2_rag_execution.py # 11 standalone unit/e2e tests for RAG & Agent pipeline
│   ├── test_member4_database.py      # SQLite repository & schema tests
│   └── test_member4_backend_e2e.py   # FastAPI TestClient end-to-end API tests
│
├── requirements.txt
└── README.md
```

---

## 3. Quick Start

### Run the Streamlit Command Center (Standalone Mode)
```bash
streamlit run frontend/app.py
```
Opens at **http://localhost:8501** with full RAG runbook search, 10-service `INFRA_STATE` telemetry, one-click demo alerts, and human-in-the-loop approval controls.

### Run the Full Stack (FastAPI Backend + Streamlit Frontend)
1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Start the FastAPI backend:
   ```bash
   uvicorn backend.main:app --reload --port 8000
   ```
3. Start the Streamlit frontend in another terminal:
   ```bash
   streamlit run frontend/app.py
   ```

---

## 4. FastAPI Endpoints (`backend/`)
- **Health:** `GET /health`
- **Tickets:** `POST /api/tickets`, `GET /api/tickets`, `GET /api/tickets/{ticket_id}`, `PATCH /api/tickets/{ticket_id}`, `POST /api/tickets/{ticket_id}/triage`, `POST /api/tickets/{ticket_id}/execute`, `POST /api/tickets/{ticket_id}/execute-plan`
- **Approvals & Audit:** `GET /api/approvals`, `GET /api/approvals/{approval_id}`, `POST /api/approvals/{approval_id}/approve`, `POST /api/approvals/{approval_id}/reject`, `GET /api/audit-log`
- **Runbooks:** `GET /api/runbooks`, `POST /api/runbooks/search`, `GET /api/runbooks/{runbook_id}`
- **Infrastructure & Dashboard:** `GET /api/infra/state`, `GET /api/infra/state/{service}`, `POST /api/infra/reset`, `GET /api/tools`, `GET /api/dashboard/summary`

---

## 5. Core Python APIs (`rag/` & `agent/`)

### RAG Engine (`rag.rag_engine`)
- `retrieve_runbook(query: str, top_k: int = 3, category: str | None = None, service: str | None = None, min_score: float = 0.05) -> list[dict]`
- `list_all_runbooks() -> list[dict]`
- `get_runbook_by_id(runbook_id: str) -> dict | None`
- `reload_runbooks(runbooks_dir: Path | str | None = None) -> RAGEngine`

### Safe Execution & Verification (`agent.executor` & `agent.verifier`)
- `execute_tool(tool_name: str, params: dict | None = None, ticket_id: str = "INC-000", approval_id: str | None = None, verify: bool = True, runbook_id: str | None = None) -> dict`
- `execute_approved_action(approval_id: str, verify: bool = True, runbook_id: str | None = None) -> dict`
- `execute_plan(steps: list[dict], ticket_id: str = "INC-000", runbook_id: str | None = None, verify: bool = True) -> dict`
- `verify_remediation(service: str, expected_checks: dict | None = None, runbook_id: str | None = None) -> dict`

### Human-in-the-Loop Approval (`agent.approval`) & Infra (`agent.tools`)
- `approve_request(approval_id: str, reviewer: str = "sre-oncall", comment: str = "Approved by operator.") -> dict`
- `reject_request(approval_id: str, reviewer: str = "sre-oncall", reason: str = "Rejected by operator.") -> dict`
- `list_pending_approvals(ticket_id: str | None = None) -> list[dict]`
- `get_audit_log(ticket_id: str | None = None) -> list[dict]`
- `get_infra_state(service: str | None = None) -> dict` | `list_tools() -> list[dict]` | `reset_infra_state() -> dict`

---

## 6. Verification & Tests
Run the RAG & Execution suite (zero external dependencies):
```bash
python -m unittest tests/test_member2_rag_execution.py -v
```
Run the SQLite database suite:
```bash
python -m unittest tests/test_member4_database.py -v
```
Run the full FastAPI E2E suite (requires `requirements.txt`):
```bash
python -m unittest tests/test_member4_backend_e2e.py -v
```
