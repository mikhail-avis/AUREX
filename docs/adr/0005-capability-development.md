# ADR-0005 — Autonomous engineering and capability development
Date: 2026-12-21
Status: accepted requirements; implementation qualification pending
Decider: owner

Context: Venture cannot monetise opportunities if missing capabilities require routine manual programming. Nexus should improve both swarms and the entire non-protected system.

Decision: durable engineering request references the opportunity, missing capability, attempted operation, constraints, acceptance criteria and checkpoint. Nexus Architect scopes and researches; Engineer integrates or builds; Optimiser benchmarks; Verifier independently validates. Prefer headless open-source tools and existing adapters before custom development. Pin upstream versions and hashes, inspect licensing and notices, dependency inventory/SBOM, security, native Windows resource consumption and failure recovery. Use deterministic tests and the existing protected shared model for reasoning only. No additional inference residency. Requests deduplicate and use bounded retries/cooldowns; resume Venture from its durable checkpoint after validated deployment. The capability registry exposes versioned typed operations, required authority, inputs, limits, adapter provenance, and health. No arbitrary shell or unscreened generated code in Venture.

Alternatives: manual integration (owner bottleneck); unrestricted self-modification (unacceptable authority and reliability risks); controlled Nexus engineering (selected).

Consequences: locally test isolated changes before promotion. Engineering success is a measured operational improvement, not a proposed tool. Preserve existing API/state contracts or perform explicit tested migration with rollback. Never let self-generated code bypass authorization gates, secure storage, source ownership, inference broker or release controls.

Validation: actual missing-capability request -> measured implementation -> independent regression/security acceptance -> controlled deployment -> resumed experiment. Rejection and rollback must work; verify no competing model or other project changes.
