# AUREX — Active blueprint continuation
2026-12-21. Owner approved architecture update and continued development.
Authority: docs/blueprint.md plus accepted ADRs 0004–0007. Historical source checkpoints are not replaced. 
Baseline: 117 fixed Windows regression passes, manifest 9f8cef01ed380348a691770111ba521036c11bbe94f8438c72e2d1b857b22abc; native live review passed as owner reported (docs/native-live-review-acceptance.md). Gateway V3 verified exclusive ChatGPT generation and preserved baseline. Git commit and local branch identity not independently available via source-only interface.

## Architecture
Venture: Sentinel -> Valuer -> Controller -> Executor, no forced model participation; unknown returns permitted. Nexus: Architect, Engineer, Optimiser, Verifier; durable engineering requests and continuous measurement-driven improvement of all non-protected components. Single primary experiment, alternatives and learning retained. Existing scanner provides possible opportunities; registry accepts speculative hypotheses without provider evidence. Permission and feasibility are distinct from commercial attractiveness.
Existing LangGraph routing, SQLite checkpointing, bounded optional CrewAI review, HTTPX acquisition, broker and recovery retained. No competing implementation or model. Website capability subsystem uses protected local enrollment, scoped account references, isolated encrypted sessions and typed operations. Research API/browser adapters first. No live login or new dependency granted yet.
 
## Implementation order
1. Persistent hypothesis registry and deterministic ranking (no external evidence required). Integrate current CLI. Validate strict inputs, deduplication, preservation of unknowns, no fabricated profit, reopen and isolation.
2. Durable bounded experiment lifecycle and primary selection, typed capability contracts, interruption and stop conditions, actual result accounting. Integrate existing read-only public research as first measured capability; no evidence-first gate.
3. Engineering request queue and Nexus design/build/measure/verify workflow; capability registry and versioned adapter promotion. No arbitrary execution grants.
4. Local authenticated browser fixture qualification: evaluate pinned Playwright/DPAPI or alternatives, isolate credentials and account sessions, enforce destination/operation allowlists, resource and recovery limits; test with no real credentials. Qualify native Windows and approved platform access separately.
5. Expand opportunity sources and real permitted attempts; adaptive prioritisation based on measured outcomes; actual payment evidence; repeatability.
6. General-system monitoring, controlled architectural evolution, Mission Control, one-click install/start/update/shutdown, revision-bound Git and production acceptance.
Keep previously passed hardware evidence and requalify changed invariants. No new runners or needless repetition. Protected controls cannot be unilaterally changed by generated tools. AUD 0 expenditure. Production held.

## Decisions
- docs/adr/0004-experimentation.md
- docs/adr/0005-capability-development.md
- docs/adr/0006-authenticated-web.md
- docs/adr/0007-system-evolution.md

## First revised implementation checkpoint
Verified exclusive ChatGPT generation before modifications; gateway CAS writes and readbacks verified. Accepted four ADRs and active blueprint reference. Replaced unfinished evidence-first tests with 15 speculative hypothesis contracts; added src/aurex/controller.py and integrated hypothesis-add, hypotheses and hypothesis-next into existing CLI. Registry accepts evidence-free hypotheses, optional method, unknown upfront cost and unknown return; stores normalized records in independent AUREX SQLite identity, rejects foreign/empty/changed schema, deduplicates concurrent inserts, bounds backlog to 1000, ranks by ADR-0004 weights using neutral 50 for unknown estimates except unknown evidence gets no bonus. Priority is unverified estimate out of 10000, never actual profit or execution authority. No source network or model calls from registry. Current scope L0 only; next candidate is advisory, not a reservation. No actual experiment lifecycle, automated hypothesis generation or authenticated access yet. Source readback hashes: controller.py bf98e35f88a05a270a15e5761d1ac16a8f6539f0f40ebbae6de4d7cc2510fe83; __main__.py e00a08a827a33e708819c54f335fdf847cbbde831556d29d48c7aaa5e30e92f9; tests/test_controller.py 0490e851d89fe664056353c738a7c7b912fde18ac9d428e73d635896570eba44. Manifest 883d0a1300b5947a3a552405958afc511efb35130e6f48b3e247055037a8bcfb, 41 Python files. Expected 132 tests (117 prior plus 15), pending exact generation-bound local approval and fixed suite execution. No model, browser, actual opportunity or production execution. No AUREX local Git status/commit capability exposed; source/document persistence verified but no Git commit claimed. No spend or new dependencies.

## Speculative Controller regression acceptance — 2026-12-21
Actual Windows fixed test receipt: manifest 883d0a1300b5947a3a552405958afc511efb35130e6f48b3e247055037a8bcfb, 132 tests passed, exit code 0, zero failures/errors/skips/expected failures/unexpected successes, generation b812c9c0ed03419b824021c7700a18ea verified, one-use approval consumed, sandboxed false. All 15 speculative registry tests and 117 existing tests passed. First revised component accepted; no actual experiment, verified payment, autonomous website login, native browser dependency or production activation demonstrated. Next: durable experiment lifecycle, typed permitted capability operations, primary experiment selection, interruption quarantine and outcome accounting, followed by Nexus capability requests. Historical native hardware evidence preserved. No Git commit capability or external changes used in receipt-recording turn.


## Durable Venture primary and development handoff — 2026-12-21
Parent a628c5936fc71ee3dbbe29acd8ed965b87d40b6d on development/aurex. V4.1 verified the owner-approved transfer after confirmation the previous writer stopped. For local sessions with explicit authorisation, use the integrity-checked installed handlers with one process holding the proof in memory. Verify the grant before mutation. Retain the same generation through one-use approval and execution. Release via the verified handler on normal exit and recheck the tunnel. Never print or persist the proof. No automatic takeover. On abnormal exit, inspect locks, approvals and Git state. Require confirmation the writer stopped and explicit authority for exact-generation local revocation. Never clear uncertain jobs automatically. No gateway changes.

