---
proposal_id: PROP-001
title: Introduce Automated Schema Migration Tooling
status: submitted
date: 2025-11-20
author: Marcus Rivera
---

## Problem Statement

Database schema changes are currently applied manually by running SQL scripts
on each environment in sequence. This process takes approximately 45 minutes
per deployment and has caused two production incidents in the past quarter
when migration scripts were applied out of order.

## Proposed Change

Adopt Alembic as the schema migration tool for the Python services. All schema
changes will be authored as versioned migration scripts stored alongside the
application code. The CI pipeline will validate migration chains on every pull
request to prevent ordering conflicts before they reach production.

## Impact

Deployment time for schema changes will decrease from 45 minutes of manual work
to under 3 minutes of automated execution. The risk of out-of-order application
is eliminated by Alembic's dependency chain validation. Engineers will need to
learn Alembic's migration authoring workflow, which is estimated at one day of
onboarding time per developer.
