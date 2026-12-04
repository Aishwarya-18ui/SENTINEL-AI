---
id: RB-002
title: PostgreSQL Connection Pool Exhaustion
category: database
severity_default: CRITICAL
service: postgres-primary
tags: [postgres, postgresql, database, connection-pool, pgbouncer, timeout, idle-in-transaction]
symptoms:
  - "FATAL: sorry, too many clients already"
  - "Timeout acquiring connection from pool after 30000ms"
  - "High count of idle-in-transaction database connections"
recommended_tools:
  - check_service_health
  - reset_db_connection_pool
risk_level: MEDIUM
---

# RB-002: PostgreSQL Connection Pool Exhaustion

## Overview & Root Cause
Database connection pools saturate when long-running queries, unclosed transactions (`idle in transaction`), or microservice autoscaling exceed `max_connections`. New API requests block waiting for a connection and eventually time out.

## Symptoms & Detection Signals
- Application logs: `FATAL: sorry, too many clients already` or `QueuePool limit reached`.
- `connections_active / connections_max >= 0.95`.
- Elevated API 500/504 errors on database-backed endpoints.

## Diagnostic Steps
1. Run `check_service_health(service="postgres-primary")` to inspect `connections_active` vs `connections_max`.
2. Check for stalled `idle in transaction` sessions holding locks.

## Remediation Procedure
1. Execute `reset_db_connection_pool(service="postgres-primary", terminate_idle=True)` to terminate stale idle connections and recycle the pooler cleanly.

## Verification & Recovery Criteria
- `status == "HEALTHY"`
- `connections_active < connections_max * 0.85`
- Application query latency returns to baseline.
