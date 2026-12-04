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
    ├── tools.py              # Simulated IT infrastructure state + 10 remediation tools
    ├── executor.py           # Safe execution wrapper, parameter validation & step logging
    ├── verifier.py           # Post-remediation health & metric verification checks
    └── approval.py           # Human-in-the-loop gate for HIGH-risk / destructive actions
```
