---
id: RB-001
title: Redis Out-of-Memory (OOM) & Eviction Storm
category: cache
severity_default: HIGH
service: redis-cache
tags: [redis, oom, memory, maxmemory, eviction, cache, latency]
symptoms:
  - "OOM command not allowed when used memory > 'maxmemory'"
  - "Redis memory usage above 95% with high key eviction rate"
  - "Application cache write failures and elevated read miss ratio"
recommended_tools:
  - check_service_health
  - flush_redis_expired_keys
  - scale_redis_memory
risk_level: LOW
---

# RB-001: Redis Out-of-Memory (OOM) & Eviction Storm

## Overview & Root Cause
Redis reaches its configured `maxmemory` ceiling due to unbounded key growth, missing TTLs on session/cache entries, or a sudden traffic spike. When `maxmemory-policy` cannot free space fast enough (or is set to `noeviction`), write commands fail with `OOM command not allowed`.

## Symptoms & Detection Signals
- Error logs containing `OOM command not allowed when used memory > 'maxmemory'`.
- `redis_memory_used_bytes / redis_memory_max_bytes > 0.95`.
- Sudden spike in `evicted_keys` and application cache miss latency.

## Diagnostic Steps
1. Run `check_service_health(service="redis-cache")` to inspect `memory_pct` and `status`.
2. Verify whether expired keys are accumulating faster than active expiration sweeps.

## Remediation Procedure
1. **Low-Risk First Step:** Execute `flush_redis_expired_keys(service="redis-cache")` to purge stale/expired keys and reclaim memory immediately without dropping active cache entries.
2. **Capacity Expansion (if memory remains > 80%):** Execute `scale_redis_memory(service="redis-cache", target_gb=16)` to increase the memory ceiling.

## Verification & Recovery Criteria
- `status == "HEALTHY"`
- `memory_pct < 80.0`
- `eviction_rate` stabilized and zero OOM write errors.
