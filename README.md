# SENTINEL AI — Autonomous IT Incident Triage & Runbook Execution Agent
**Hyperion 2026 | Theme 02: Agentic AI for Everyday Workflows (PS 2.1)**

SENTINEL AI is a prototype autonomous IT operations and SRE assistant that ingests incident alerts, classifies and diagnoses them with a rule-based AI engine, retrieves matching troubleshooting runbooks via hybrid RAG, executes deterministic remediation tools against an **in-memory simulated infrastructure (`INFRA_STATE`)**, gates high-risk or low-confidence actions behind human-in-the-loop approval, verifies recovery metrics, persists state in SQLite, and surfaces everything in a Streamlit Command Center.

> **Simulation Boundary:** All infrastructure telemetry and remediation tools operate strictly against an **in-memory simulated state (`agent/tools.py:INFRA_STATE`)**. No live cloud APIs, Kubernetes clusters, shell commands, or external LLMs are connected.

---

## 1. System Architecture & Workflow
```text
[Streamlit Command Center (frontend/app.py | streamlit_app.py)]
       │  (1) Create Ticket (auto_triage=False) -> Triage Once
       ▼
[FastAPI REST API + SQLite (backend/ & database/)]
       │  (2) Persist Ticket & Dispatch Orchestrator
       ▼
[AI Engine (ai_engine/)] ◄───► [RAG Engine (rag/)] (10 SRE Runbooks)
       │  (3) Boundary-Aware Classification, Diagnosis & Validated Plan
       ▼
[Safe Execution Pipeline (agent/)]
       ├──► LOW / MEDIUM Safe Tools (tools.py -> executor.py -> verifier.py) ──► RESOLVED
       └──► HIGH-Risk or Human-Review-Gated Actions (approval.py + plan_hash) ──► AWAITING_APPROVAL ──► RESOLVED
```

---

## 2. Repository Structure
```text
SENTINEL-AI/
├── streamlit_app.py                  # Root Streamlit entrypoint (delegates to frontend/app.py)
├── .streamlit/config.toml            # Headless server & telemetry settings for Streamlit Cloud
├── requirements.txt                  # Backend + Streamlit UI dependencies
│
├── frontend/                         # Top-navigated Streamlit Operations Command Center
│   ├── app.py                        # 5 workspaces, 6 themes (footer switcher), interactive KPIs & charts
│   ├── services/
│   │   ├── client.py                 # Unified FastAPI + Standalone Sandbox client (cached health probe)
│   │   └── analytics.py              # Timestamped trend aggregation, incident filtering, context & approaches
│   └── components/
│       ├── sidebar.py                # Top navigation bar (render_top_nav), 6-theme palette & legacy sidebar
│       ├── metrics.py                # KPI metric cards
│       └── incident_table.py         # Row-clickable incident table with Sample/Live Source column
│
├── backend/                          # FastAPI REST API & Integration Orchestrator
│   ├── main.py                       # App factory, CORS, localhost-only default, /health (simulated-demo)
│   ├── dependencies.py               # DI providers + optional X-Sentinel-Token guard
│   ├── schemas.py                    # Pydantic request/response schemas
│   ├── routes/                       # /api/tickets, /api/approvals, /api/audit-log, /api/runbooks, /api/infra
│   └── services/integration.py       # SentinelOrchestrator bridging AI, RAG, SafeExecutor & SQLite
│
├── database/                         # SQLite Persistence Layer
│   ├── db.py                         # Schema (tickets, execution_logs, approvals, audit_logs)
│   └── repository.py                 # SentinelRepository CRUD & audit queries
│
├── ai_engine/                        # Boundary-Aware Incident Intelligence
│   ├── classifier.py                 # Token/phrase-boundary classifier & priority detector with negation checks
│   ├── diagnosis.py                  # Telemetry-backed root-cause diagnosis
│   ├── planner.py                    # Separates conceptual rationale from validated executable_steps
│   └── ai_engine.py                  # Top-level analyse_incident() entrypoint
│
├── rag/                              # Hybrid RAG Knowledge & Evaluation Engine
│   ├── document_loader.py            # Pure-Python YAML frontmatter + Markdown parser
│   ├── retriever.py                  # Weighted TF-IDF + tag/service/category scorer
│   ├── rag_engine.py                 # retrieve_runbook(), list_all_runbooks(), get_runbook_by_id(), reload_runbooks()
│   ├── eval_dataset.json             # Held-out evaluation set (paraphrases, noisy alerts, abstention)
│   └── runbooks/                     # 10 SRE troubleshooting runbooks (RB-001 .. RB-010)
│
├── agent/                            # Deterministic Execution, Verification & Approval Gate
│   ├── tools.py                      # INFRA_STATE (10 services) + TOOL_REGISTRY (14 tools)
│   ├── verifier.py                   # Post-remediation health & metric threshold verification
│   ├── approval.py                   # ApprovalManager with SHA-256 plan_hash binding & replay protection
│   └── executor.py                   # SafeExecutor with validation, param coercion & execute_plan()
│
└── tests/                            # Automated & Regression Suites (+ root test_*.py AI tests)
    ├── test_member2_rag_execution.py
    ├── test_member4_database.py
    ├── test_member4_backend_e2e.py
    ├── test_p0_p1_regressions.py
    └── test_rag_evaluation.py
```

---

## 3. Quick Start & Deployment

### Option A: Standalone Demo Mode (Zero Backend Setup)
1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Launch the Streamlit Command Center:
   ```bash
   streamlit run frontend/app.py
   ```
   Opens at **http://localhost:8501** in **Sandbox** mode (using `rag/`, `ai_engine/`, and `agent/` directly in-process).

