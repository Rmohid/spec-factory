---
adr_id: ADR-001
title: Use SQLite for Local Application State Storage
status: accepted
date: 2025-11-15
deciders: Sarah Chen, Marcus Rivera, Priya Kapoor
superseded_by:
---

## Context

The SpecValidator service currently stores configuration and cached validation
results in flat JSON files under `~/.spec-factory/cache/`. As the number of
tracked repositories has grown past 200, startup latency has increased to
3400ms because the service reads and deserializes every JSON file on boot.
Concurrent CI runners (up to 8 parallel jobs on our Jenkins cluster) also
cause file-locking conflicts that corrupt cache state roughly once per week.

The StorageManager component needs a local persistence layer that supports
atomic writes, concurrent readers, and indexed lookups without requiring a
network-accessible database server. The deployment target is a single-machine
CLI tool; there is no multi-node coordination requirement.

## Decision

We will replace the flat-file JSON cache with an embedded SQLite database
stored at `~/.spec-factory/state.db`. The StorageManager will use the
`sqlite3` module from the Python 3 standard library with WAL journal mode
enabled to allow concurrent reads during write transactions. Schema migrations
will be handled by a version table checked at startup.

## Consequences

Positive outcomes:

- Eliminates file-locking race conditions entirely because SQLite handles
  its own locking at the database level.
- Enables indexed queries on artifact ID and validation timestamp, reducing
  lookup time from O(n) file scans to O(log n) index seeks.
- Simplifies the StorageManager API from 14 methods down to 6 by removing
  all manual file path management and serialization logic.

Negative outcomes and risks:

- Adds a dependency on SQLite binary compatibility across operating systems,
  though this risk is low since Python bundles SQLite in its standard library.
- Requires a one-time data migration from the existing JSON cache format,
  which adds complexity to the next release upgrade path.
- Developers must understand SQL schema design; the team has limited SQL
  experience outside of PostgreSQL, so there is a learning overhead.

## Alternatives

### Option A: Use a Key-Value Store (LevelDB)

LevelDB provides ordered key-value storage with built-in compression. It
handles concurrent access through a single-writer model with snapshot reads.

- **Advantage**: Simpler API than SQL; no schema design required.
- **Disadvantage**: Requires a C extension (`plyvel`) that complicates
  cross-platform distribution. Not in the Python standard library.
- **Trade-off**: Faster for sequential scans but lacks the flexible query
  capabilities needed for filtered validation reports.

### Option B: Continue with JSON Files Using Advisory Locks

Keep the existing JSON file approach but add advisory file locks via `fcntl`
on Linux and `msvcrt` on Windows to prevent concurrent write corruption.

- **Advantage**: No migration needed; backward compatible with existing data.
- **Disadvantage**: Advisory locks do not prevent corruption from crashes
  mid-write. The O(n) startup scan problem remains unsolved.
- **Trade-off**: Lower implementation cost but does not address the
  performance degradation that motivated this decision.
