---
id: RB-007
title: Kafka Consumer Group Lag Spike
category: messaging
severity_default: HIGH
service: kafka-orders-consumer
tags: [kafka, consumer-lag, messaging, queue, offset, rebalance, partition]
symptoms:
  - "Kafka consumer group lag exceeds 50000 messages"
  - "Order processing pipeline delayed by > 10 minutes"
  - "Consumer partition assignment skewed or stalled"
recommended_tools:
  - check_service_health
  - rebalance_kafka_consumers
risk_level: MEDIUM
---

# RB-007: Kafka Consumer Group Lag Spike

## Overview & Root Cause
A Kafka consumer group (`kafka-orders-consumer`) accumulates high partition lag when a consumer instance stalls, holds imbalanced partitions, or pauses commit heartbeats during a traffic burst.

## Symptoms & Detection Signals
- `consumer_lag > 10000` on `orders.events` topic.
- Downstream order fulfillment notifications delayed.

## Diagnostic Steps
1. Run `check_service_health(service="kafka-orders-consumer")` to inspect `consumer_lag` and `status`.

## Remediation Procedure
1. Execute `rebalance_kafka_consumers(service="kafka-orders-consumer", topic="orders.events")` to trigger a cooperative consumer group rebalance and redistribute partitions evenly across active workers.

## Verification & Recovery Criteria
- `status == "HEALTHY"`
- `consumer_lag < 100`
- Offset commit rate matches producer ingress rate.
