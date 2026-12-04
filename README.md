# SENTINEL AI — Autonomous IT Incident Triage & Runbook Execution Agent
**Hyperion 2026 | Theme 02: Agentic AI for Everyday Workflows (PS 2.1)**

SENTINEL AI is a prototype autonomous IT operations and SRE assistant that ingests incident alerts, classifies and diagnoses them with a rule-based AI engine, retrieves matching troubleshooting runbooks via hybrid RAG, executes deterministic remediation tools against an **in-memory simulated infrastructure (`INFRA_STATE`)**, gates high-risk or low-confidence actions behind human-in-the-loop approval, verifies recovery metrics, persists state in SQLite, and surfaces everything in a Streamlit Command Center.

> **Simulation Boundary:** All infrastructure telemetry and remediation tools operate strictly against an **in-memory simulated state (`agent/tools.py:INFRA_STATE`)**. No live cloud APIs, Kubernetes clusters, shell commands, or external LLMs are connected.

---

## 1. System Architecture & Workflow
```text
[Streamlit Command Center (frontend/)]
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

## 2. Quick Start

### Option A: Standalone Demo Mode (Zero Backend Setup)
1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Launch the Streamlit Command Center:
   ```bash
   streamlit run frontend/app.py
   ```
   Opens at **http://localhost:8501** in **Standalone Engine Mode** (using `rag/` and `agent/` directly in-process).

### Deploy on Streamlit Community Cloud
- **Repository:** `Aishwarya-18ui/SENTINEL-AI` (`main` branch)
- **Main file path:** `streamlit_app.py` (or `frontend/app.py`)
- **Dependencies:** Automatically installed from `requirements.txt` (with `.streamlit/config.toml` configured for headless mode).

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

### Environment Variables
| Variable | Default | Purpose |
|---|---|---|
| `SENTINEL_API_URL` | `http://127.0.0.1:8000` | Backend base URL used by `frontend/services/client.py` |
| `SENTINEL_API_TOKEN` | *(unset)* | Optional `X-Sentinel-Token` required on `/api/infra/reset`, `/execute`, `/approve`, and `/reject` when set |
| `SENTINEL_CORS_ORIGINS` | `http://localhost:8501,http://127.0.0.1:8501` | Comma-separated allowed CORS origins |
| `SENTINEL_HOST` | `127.0.0.1` | FastAPI bind host |
| `SENTINEL_PORT` | `8000` | FastAPI bind port |

---

## 3. Approval Gate & Safety Model
- **Risk Tiers:** Tools in `agent/tools.py` are tagged `LOW`, `MEDIUM`, or `HIGH` risk.
  - `LOW` / `MEDIUM` tools (e.g., `flush_redis_expired_keys`, `reset_db_connection_pool`, `flush_dns_cache`) can auto-execute when `auto_execute=True`.
  - `HIGH`-risk tools (`rollback_deployment`, `prune_disk_archives`) always pause in `AWAITING_APPROVAL`.
- **Policy Gate:** Incidents classified as `UNKNOWN` or flagged `needs_human_review=True` are blocked by `force_approval=True` before any remediation runs.
- **Parameter Binding (`plan_hash`):** Every approval stores a SHA-256 `plan_hash` over `(ticket_id, tool_name, params)` and a `consumed` flag. Tampering with parameters after approval or replaying a consumed approval is rejected.
- **Demo Reset:** Clicking **Reset Demo Infra** (or `POST /api/infra/reset`) restores `INFRA_STATE` and clears in-memory approvals; passing `?include_db=true` also clears SQLite tables.

---

## 4. 2–3 Minute Demo Walkthrough
1. **Open Command Center (`http://localhost:8501`):** Note the 3 pre-seeded **Sample** incidents (`is_sample=True`), the honest empty-state trend chart (until real timestamped incidents are created), and the 10 simulated services in `INFRA_STATE`.
2. **Auto-Remediation (`LOW` Risk):** Go to **Incidents** → click **Redis OOM (LOW)**. RAG matches `RB-001`, `SafeExecutor` runs `flush_redis_expired_keys`, `verify_remediation()` confirms `memory_pct < 80%`, and `redis-cache` turns `HEALTHY`.
3. **Human-in-the-Loop Gate (`HIGH` Risk):** Click **Payment Rollback (HIGH)**. RAG matches `RB-009` (`rollback_deployment`), which pauses at `AWAITING_APPROVAL` with a `plan_hash`.
4. **Approve & Verify:** Open **Audit & Approvals** → inspect the proposed tool, service, parameters, and `plan_hash` → click **Approve & Execute** (or **Reject**). Confirm `payment-api` recovers to `HEALTHY` and the event is recorded in the audit log.

---

## 5. Verification & Tests
Run the entire test suite (root AI engine tests + `tests/` suites) with one canonical command:
```bash
python -m unittest discover -v
```
*(Note: `tests/test_member4_backend_e2e.py` requires `fastapi` and `httpx` from `requirements.txt`.)*

Run the standalone RAG held-out evaluation (Recall@1, Recall@3, MRR, and abstention):
```bash
python -m unittest tests.test_rag_evaluation -v
```

---

## 6. Limitations
- Infrastructure state (`INFRA_STATE`) is simulated in memory and does not execute real Kubernetes, database, or OS commands.
- `ai_engine/` uses deterministic boundary-aware keyword/telemetry rules rather than a live external LLM.
- In Standalone Demo Mode, tickets and logs live in `st.session_state`; use Full-Stack Mode (`python -m backend.main`) for SQLite persistence.
- `SENTINEL_API_TOKEN` is an optional shared header token for demo mutation routes, not full multi-user authentication/RBAC.