src/aurex/experiments.py SHA256 c975806837e88f9535fdaf2d2e4f949976a7a48f33d12a3e9e722c7881303b5f
tests/test_experiments.py SHA256 f81e89efff1300a6f743167156d8cfefaf5b5eebdbaf569d427fb3d6fa28b1d7
Windows fixed suite passed 144/144 including 12 new tests, exit 0, zero failures, errors, skips, expected failures or unexpected successes. Manifest d9774efda7c3a62c925fe0920e2b60ee2ed383d3d032782f2e5bcb82981b9095. Approval consumed, unsandboxed, no quarantine observed.

Reuses SQLite and existing Registry without changing its strict schema. One experiments.sqlite per authoritative state root, unique primary slot, one experiment per hypothesis, transactional history with update/delete protection, bounded attempts, expiry and quarantine. History protection assumes trusted local storage. Worker IDs and receipt hashes are internal metadata, never permissions or verified income. No provider or model invoked by the ledger. Quarantine holds the slot pending separately validated reconciliation. Next integrate the permitted typed research adapter, evidence reconciliation, accounting and Nexus requests. Production and live commerce remain held.

## Typed research operation
Parent f60db7b5335b2e224674328e4bfee1e8f2848797. The internal Research operation uses the existing core.authorize and core.scan permission, fixed GitHub query, HTTPX bounds and persistent provider cooldown. Explicit experiment, worker and attempt required. No arbitrary destination or code input. Uncertain outcomes hold the slot. Counts and digest describe a scan only. No payment, demand or criterion satisfaction inferred. Deadline admission and late-result quarantine do not forcibly stop an in-flight HTTP call. No scheduler or live call enabled here.
Windows fixed suite passed 150/150 including six new offline adapter tests. Exit 0, no failures, errors, skips, expected failures or unexpected successes. One-use approval consumed, unsandboxed, no quarantine observed. Manifest 62991df2b00438914f3256d272bd52cc03d5945d738506a151846fa8231dc061.
tests/test_research_operation.py SHA256 bea7c3cd2e8b57f06f339999a3b81c3f90141dc9e2de098591b246db0542935c
src/aurex/research_operation.py SHA256 7404fcb3093f19a54f5dd309b5298ba9f14f5382702bf137f57d02710bb126ef
Remaining gates include validated quarantine reconciliation, financial evidence and Nexus requests. No live commerce, production or publication.

## Controlled read-only research reconciliation
Parent d5a80d0c27c11cb643d77be1ed1ab2ce09f46b00. Typed dispatch and attempt admission share a transaction. If cancellation or expiry overtakes a scan, preserve the late receipt under quarantine. Explicit research_operation.reconcile checks the worker, attempt, expected digest, typed dispatch, journal and bounded return before releasing the primary as cancelled, expired or failed. No retry, success, payment or new execution authority. A second matching review is idempotent. The local journal is trusted. Legacy untyped operations, missing returns and uncertain external effects stay held. No schema or dependency change. Next gates include financial evidence and Nexus requests.
tests/test_reconciliation.py SHA256 9e9d866f6b22f1ae4f7c63ab939cc88943daecd0d00dc6f8fef2a63e93e8acd4
src/aurex/experiments.py SHA256 7f609c3b39d3a18546577e4bb08ede850b29fdf6de6245f9f16b19c46ee6fa9b
src/aurex/research_operation.py SHA256 364e54c00a58a992d5cdd1550510d96e3da38a0843ab0be34dea87997732f778
Windows fixed suite passed 158/158 including eight new offline tests. Exit 0, no failures, errors, skips, expected failures or unexpected successes. One-use approval consumed, unsandboxed, no quarantine observed. Manifest e292293a778b9c3470b932cc273cdacd5efbb4de58039d55ef0263d3a7d6cb2e. No live commerce or publication.

## Experiment accounting projection
Parent 450157c15a84c4c4cdfd4d91338063d1a9502ee0. Read-only accounting.report requires an existing experiment and AUD. Integer cents, existing Valuer assumptions, rounding residual allocated to costs. Caller estimates cannot supply actuals. Synthetic disjoint settlements test arithmetic and duplicate rejection only. No trusted payment adapter is present. Actuals stay unknown until independent evidence of finality, completeness, fees, costs and exclusive allocation is available. No commercial or spending authority. Nexus engineering requests remain outstanding.
tests/test_accounting.py SHA256 c652c1c887ba104c1de4972f8dc2e007d962ecec2720cd9a1b70513b73328b36
src/aurex/accounting.py SHA256 f25517d5339775454a28d77962d2d226cf70b324e0b05c135a9cbe36cec1c9f5
Windows fixed suite passed 165/165 including seven new offline tests. Exit 0, no failures, errors, skips, expected failures or unexpected successes. One-use approval consumed, unsandboxed, no quarantine observed. Manifest 106f091cdd6f97d8242fe7bd090f7a97c953ff83e5e9d60359f36e235edc87f6.

## Latest checkpoints
[Nexus](nexus-engineering.md) 178/178. [Registry](capabilities.md) 190/190, live trust gated. [Synthetic web sessions](browser-fixture.md) 201/201, manifest b9b5f131d602a7376b2d65c970261760b3ad7534e3955bf949d2af16e4765d19. No live access.
Scanner 1.0.3 Windows 239/239. Native exit, offline resume. [Nexus audit and continuation](nexus-engineering.md#scanner-integrity-investigation).
7ca2b2216d9120f0f9f0b6fd2b2e1f1ab0777a04253cf194015826655397f18e
