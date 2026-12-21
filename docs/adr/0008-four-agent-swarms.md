# ADR-0008 — Four agents per swarm
Date: 2026-12-22
Status: Accepted design direction. Implementation and qualification tracked in the [active roadmap](../blueprint-continuation.md).
Decider: AUREX owner

## Context

The owner confirmed four logical roles in each swarm. Earlier role lists led to inconsistent handoffs.

## Decision

Nexus assigns technical research and design to Architect, implementation and packaging to Engineer, baseline and comparative measurement to Optimiser, and security, criticism and validation to Verifier. Venture assigns discovery and market evidence to Sentinel, feasibility and uncertainty to Valuer, selection, permissions and accounting to Controller, and permitted fulfilment to Executor. Supervisor and operational controller are infrastructure. Use the shared broker only when reasoning is needed.

## Alternatives considered

Extra agents duplicate handoffs. A single generalist removes the independent challenge to implementation claims.

## Consequences

Bind each applicable contribution to a task, role, input evidence, result and next action. Record why a role is inapplicable. No model response can approve deployment.

## Validation

Replay a complete workflow for each swarm. Reject missing applicable contributions, cross-task evidence and attempts to self-approve. Preserve deterministic routes if optional review fails.
