# ADR-0002 — Local execution and capability boundaries
Date: 2026-12-21
Status: accepted requirements; implementation qualification pending
Decision: retain one resident Ornith model and one active request, baseline Nexus/Venture compute-time allocation 35/65. Native token admission, verified ownership and failure quarantine are mandatory. Neither framework can start a model, directly contact a provider, grant permissions or execute protected actions. Independent capability enforcement and authenticated receipts are required.
Third-party reuse: prefer headless libraries/CLI/stdio. Evaluate upstream origin, pinned versions, hashes, licences, SBOM, security and native resource use before adoption. No silent upgrades, paid services or duplicate inference. No external account, communication, publication, spending, destructive action or deployment without applicable approval. No CRM or customer profile retention.
Alternatives: direct model endpoints and generic shell access are rejected. Dedicated scoped adapters are more auditable. SQLite checkpoint adapter needs separate qualification. Source access is not execution authority.
Validation: reject foreign databases, unsafe paths and unauthorized actions; verify telemetry disabled and native process isolation before activating inference. No inherited native acceptance from other projects.
