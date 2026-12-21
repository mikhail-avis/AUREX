# ADR-0006 — Authenticated website access and credential isolation
Date: 2026-12-21
Status: accepted requirements; implementation qualification pending
Decider: owner

Context: real opportunity exploitation may require owner-authorised access to social networks and established marketplaces, including Facebook, Marketplace, Instagram, eBay, Gumtree and Etsy. Platform feature availability and rules differ; no assumption of unrestricted access.

Decision: design typed authenticated web capability adapters, official scoped APIs first, browser automation only for permitted operations. Candidate technologies: pinned Playwright, existing HTTPX, Windows DPAPI or appropriate OS-bound secure store. Benchmark actual Windows headless resource use and verify upstream versions/licences/security before integration. Owner establishes approved account/session or supplies credentials through a local protected enrollment interface, never chat or model prompts. Reuse valid encrypted isolated browser state per account/platform. Use account references, short-lived scoped grants, explicit allowed destinations/operations, redacted result schemas, bounded retries and session renewal where permitted. No credential disclosure to LLMs, logs, Git, ordinary state or third-party services. Protect session material as credentials. Detect expired sessions, security challenges, access denial, changed interfaces; stop and request owner intervention for necessary authentication/verification. Do not bypass CAPTCHA, MFA, access controls or platform restrictions; no credential harvesting, arbitrary navigation to untrusted login destinations or automation of prohibited operations.

Nexus may build and repair adapters under ADR-0005, not grant new account access. Separate authentication from publication, messages, account creation, purchase and other consequential actions; require applicable scoped approvals. Prefer local session reuse rather than repeated login. Browser worker has separate owned lifecycle, resource limits and no inference model.

Alternatives: store raw passwords or send to model (rejected); API-only (may not cover lawful permitted operations); typed API/browser adapters with local vault (selected).

Validation: first use local synthetic login fixture; prove correct origin binding, secret redaction, session isolation/encryption, expiry and challenge handling, denied action rejection, no unintended outbound calls, owned cleanup, rollback. Then explicitly enrolled test account and platform-specific permission validation. No real website login or dependency installation authorised by this architecture alone.
