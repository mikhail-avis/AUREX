# ADR-0001 — AUREX orchestration and scope
Date: 2026-12-21
Status: accepted by owner for development; dependency promotion pending tests
Deciders: owner

Context: recovered independent scanner bf46a7e078b5a5533e282f71464a18310e16aff5; 41 regression tests passed in the development container. AUREX is a new isolated opportunity-scanning implementation, not a product business. Target AUD 500/month verified net, AUD 0 spend without approval.
Decision: use LangGraph for routing/checkpoints and CrewAI only for bounded optional specialist review. Deterministic scanning, valuation and persistence do not call an LLM. Keep the scanner's HTTPX and SQLite design; no migration of prior databases. AUREX namespace and state identity only.
Alternatives: custom graph duplicates proven functionality; CrewAI alone overlaps workflow persistence; LangGraph alone is the comparison baseline. Remove CrewAI if it adds no measured benefit.
Consequences: native dependency compatibility and real model admission are unverified. CrewAI gets no tools, delegation, memory, planning or hosted model defaults. Only a qualification callback may run until an independently enforced broker is available. No external transactions or autonomous code execution.
Validation: equivalent offline inputs, actual framework routing, call bounds, fail-closed results, replay/rate limit and native SQLite checkpoint tests. Compare completed objectives, calls, measured tokens and time. Roll back by retaining the baseline checkpoint and exact source receipts; no release or changes to other implementations.
