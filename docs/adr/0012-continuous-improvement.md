# ADR-0012 — Measured continuous improvement
Date: 2026-12-22
Status: Accepted design direction. Implementation and qualification tracked in the [active roadmap](../blueprint-continuation.md).
Decider: AUREX owner

## Context

Nexus must detect operational faults even when Venture has no active request.

## Decision

Collect bounded deterministic observations for failures, latency, resource pressure, source drift, inference and workflow outcomes. Require evidence thresholds, severity, deduplication, cooldowns and attempt limits. Record baseline, hypothesis, candidate, controlled comparison, acceptance threshold, regression, security result and rollback before adoption.

## Alternatives considered

Unbounded agent polling consumes model time. Automatic changes after a single weak signal risk regression.

## Consequences

A confirmed integrity fault can open an immediate investigation. Calibrate other thresholds on native data. Retain negative findings. Prioritize necessary repairs over idle experiments.

## Validation

Replay noisy and sustained faults. Require one justified investigation per incident, bounded retention and no repeated failed candidate without new evidence. Reject apparent gains that regress mandatory controls.
