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
