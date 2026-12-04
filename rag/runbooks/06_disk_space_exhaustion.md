---
id: RB-006
title: Disk Space Exhaustion on Storage & Log Node
category: storage
severity_default: HIGH
service: log-storage-node
tags: [disk, storage, full, inode, no-space-left, logs, cleanup]
symptoms:
  - "No space left on device (ENOSPC)"
  - "Disk usage exceeds 92% on /var/log or root volume"
  - "Log ingestion and local write operations failing"
recommended_tools:
  - check_service_health
  - clear_temp_logs
  - prune_disk_archives
risk_level: HIGH
---

# RB-006: Disk Space Exhaustion on Storage & Log Node

## Overview & Root Cause
Unrotated debug logs, core dumps, or orphaned archive snapshots fill the `/var/log` or data volume past 92%, causing `ENOSPC` write failures across services running on `log-storage-node`.

## Symptoms & Detection Signals
- Application errors: `OSError: [Errno 28] No space left on device`.
- Monitoring metric `disk_used_pct >= 90.0`.

## Diagnostic Steps
1. Run `check_service_health(service="log-storage-node")` to inspect `disk_used_pct`.

## Remediation Procedure
1. **Low-Risk First Step:** Execute `clear_temp_logs(service="log-storage-node", older_than_days=7)` to safely remove rotated temporary logs.
2. **High-Risk Destructive Step (Requires Approval):** If disk usage remains >= 80%, execute `prune_disk_archives(service="log-storage-node", force=True)` to permanently delete old archive snapshots.

## Verification & Recovery Criteria
- `status == "HEALTHY"`
- `disk_used_pct < 80.0`
- Zero `ENOSPC` write errors.
