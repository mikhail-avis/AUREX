# Nexus engineering requests

Development checkpoint following 64485ca402cfd58e6ef47ba5e67a850acc2e9515. See ADR 0005 and the active blueprint continuation.

The internal Engineering API uses the existing AUREX experiment journal. Starting a hold and appending its evidence are a single SQLite transaction. No second database, schema migration, model or service. The trusted local file boundary still applies. A digest checks consistency and cannot authenticate a deployment.

## Operation

- submit records the experiment, hypothesis, worker-owned checkpoint, capability, attempted operation, supporting evidence digest, priority, requirements, dependencies, acceptance criteria and conditions for resumption. A missing callable scanner files a request after permission checks and before dispatch. Permission denial does not request expanded access.
- At most eight capabilities per experiment. Matching submissions deduplicate. Conflicts fail closed. Dependencies refer to earlier requests on that experiment. pending presents prerequisites before dependants, then uses descending priority among available choices. get retains the recorded request and experiment status after closure.
- advisory constructs a normal Nexus request for the existing 35/65 scheduler. No model is automatically invoked. Input is untrusted data. No advisory response grants execution rights.
- advance records scoped, built, measured and verified stage evidence references. Three cycles maximum, with a 60-second cooldown before a retry. Rejection blocks resumption. Resolution needs an independent deployment lookup. Revocation during the hold blocks continuation.
- resume requires the same worker, original deadline and attempt budget, current deployment evidence for every request, and renewed capability checks. Only a reservation or cooldown is returned. Existing in-flight and quarantined attempts cannot enter this workflow. Expiry and cancellation release a suspended primary.

## Acceptance boundary

Stage claims are internal records. No live deployment verifier exists. Resolution and successful resumption were exercised only with a test fixture. The next gate is an independently qualified versioned capability registry and deployment health lookup, with separate release controls. No promotion, platform access, inference qualification rerun, real commercial transaction or spending.

## Native fixed regression

First manifest a4b5f215ea842fc7f5e17f2d217506e18fe4bc7b7b31471bf3e22cdc2f77b7ce ran 178 tests. One failure in test_dependencies_priority_and_missing_references, exit 1. The queue ranked a dependent ahead of its prerequisite. Only engineering.py changed to apply priority among dependency-ready entries.

Corrected manifest 13ab74c582a5406c68104bafd368db2feaa5fe9f418b3d3aa04ab6bf5e4e147a passed 178/178 including 13 new offline tests, exit 0. Both runs were unsandboxed with separate consumed approvals, zero errors, skips, expected failures or unexpected successes and no remaining quarantine.

tests/test_engineering.py SHA256 f6e34d7410eff2c29441df9e11bec22a89e0c7d5cb917128f47bc3f68c53851c
src/aurex/engineering.py SHA256 dd49b39036b486393f6b477f501a2aa42cdcd7fed5ca2675a26cb8aba6120f40
src/aurex/experiments.py SHA256 50fef5ac61e569023fb62e25e37a69f63ccef42e3d29be316616f8150ba638bd
src/aurex/research_operation.py SHA256 15a63cb2921e41e9e4014d363e44bc3a83d1eff87d014228c2090047a07b96ba

## Scanner integrity investigation

Parent 00ca687. Windows fixed manifest 5f36a5ab7e7ac535eb54ee48b8df3e9ef02441a5a5cbacbd06c1ff87bea1cc45 passed 242/242, exit 0, no skips. The previous scanner checkpoint used a native child process and four racing database connections. Reused PIDs and HTTP responses were simulated. Old timestamp claims, missing research returns and uncertain owners remain held. General discovery cannot verify an individual opportunity.

During venture-operate, a failed scanner check on a compatible reservation triggers Nexus comparison against the three registered source digests. One critical mismatch warrants a priority 5 investigation. The existing journal deduplicates per experiment and capability. A second matching observation scopes it once. A changed reading or unreadable file cannot approve a repair. The experiment deadline bounds the hold. Only inspection is granted. On restart queued work rechecks the observation. The controller resolves verified requests only through the existing signed publication check. Resume and dispatch independently recheck readiness. No machine trust or permissions changed.

### Audit and next work

* Engineering.submit, pending and advance persist dependencies, retries and stage digests. The digest API can record external claims without executing a build. Never interpret these as independently qualified work. The new scoped investigation records actual observed hashes. Fixtures inject drift, later stage digests and a temporary publication key. No deployed capability was produced.
* Engineering.advisory prepares a request. Four-agent Nexus scheduling remains outstanding. The broker has admission, quarantine and recovery paths. The 35/65 scheduler queue is in memory. Model and executable bytes match native-assets.md. Runtime residency, native throughput and fairness were not measured here.
* Next bind isolated candidate construction and rollback to measured source evidence, then require bounded test and review receipts. No autonomous shell, gateway proof access or self-signing. Extend investigation beyond active Venture reservations, add durable independent triggers, technical research, role-specific handovers, comparative benchmarks and post-deployment measurement. Require independent deployment authority for real qualification.
* Venture selection, 2100-second reservations, discovery dispatch, quarantine and typed reconciliation exist. Signed resumption was tested offline. Browser fixtures, commercial fulfilment, settlement, live delivery and independent production acceptance remain separate gates. AUD 0.

## Isolated research adapter candidate

Parent a6c65be. Fixed Windows suite 244/244, exit 0, zero skips. Manifest d934f646d81763beeade94c2d2f82aa1f1d13aeae27aab6201c554ad841045a6. The RED run failed the missing build case. Two tests use actual temporary source copies and reopen the ledger in process.

This extends the inspection-only checkpoint for new scopes. On the next operational step Nexus can reconstruct research_operation.py in memory when line ending conversion alone reproduces its registered digest. It checks all source observations, scope receipt, dependencies, cycle and deadline, then compiles the exact candidate without running it. The build receipt binds input and output. Discarding the bytes leaves the original untouched. Reopening requires unchanged observations. Earlier inspection-only records remain held. Other changes cannot use this recipe. No source installation, deployment, benchmark or rollback qualification.

Start [P1.1](blueprint-continuation.md) with independent candidate test and review evidence before measurement and qualification. Do not promote arbitrary stage digests. The machine deployment trust location was absent on GAMINGPC. Real verification requires separately authorized independent provisioning and signed publication under docs/capabilities.md. No private signing key belongs in AUREX.