### Option B: Full-Stack Mode (FastAPI + SQLite + Streamlit)
1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Start the FastAPI backend (binds to `127.0.0.1:8000` by default):
   ```bash
   python -m backend.main
   ```
3. Start the Streamlit frontend in a second terminal:
   ```bash
   streamlit run frontend/app.py
   ```

### Option C: Deploy on Streamlit Community Cloud (`share.streamlit.io`)
- **If you are the repository owner:** Deploy `Aishwarya-18ui/SENTINEL-AI` (`main` branch) with **Main file path** set to `frontend/app.py` (or `streamlit_app.py`).
- **If you are a collaborator:** Fork `Aishwarya-18ui/SENTINEL-AI` to your own GitHub account, then deploy your fork on `share.streamlit.io` (`main` branch, **Main file path:** `frontend/app.py` or `streamlit_app.py`).
- Dependencies are installed automatically from `requirements.txt`, and `.streamlit/config.toml` configures headless execution.

### Environment Variables
| Variable | Default | Purpose |
|---|---|---|
| `SENTINEL_API_URL` | `http://127.0.0.1:8000` | Backend base URL used by `frontend/services/client.py` |
| `SENTINEL_API_TOKEN` | *(unset)* | Optional `X-Sentinel-Token` required on `/api/infra/reset`, `/execute`, `/execute-plan`, `/approve`, and `/reject` when set |
| `SENTINEL_CORS_ORIGINS` | `http://localhost:8501,http://127.0.0.1:8501` | Comma-separated allowed CORS origins |
| `SENTINEL_HOST` | `127.0.0.1` | FastAPI bind host |
| `SENTINEL_PORT` | `8000` | FastAPI bind port |

---

## 4. Approval Gate & Safety Model
- **Risk Tiers:** Tools in `agent/tools.py` are tagged `LOW`, `MEDIUM`, or `HIGH` risk.
  - `LOW` / `MEDIUM` tools (e.g., `flush_redis_expired_keys`, `reset_db_connection_pool`, `flush_dns_cache`) can auto-execute when `auto_execute=True`.
  - `HIGH`-risk tools (`rollback_deployment`, `prune_disk_archives`) always pause in `AWAITING_APPROVAL`.
- **Policy Gate:** Incidents classified as `UNKNOWN` or flagged `needs_human_review=True` are blocked by `force_approval=True` before any remediation runs.
- **Parameter Binding (`plan_hash`):** Every approval stores a SHA-256 `plan_hash` over `(ticket_id, tool_name, params)` and a `consumed` flag. Tampering with parameters after approval or replaying a consumed approval is rejected.
- **Demo Reset:** Clicking **Reset Demo** in the top navigation bar (or `POST /api/infra/reset`) restores `INFRA_STATE` and clears in-memory approvals; passing `?include_db=true` also clears SQLite tables.

---

## 5. 2–3 Minute Demo Walkthrough
1. **Command Center:** Review the 5-stage pipeline banner, 4 interactive KPI drill-downs, 2x2 analytics grid (distinct 8-color status chart + real timestamped trend chart), and 10 clickable service cards (`Inspect` → `Run Health Check` → `Triage & Remediate`). Note the `Sample` vs `Live` `Source` column in the incident queue.
2. **Auto-Remediation (`LOW` Risk):** Open **Incidents** → click **Redis OOM (LOW)**. RAG matches `RB-001`, `SafeExecutor` runs `flush_redis_expired_keys`, `verify_remediation()` confirms `memory_pct < 80%`, and `redis-cache` turns `HEALTHY`.
3. **Error Context & Ranked Approaches:** Click any row in the **Incident queue** (or submit a custom incident with **Auto-execute** unchecked) to inspect its root cause, live telemetry, symptoms, and ranked remediation approaches with risk badges.
4. **Human-in-the-Loop Gate (`HIGH` Risk):** Click **Payment Rollback (HIGH)** → pauses at `AWAITING_APPROVAL` with a `plan_hash`. Open **Audit & Approvals** → test **Approve & Execute** (or **Reject**) with optional reviewer notes → verify recovery/block and filter the **Immutable approval audit log** using the interactive KPIs.
5. **UI Theme Switcher:** Switch between all 6 dark/light themes (`Deep Ocean`, `Slate Violet`, `Cloud`, `Forest`, `Sandstone`, `Graphite`) using the **UI Theme** selector in the footer.

---

## 6. Verification & Tests
Run the entire test suite (root AI engine tests + `tests/` suites) with one canonical command:
```bash
python -m unittest discover -v
```
*(In environments without `fastapi`/`httpx`, `tests/test_member4_backend_e2e.py` cannot import `TestClient`; all other `34` unit/regression/RAG-eval tests run with `32` passing and `2` FastAPI-dependent tests skipped.)*

Run the standalone RAG held-out evaluation (Recall@1, Recall@3, MRR, and abstention):
```bash
python -m unittest tests.test_rag_evaluation -v
```

---

## 7. Limitations
- Infrastructure state (`INFRA_STATE`) is simulated in memory and does not execute real Kubernetes, database, or OS commands.
- `ai_engine/` uses deterministic boundary-aware keyword/telemetry rules rather than a live external LLM.
- In Sandbox mode (without FastAPI running), tickets and logs live in `st.session_state`; use Full-Stack Mode (`python -m backend.main`) for SQLite persistence.
- `SENTINEL_API_TOKEN` is an optional shared header token for demo mutation routes, not full multi-user authentication/RBAC.
