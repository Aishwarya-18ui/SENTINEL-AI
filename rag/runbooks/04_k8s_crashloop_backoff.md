---
id: RB-004
title: Kubernetes Pod CrashLoopBackOff
category: kubernetes
severity_default: HIGH
service: checkout-service
tags: [kubernetes, k8s, crashloopbackoff, pod, oomkilled, container, restart]
symptoms:
  - "Pod status stuck in CrashLoopBackOff"
  - "Container exit code 137 (OOMKilled) or unhandled startup panic"
  - "Pod restart count increasing rapidly"
recommended_tools:
  - check_pod_logs
  - restart_k8s_pod
risk_level: MEDIUM
---

# RB-004: Kubernetes Pod CrashLoopBackOff

## Overview & Root Cause
A Kubernetes pod enters `CrashLoopBackOff` when the container repeatedly crashes shortly after startup due to transient dependency unavailability, corrupted local state, or memory pressure (`OOMKilled`).

## Symptoms & Detection Signals
- `kubectl get pods` shows `STATUS: CrashLoopBackOff` and `restart_count > 3`.
- Readiness probe failures removing pod endpoints from the Service load balancer.

## Diagnostic Steps
1. Run `check_pod_logs(service="checkout-service", tail_lines=50)` to inspect the last container crash trace.
2. Confirm whether the crash is transient or tied to a recent bad release (if tied to a bad release, escalate to `RB-009`).

## Remediation Procedure
1. Execute `restart_k8s_pod(service="checkout-service", namespace="production")` to delete the stuck pod and force the ReplicaSet to schedule a fresh healthy pod.

## Verification & Recovery Criteria
- `status == "HEALTHY"`
- `restart_count == 0` on the newly scheduled pod
- Readiness probe passing.
