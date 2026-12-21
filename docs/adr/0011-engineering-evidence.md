# ADR-0011 — Evidence-bound engineering transitions
Date: 2026-12-22
Status: Accepted design direction. Implementation and qualification tracked in the [active roadmap](../blueprint-continuation.md).
Decider: AUREX owner

## Context

Engineering.advance accepts stage digests. The existing deployment signature check cannot establish how an earlier candidate was built or tested.

## Decision

Require verified evidence before advancing. Bind task, cycle, stage, source tree, candidate digest, applicable test manifest, producer, outcome and prior receipt. Validate underlying artifacts and producer authority. Require passing candidate tests before measurement and independent review before verification. Keep the existing independent deployment gate at resolution.

## Alternatives considered

Digest format alone permits unsupported claims. Treating all prior receipts as new evidence would overstate acceptance.

## Consequences

Keep legacy records readable and retain compatible evidence. Never upgrade historical claims automatically. A test receipt may be a prerequisite without renaming persisted states. No signing credentials in either swarm.

## Validation

Reject missing artifacts, wrong task, stale cycle, forged success, skipped stages, candidate substitution and revoked authority. Demonstrate a valid sequence and idempotent replay. Revert to held work on validation failure.
