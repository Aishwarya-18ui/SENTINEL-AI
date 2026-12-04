---
id: RB-008
title: Auth Service High Latency & CPU Saturation
category: authentication
severity_default: HIGH
service: auth-service
tags: [auth, authentication, latency, p99, cpu, jwt, oauth, autoscaling]
symptoms:
  - "auth-service p99 latency exceeds 1200ms"
  - "JWT token verification and login requests timing out"
  - "CPU utilization > 90% across auth-service replicas"
recommended_tools:
  - check_service_health
  - scale_service_replicas
risk_level: MEDIUM
---

# RB-008: Auth Service High Latency & CPU Saturation

## Overview & Root Cause
Sudden login bursts or token-refresh storms saturate CPU on `auth-service` due to expensive bcrypt/JWT cryptographic operations, driving `p99_latency_ms` above SLA thresholds.

## Symptoms & Detection Signals
- `p99_latency_ms > 500` and `cpu_pct > 85%` on `auth-service`.
- Upstream `api-gateway` reporting slow auth middleware responses.

## Diagnostic Steps
1. Run `check_service_health(service="auth-service")` to inspect `p99_latency_ms`, `cpu_pct`, and `replicas`.

## Remediation Procedure
1. Execute `scale_service_replicas(service="auth-service", target_replicas=6)` to horizontally scale out the service and distribute cryptographic load.

## Verification & Recovery Criteria
- `status == "HEALTHY"`
- `p99_latency_ms < 250`
- `cpu_pct < 75.0`
