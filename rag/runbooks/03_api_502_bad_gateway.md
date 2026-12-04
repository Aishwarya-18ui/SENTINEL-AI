---
id: RB-003
title: API Gateway 502 Bad Gateway Spike
category: networking
severity_default: CRITICAL
service: api-gateway
tags: [api-gateway, 502, bad-gateway, nginx, upstream, proxy, http]
symptoms:
  - "HTTP 502 Bad Gateway returned to external clients"
  - "upstream prematurely closed connection while reading response header"
  - "5xx error rate exceeds 5% threshold on api-gateway"
recommended_tools:
  - check_service_health
  - restart_service
risk_level: MEDIUM
---

# RB-003: API Gateway 502 Bad Gateway Spike

## Overview & Root Cause
A 502 Bad Gateway surge occurs when the reverse proxy/API gateway (`api-gateway`) loses healthy upstream worker sockets, experiences stale keep-alive pools, or hits worker process exhaustion.

## Symptoms & Detection Signals
- Ingress/CDN alerts for `error_rate_5xx > 5.0%`.
- Gateway logs: `upstream prematurely closed connection` or `connect() failed (111: Connection refused)`.

## Diagnostic Steps
1. Run `check_service_health(service="api-gateway")` to confirm `error_rate_5xx` and worker status.
2. Check upstream dependency health (`auth-service`, `checkout-service`).

## Remediation Procedure
1. Execute `restart_service(service="api-gateway", graceful=True)` to reload worker processes and re-establish clean upstream connection pools.

## Verification & Recovery Criteria
- `status == "HEALTHY"`
- `error_rate_5xx < 1.0%`
- Synthetic healthcheck `/healthz` returns `200 OK`.
