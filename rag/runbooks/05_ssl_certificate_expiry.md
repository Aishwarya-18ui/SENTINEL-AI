---
id: RB-005
title: SSL/TLS Certificate Expiry Warning & Outage
category: security
severity_default: HIGH
service: ingress-tls
tags: [ssl, tls, certificate, expiry, x509, https, cert-manager, security]
symptoms:
  - "x509: certificate has expired or is not yet valid"
  - "TLS handshake failures on HTTPS ingress endpoints"
  - "Certificate expires in less than 7 days"
recommended_tools:
  - check_service_health
  - renew_ssl_certificate
risk_level: LOW
---

# RB-005: SSL/TLS Certificate Expiry Warning & Outage

## Overview & Root Cause
Automated ACME/cert-manager renewal failed or was blocked by DNS/HTTP-01 challenge issues, causing the ingress TLS certificate to approach or pass its expiration date.

## Symptoms & Detection Signals
- Browser/client `ERR_CERT_DATE_INVALID` or `x509: certificate has expired`.
- Monitoring metric `cert_days_remaining <= 7`.

## Diagnostic Steps
1. Run `check_service_health(service="ingress-tls")` to check `cert_days_remaining` and current TLS status.

## Remediation Procedure
1. Execute `renew_ssl_certificate(service="ingress-tls", domain="api.sentinel.internal")` to trigger immediate certificate renewal and reload the ingress TLS secret.

## Verification & Recovery Criteria
- `status == "HEALTHY"`
- `cert_days_remaining > 30`
- HTTPS TLS handshake succeeds without warnings.
