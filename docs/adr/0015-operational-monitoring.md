# ADR-0015 — Operational monitoring and Mission Control
Date: 2026-12-22
Status: Accepted design direction. Implementation and qualification tracked in the [active roadmap](../blueprint-continuation.md).
Decider: AUREX owner

## Context

The owner needs observable progress and recovery state across both swarms.

## Decision

Project read-only status from verified journals and measured runtime signals. Show task identity, agent contribution, queue age, inference time and tokens, resource usage, capability availability, recovery holds, experiments, costs and independently verified settlement. Show sample time, source and uncertainty.

## Alternatives considered

Decorative dashboards can misrepresent activity. Unbounded raw logs expose sensitive data and add load.

## Consequences

Redact credentials, account data and prompts. Bound sampling, retention and storage. Separate estimates from actuals. Monitoring grants no execution authority.

## Validation

Compare displayed values to recorded events after restart. Inject missing and stale samples. Require unknown or stale status, no invented activity, no leaking secrets and bounded overhead. Disable projection independently if it fails.
