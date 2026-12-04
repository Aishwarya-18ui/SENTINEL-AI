---
id: RB-010
title: Internal DNS Resolution Failure (CoreDNS)
category: networking
severity_default: CRITICAL
service: coredns
tags: [dns, coredns, nxdomain, resolution, networking, service-discovery, timeout]
symptoms:
  - "Temporary failure in name resolution / EAI_AGAIN"
  - "Inter-service calls failing with NXDOMAIN or DNS lookup timeout"
  - "CoreDNS cache hit ratio dropped and dns_error_rate > 5%"
recommended_tools:
  - check_service_health
  - flush_dns_cache
  - restart_service
risk_level: LOW
---

# RB-010: Internal DNS Resolution Failure (CoreDNS)

## Overview & Root Cause
Stale negative-cache entries or poisoned upstream resolver state in `coredns` cause widespread `EAI_AGAIN` and `NXDOMAIN` errors across microservice-to-microservice calls.

## Symptoms & Detection Signals
- Multiple services logging `Temporary failure in name resolution` or `getaddrinfo EAI_AGAIN`.
- `dns_error_rate > 2.0%` on `coredns`.

## Diagnostic Steps
1. Run `check_service_health(service="coredns")` to inspect `dns_error_rate` and `status`.

## Remediation Procedure
1. **Low-Risk First Step:** Execute `flush_dns_cache(service="coredns")` to purge stale/poisoned DNS cache entries.
2. **Fallback (if errors persist):** Execute `restart_service(service="coredns", graceful=True)`.

## Verification & Recovery Criteria
- `status == "HEALTHY"`
- `dns_error_rate < 0.5%`
- Internal service discovery lookups resolve within `< 5ms`.
