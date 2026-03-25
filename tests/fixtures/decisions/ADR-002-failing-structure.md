---
adr_id: ADR-002
title: Adopt Redis for Session Caching
status: proposed
date: 2025-12-01
deciders: Alex Thompson
superseded_by:
---

## Context

The web application currently stores user sessions in memory on each
application server. When the load balancer routes a returning user to a
different server, their session is lost, forcing re-authentication. Peak
traffic reaches 1200 requests per second during incident surges and the
AuthManager service must handle session lookups within 5ms at the 99th
percentile.

## Decision

We will deploy a shared Redis instance to serve as the session store for all
application servers behind the load balancer. The SessionManager will use the
redis-py client library with connection pooling configured for up to 50
concurrent connections.

## Consequences
