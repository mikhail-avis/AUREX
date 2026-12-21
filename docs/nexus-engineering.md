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
