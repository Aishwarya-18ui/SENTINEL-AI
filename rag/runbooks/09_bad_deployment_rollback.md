---
id: RB-009
title: Bad Deployment Rollback & Elevated 5xx Regression
category: deployment
severity_default: CRITICAL
service: payment-api
tags: [deployment, rollback, release, regression, 5xx, canary, ci-cd]
symptoms:
  - "5xx error rate spiked immediately after v2.14.0 deployment"
  - "payment-api failing checkout transactions with NullPointerException / KeyError"
  - "Canary health checks failing post-release"
recommended_tools:
  - check_pod_logs
  - rollback_deployment
risk_level: HIGH
---

# RB-009: Bad Deployment Rollback & Elevated 5xx Regression

## Overview & Root Cause
A newly promoted release (`v2.14.0`) introduced a breaking configuration or code regression in `payment-api`, causing immediate 5xx failures on live customer transactions.

## Symptoms & Detection Signals
- `error_rate_5xx > 5.0%` correlated with recent deployment timestamp.
- Pod logs showing unhandled exceptions on `/v1/payments/charge`.

## Diagnostic Steps
1. Run `check_pod_logs(service="payment-api", tail_lines=50)` to confirm the regression signature in the active release.

## Remediation Procedure
1. **High-Risk Action (Requires Human Approval):** Execute `rollback_deployment(service="payment-api", target_version="v2.13.9")` to revert production traffic to the last known-good release.

## Verification & Recovery Criteria
- `status == "HEALTHY"`
- `error_rate_5xx < 1.0%`
- `version` reverted to stable baseline (`v2.13.9`).
