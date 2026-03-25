---
adr_id: ADR-003
title: Switch from REST to gRPC for Internal Service Communication
status: proposed
date: 2025-12-10
deciders: Jordan Lee, Casey Park
superseded_by:
---

## Context

Internal services communicate over REST with JSON payloads. Profiling shows
that serialization overhead accounts for 18% of end-to-end latency on the
critical EventProcessor path, where the average payload is 12KB. The
EventProcessor handles 450 requests per second at peak load and must maintain
sub-10ms p99 latency per the SLA defined in the operations runbook.

## Decision

We will migrate internal service-to-service calls from REST/JSON to gRPC with
Protocol Buffers for binary serialization. The migration will proceed
service-by-service over three sprints, starting with the EventProcessor to
DataStore path where the latency impact is largest. TODO: finalize the
migration schedule with the platform team before sprint planning.

## Consequences

Switching to gRPC reduces serialization overhead because Protocol Buffers use
a compact binary format. This enables the EventProcessor to meet the sub-10ms
p99 latency target without additional hardware. The benefit is a measurable
reduction in CPU time spent on JSON parsing.

However, gRPC adds complexity to the debugging workflow because binary payloads
are not human-readable without additional tooling. The team will need to learn
protobuf schema design and manage `.proto` files as a shared contract. There
is also a risk that the HTTP/2 requirement introduces compatibility issues
with older proxy infrastructure.

## Alternatives

### Option A: Use MessagePack Instead of JSON

MessagePack is a binary serialization format that is a drop-in replacement for
JSON in most REST frameworks. It reduces payload size by approximately 30%
compared to JSON without changing the transport protocol.

This approach keeps the familiar REST request model with minimal code changes,
but still uses HTTP/1.1 request-response with no streaming or multiplexing
benefits. The 30% size reduction may not be enough to meet the latency target.
TBD whether the overhead delta is acceptable.
