# ADR-0014 — Durable inter-swarm handover
Date: 2026-12-22
Status: Accepted design direction. Implementation and qualification tracked in the [active roadmap](../blueprint-continuation.md).
Decider: AUREX owner

## Context

A Venture hold must survive interruption without losing permissions or dispatching twice.

## Decision

Persist the originating workflow, operation, scope, evidence, dependencies, priority, criteria, resource budget and resume conditions. Deduplicate equivalent requests. Recheck the exact signed deployment, capability health, current authorization and original attempt and deadline at resumption and dispatch.

## Alternatives considered

Polling and repeated submissions waste capacity. Trusting a completion message permits stale or unauthorized effects.

## Consequences

Suspend only dependent work. Reject cycles, stale versions and revoked evidence. Preserve unrelated work and reconcile ambiguous effects before retry. Expiry never renews a budget.

## Validation

Exercise interruption, rejection, expiry, revocation and a successful independent handover. Require exactly one compatible dispatch. Test signatures with fixtures separately from machine-backed deployment.
