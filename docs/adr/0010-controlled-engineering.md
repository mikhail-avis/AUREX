# ADR-0010 — Controlled engineering execution
Date: 2026-12-22
Status: Accepted design direction. Implementation and qualification tracked in the [active roadmap](../blueprint-continuation.md).
Decider: AUREX owner

## Context

The first repair recipe only restores exact registered research adapter bytes. Broader engineering needs explicit limits.

## Decision

Architect defines a bounded objective and checks existing open-source tools first. Engineer constructs a reversible candidate from an authenticated snapshot using approved roots, operations and resource limits. Verify provenance, licences, dependency pins, notices and Windows compatibility. Route source changes and tests through applicable gateway controls.

## Alternatives considered

Unrestricted shell execution exposes the host. Editing live source first makes rejection and recovery unsafe.

## Consequences

Exclude supervisor, ownership, permissions, credentials, acceptance records and independent approval mechanisms. Preserve the original, candidate diff, build identity and rollback instructions. No second trunk or permanent runner.

## Validation

Deny path escape, linked files, stale base, unauthorized commands and protected edits. Rebuild identical candidate bytes and discard them without changing the original. Qualify deployed rollback separately.
