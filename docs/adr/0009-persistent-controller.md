# ADR-0009 — Persistent operational controller
Date: 2026-12-22
Status: Accepted design direction. Implementation and qualification tracked in the [active roadmap](../blueprint-continuation.md).
Decider: AUREX owner

## Context

Venture currently stops on an engineering hold. The broker queue is in memory. Nexus needs work independent of a Venture reservation.

## Decision

Use existing LangGraph routing and SQLite checkpoints for durable work. Keep the engineering journal authoritative for linked requests. Give independent investigations a durable identity and typed origin without reserving Venture's primary slot. Track priority, dependencies, stage, permission scope, attempts, deadline, owner, evidence and recovery action. Schedule on events and bounded wake times.

## Alternatives considered

An in-memory loop loses pending work. A separate orchestrator would duplicate ownership and recovery rules.

## Consequences

One supervisor controls admission. Restore only current work after restart. Quarantine uncertain effects. Keep CrewAI optional and bounded. Apply ADR-0013 before schema changes.

## Validation

Interrupt before and after dispatch and completion. Reopen with pending work in both lanes. Require one admission per attempt, no starvation, no replay of ambiguous effects and no polling while idle.
