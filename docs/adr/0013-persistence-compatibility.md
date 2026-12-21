# ADR-0013 — Persistence migration and compatibility
Date: 2026-12-22
Status: Accepted design direction. Implementation and qualification tracked in the [active roadmap](../blueprint-continuation.md).
Decider: AUREX owner

## Context

Experiments._db checks the exact SQLite schema. Ad hoc tables can invalidate an accepted ledger.

## Decision

Reuse compatible existing stores first. Before changing schema, define version recognition, quiescence, verified backup, transactional migration, integrity and identity checks, and tested restoration. Preserve immutable events, deadlines, quarantines, deduplication keys and historical receipt semantics.

## Alternatives considered

Unversioned changes break old readers. A parallel ledger splits authority. Disabling validation weakens isolation.

## Consequences

No schema change is authorized by this decision alone. Refuse unknown or mixed versions. Stop writes on failed validation and preserve evidence before restoring a verified backup.

## Validation

Test clean initialization, populated historical databases, interruption at each boundary, unsupported versions, stale readers and restore. Compare event digests and pending work before and after.
