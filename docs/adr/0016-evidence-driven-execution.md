# ADR-0016 — Evidence-driven execution and persistent intelligence
Date: 2026-12-27
Status: Accepted design direction; implementation and qualification tracked in the [active roadmap](../blueprint-continuation.md).
Decider: AUREX owner

## Context

Persistent coordination must connect what AUREX knows to what it has actually attempted, verified and completed. The owner adopted design principles inspired by [ARTEX](https://github.com/BaaRai/ARTEX), alongside the existing StarNet-inspired restricted delegation, verified Outbox and owner briefing. This decision borrows ideas, not code, branding or a runtime.

## Decision

- Keep separate logical knowledge and execution views linked by stable, validated evidence identifiers. Knowledge distinguishes observation, estimate, interpretation and uncertainty. Execution derives objective, task, attempt, dependency, result and recovery state from accepted events and receipts. Use bounded projections of existing records, not a competing ledger.
- Decompose authorized objectives into bounded tasks with explicit specialist, prerequisites, identity, capability, scope, evidence contract, deadline, budget and recovery behavior. An objective is not complete merely because one task is. Reject cycles and duplicate claims. Wake the existing controller on meaningful events; use bounded timers only where needed.
- Immediately before consequential invocation, the existing supervisor enforces the intersection of parent authority, specialist ceiling, task scope, current grant and protected restrictions. Denied work never reaches the tool. Revalidate after inference, handover, restart or revocation. A model can neither supply authority nor certify its effects.
- Bind consequential results to durable receipts: task and attempt, accountable specialist, capability/version, request identity, authorization decision, outcome, artifact or evidence identity, measured usage, time and verification state as applicable. Missing, stale, foreign or contradictory evidence cannot prove completion. Minimize and redact sensitive data.
- Carry task and objective budgets through claims, retries and restart. Subtasks consume their parent budget. Exhausted or expired budgets never silently renew. Use isolated deterministic workers when practical; enforce filesystem and network scope, process ownership, resource bounds and cleanup. Concurrent workers must be independent, authorized and resource-safe.
- Keep prior findings, failed approaches and independent retests. Scope retests to the original criteria and applicable capability version, without erasing evidence. Derive coverage and bounded follow-ups from accepted evidence. Govern source retrieval with official or permitted interfaces, freshness, deduplication, cooldowns and bounded requests.
- Read Mission Control views from authoritative evidence. Preserve StarNet's verified Outbox and catch-up briefing; report missing or unverifiable state as unknown or held.

## Alternatives considered

Adopting the ARTEX runtime duplicates orchestration and complicates ownership. A new graph database duplicates persistence without a measured need. Fixed workflows alone do not cover new dependencies or recoverable failures. Extend the current controller, scheduler, protected supervisor, capability registry and SQLite incrementally instead.

## Boundaries and sequencing

Preserve ADRs 0001–0015, particularly [broker](0003-broker.md), [controller](0009-persistent-controller.md), [engineering evidence](0011-engineering-evidence.md), [continuous improvement](0012-continuous-improvement.md), [persistence](0013-persistence-compatibility.md), [handover](0014-swarm-handover.md) and [monitoring](0015-operational-monitoring.md). No change to the frozen P2.4 scratch trial: eight definitions, only the read-only Valuer exercised, separate independent review. Deliver ARTEX-derived requirements through P2.5–P8. One resident model and one active request, production/publication held and AUD $0 unapproved spend. No new dependency, migration, model, integration, grant or release follows from this ADR. Any direct reuse of ARTEX code needs separate dependency, license and security review.

## Validation and rollback

Use milestone-specific negative tests for dependency and evidence integrity, expiry/revocation, zero denied tool calls, bounded budgets, restart with no duplicate effects, uncertain execution, native worker isolation and truthful projections. Distinguish scratch, protected regression, native and release evidence. Roll back each increment without losing compatible historical records or clearing an unresolved hold; any future schema change follows ADR-0013.
