# ADR-0007 — Continuous architectural evolution and controlled deployment
Date: 2026-12-21
Status: accepted requirements; implementation qualification pending
Decider: owner

Decision: Nexus continuously improves all non-protected components: architecture, tools, workflows, intelligence, resource usage, reliability, commercial outcomes and Mission Control. Trigger from actual faults, capability deficiencies, measured latency/resource anomalies, failed experiments and periodic review. Use durable telemetry, minimum samples, deduplication, confidence thresholds, cooldowns and bounded corrective attempts. Anomalies prompt investigation; evidence justifies changes. Redesign only when benefits outweigh regression and migration risk.

Preserve one authoritative AUREX development trunk and exclusive gateway ownership generation across ChatGPT/Work/Dot. Source CAS and ownership proof required, local transfer only. Do not modify XORTRON, RC20 or other workspaces. Isolated experiments must remain subordinate to the authoritative trunk; no competing production implementations. No self-modification of protected authorization, credential access, inference ownership, release gates or evidence integrity. Build and test against revision-bound baseline, independently review comparative results, record changes and rollback, deploy only within established authority. Preserve prior receipts; requalify changed invariants. No unapproved production activation or remote Git mutation.

Alternatives: static software (cannot adapt); unrestricted self-rewrite (unsafe and untraceable); evidence-driven controlled evolution (selected).

Validation: detect anomaly, diagnose, implement, independently benchmark against baseline, reject ineffective change, promote approved successful change and recover from rollback/interruption. Keep stable working components; measure actual benefit. AUD 0 without approval. Existing hardware and qualification holds remain.
