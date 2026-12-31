# AUREX consolidated development roadmap

Adopted 22 December 2026. This is the active implementation order under the [primary blueprint](blueprint.md). It supersedes prior sequencing. Retain ADRs 0001–0007, compatible passes and existing safeguards. The [historical checkpoint record](blueprint-history.md) preserves earlier receipts. See the [Nexus audit](nexus-engineering.md) for the latest engineering evidence.

**P2.3 native Windows restart qualification passed. P2.4 Valuer fixture, native Windows scratch qualification and authoritative source integration passed (427/427 fixed regression tests).** P1.1 passed 257 Windows tests for the registered scanner. See [stage evidence](nexus-engineering.md#p11-stage-evidence) for scope and remaining gates. The pre-P1 development baseline on `development/aurex` is `2c3d072f953df7446a5df8d08658128d19bdbdae`, tree `3780fb04eeb3d59b32c7fabd767493b7c9616861`. Its recorded native Windows suite passed 244/244. The roadmap does not certify runtime activation.

## Architecture

| Swarm | Four logical agents | Objective |
| --- | --- | --- |
| Nexus | Architect, Engineer, Optimiser, Verifier | Initiate investigations, implement improvements, measure and independently challenge results |
| Venture | Sentinel, Valuer, Controller, Executor | Discover, assess and pursue permitted opportunities, verify outcomes and account for them |

The protected supervisor enforces authority and recovery. The persistent operational controller coordinates these eight agents. Keep LangGraph routing, SQLite persistence, optional bounded CrewAI review and HTTPX acquisition. No forced inference. Use one resident Ornith 1.5 9B Q4_K_M model through the KoboldCpp broker, one active request, native token admission, reserved output, isolated contexts and quarantine on uncertainty.

Under sustained demand, aim for 35% Nexus and 65% Venture by measured service time where feasible. While both queues are eligible, at most two consecutive critical Nexus dispatches may occur before Venture gets a turn. Weighted catch-up must respect this cap. Either swarm may borrow idle capacity. Within Nexus, give waiting noncritical jobs a turn to prevent starvation.

For example, suppose both queues stay backlogged, every Nexus job is critical and takes 1 ms, and each Venture job takes 13 ms. At most 2 ms of Nexus service per 13 ms of Venture service gives Nexus a long-run upper bound of 2/15 (about 13.33%). The scheduler may dispatch fewer than two critical Nexus jobs between Venture turns.

Maintain one primary Venture effort with bounded alternative discovery. Prefer existing paid tasks, buyer demand, services and lawful low-capital opportunities. Justify product creation with evidence. Target AUD 500 monthly net profit. Unknown or zero rewards remain eligible. Rewards and revenue never gate engineering, release or unrelated authorized research. Keep estimates separate from independent settlement evidence.

## Delivery sequence

### P0 — Preserve the qualified foundation

Retain the hypothesis registry, deterministic assessment, 2,100-second discovery reservations, typed dispatch, quarantine, reconciliation, engineering dependencies, versioned capabilities, browser fixtures and broker controls. Scanner 1.0.3 passed native child-exit recovery at 00ca687. PID reuse and HTTP were simulated. The a6c65be handover used test trust. The 2c3d072 recipe compiles an isolated exact restoration of research_operation.py. No general build execution, live provider or deployment credit follows.

### P1 — Engineering integrity · scanner development gates passed

P1.1 Bind transitions to evidence. P1.2 Reproduce candidate identities. P1.3 Verify exact candidate test receipts. P1.4 Check independent review. P1.5 Exercise rejection and rollback. P1.6 Preserve historical readability throughout.

P1.1 rejects unsupported positive transitions. P1.2 passed 262 Windows tests including separate build and replay workers. P1.3 passed 266 Windows tests. P1.4–P1.6 passed 273 Windows tests within scanner scope. Live trust and installed rollback remain gated. Preserve capabilities.py deployment verification and experiments.py schema checks. Any protected change requires separate approval.

Exit when unsupported transitions fail closed, earlier evidence remains readable and the approved Windows suite passes. On failure retain the hold and revert only the reviewed change.

### P2 — Persistent operation · after P1

P2.1 Durable controller. P2.2 Independent Nexus tasks. P2.3 Persistent inference scheduling. P2.4 Four profiles per swarm. P2.5 Evidence-linked handovers. P2.6 Restart recovery. P2.7 Bounded idle scheduling.

Extend existing routing, journal and inference scheduler contracts. [P2.1 wake conditions](persistent-operation.md) passed 279 Windows tests. [P2.2 independent integrity investigations](persistent-operation.md) passed 284 tests. P2.3 qualified durable inference scheduling across a native Windows restart under the existing protected broker boundary. Apply ADR-0013 before changing storage. Interrupt both lanes at dispatch and completion. Require one admission per attempt, no duplicate effects, preserved holds and safe restart. Disable new dispatch and restore verified compatible state if recovery fails.

**P2.3 checkpoint — 27 December 2026 (Windows):** protected ExileLab regression passed 315/315 with no failures or skips at `b8f633268fe928e47851043fd8eac8491d5c8f7d`. Fixture-process tests cover Nexus and Venture: a crash before the broker journals a dispatch leaves both requests pending; a journaled but unresolved dispatch remains held and is not replayed; a crash at completion preserves the completed identity and token accounting and lets the next request run once. This is component evidence, not native inference restart qualification or production acceptance.

**P2.3 native Windows restart qualification passed** at 7de642107c43c6d1f040bfd241ac37f5402c15ac. The receipt records scheduler_passed and verified cleanup for both owned model sessions. Across restart, Venture went from one pending request to one completion and an empty queue, with zero rejections. Every Nexus accounting field matched its checkpoint. Production remained disabled.

Code Reviewer verified the approved executable and model digests, scheduler Git blob d050e0d248bbd0b0f60712e306ef9827afffb86f, and the receipt SHA-256 89919e75fe42023ea066782ec6af8f4694a3ad0710a71a16dd32079b00f23513. The local qualification evidence is in `%TEMP%\aurex-scheduler-qualification-gso8dv5j` (receipt.json and scheduler-identity.json).

**P2.4 frozen Valuer trial (fixture only).** At a9c4695b35d8f4d5671bc5bbc37d006005c340fb, Code Reviewer independently ran the two-request broker-fixture test in scratch (1/1 passed). The Valuer adapter rejected the first reply requesting publication. The second prompt excluded the first task ID and evidence marker, and its reply yielded an investigate advisory citing only its own evidence. Independent integration review confirmed that the target contained the exact tested files, all eight revision-1 profiles had empty action ceilings, and only the advisory Valuer was wired. The subsequent native Windows scratch qualification also passed.

**P2.4 native Windows scratch qualification — verified 1 January 2027.** At the `f46713096b2f99c1cc1a0dc89e5696e3994e66b2` baseline, the frozen read-only Valuer completed two consecutive real local-model reviews, both yielding `investigate` advisories; the receipt records `valuer_passed`, verified cleanup, and `production_enabled=false`. The original receipt was independently read back and its SHA-256 matched `bd17860b502e8c151e7ef6d7d02801a9c841125c7736f9825e66a3b6e76561c1`. The [evidence index and frozen candidate identities](https://github.com/mikhail-avis/AUREX/blob/e726e8719625999e24ae234affca2f7e1e88e398/docs/coverage-archive/2027-01-01/native-valuer/evidence-index.md) record broker/scheduler evidence hashes and both candidate Git blobs. The exact candidate source/test pair was subsequently integrated in the authoritative local commit `3b1afe763cfaa4d963c423176d76c1204950468f`, after the fixed Windows regression passed 427/427 (exit 0; no failures, errors or skips) against manifest `0744844d570423ee8a756aaf2a0b3103668c16e4fafa500d533408cc8c474428`. Both candidate Git blobs and the original native qualification receipt were preserved. P2.4 integration is complete; no production activation, additional specialist qualification, or fresh native Valuer trial is implied.

### P3 — Nexus engineering · after P1 and relevant P2 contracts

P3.1 Detect anomalies. P3.2 Investigate independently. P3.3 Retrieve authorized technical evidence. P3.4 Compare open-source options. P3.5 Specify interfaces and acceptance. P3.6 Construct isolated candidates. P3.7 Test. P3.8 Benchmark. P3.9 Verify or reject. P3.10 Integrate independent deployment.

Extend engineering, research, capability and review contracts. Require a genuine deficiency, reproducible improvement, security review, negative tests and evidence for all applicable roles. Reject and discard failed candidates. Independent machine trust was absent at adoption. Live deployment needs separate provisioning and authorization. Continue offline work while held.

### P4 — Venture operation · parallel where independent

P4.1 Targeted research. P4.2 Qualified source adapters. P4.3 Feasibility. P4.4 Primary selection. P4.5 Authenticated browser qualification. P4.6 Execution preparation. P4.7 Permitted fulfilment. P4.8 Reconciliation.

Begin independent adapter work on P0. Use P2 for persistent execution. Extend selection, research, accounting and browser fixtures. Preserve ADR-0006, official APIs first, protected local enrollment, isolated sessions, destination restrictions and stop on authentication challenges. A general scan cannot satisfy targeted research. Demonstrate one authorized workflow with objective-specific evidence and no duplicate effect. Disable a failing adapter and quarantine uncertain returns.

### P5 — Inter-swarm integration · after P2, P3 and relevant P4 operation

Demonstrate a missing capability, one durable request, suspension, actual implementation, independent qualification and controlled deployment. Recheck availability at resume and dispatch. Require one compatible execution under the original budget. Exercise cancellation, expiry, revocation and failed deployment. Restore the hold on failure. Qualify real rollback separately under deployment authority.

### P6 — Continuous improvement · after P5 for closed-loop adoption

Start instrumentation in P2. Bound telemetry, cluster faults, establish baselines and compare controlled experiments. Retain failed approaches and protect Venture capacity. Demonstrate evidence-triggered improvement without repeated failed work. Stop experimentation and preserve the last verified candidate on regression.

### P7 — Native operational qualification · before activation

Bring forward broker prerequisites as needed. Measure native residency, sequential generation, context isolation, scheduling fairness, queue latency, CPU, RAM, VRAM and stability. Verify installation, one-click start, shutdown, restart, secure updates, rollback, Mission Control and independent release acceptance. Refuse activation on failed checks. Preserve the previous verified installation.

### P8 — Commercial operation · separately gated

After qualification and applicable authorization, pursue permitted opportunities, verify delivery, reconcile actual settlement and optimize measured net profit. Suspend uncertain actions pending reconciliation. No spending, account creation, external communication, publication, remote pushes, production deployment or authority expansion follows from this roadmap. AUD 0 expenditure.

### StarNet lessons for Mission Control, handovers and recovery

Owner-approved direction, 2026-12-26. Source review only: [StarNet source at 9e6b45c](https://github.com/androoAGI/starnet/tree/9e6b45c9d78dc24815656131853732ffc798b7ee). Borrow design patterns, not code, artwork, runtime, account connections or revenue claims. This adds acceptance criteria under P2.5, P6 and P7; it does not reorder the roadmap or mark any gate passed.

1. **Outbox first (P7, using P2.5 records).** Start with one genuine Venture draft, local only. Mission Control reads existing task records and verified evidence. Show the actual artifact reference, task and contributor identities, timestamp, review state, and the next action. Artifact and accepted receipt must match before displaying verified; an agent's summary never establishes success. After restart, the same draft appears once. Missing, stale or mismatched evidence must appear as unknown or held, not done. Do not create a competing source of truth. [StarNet deliverable store](https://github.com/androoAGI/starnet/blob/9e6b45c9d78dc24815656131853732ffc798b7ee/sidecar/deliverable-store.js)
2. **Narrow handoffs (P2.5).** Granted tools and discoverable tools can only shrink to the intersection of the parent grant, recipient's grant and task scope. Recheck on resume, before execution and after revocation. Test that an inspection handoff cannot publish or acquire new authority, including after interruption; reject stale or duplicate effects. [StarNet capability gate](https://github.com/androoAGI/starnet/blob/9e6b45c9d78dc24815656131853732ffc798b7ee/sidecar/capability/capGate.js)
3. **One returning-owner brief (P6/P7).** Derive completed work, held work with the actual reason, and the next owner decision from the same evidence as the Outbox. Test invalid or interrupted work stays out of Done; label unknown cost or missing settlement as unknown, not zero. Keep useful bounded failure detail and redact credentials, account data and prompts. The view must be independently disableable without changing execution or evidence. [StarNet briefing tests](https://github.com/androoAGI/starnet/blob/9e6b45c9d78dc24815656131853732ffc798b7ee/test/away-briefing.test.js)

**Entry gate:** reconcile the held ExileLab transaction and requalify the browser path before new protected changes. Keep ExileLab in charge of tests and commits, one local inference request at a time, existing approval boundaries, AUD 0 unapproved spend, and production/publication held. The initial Outbox is not a marketplace integration or evidence of sales. Do not expand to a full dashboard until the single-draft restart test passes.

### FounderOS-inspired owner decision queue (P7; design only)

Add one read-only **Needs you** view to the existing Mission Control Outbox and catch-up briefing. Project pending decisions from authoritative approval records, not a second ledger. Show the requester, exact proposed action or an authorized reference to it, scope, expected cost (unknown is not zero), expiry, current state and the supported review path. Keep secrets and private payloads out of excerpts and logs. Start with one local ExileLab review; route the owner to the existing approval surface. Mission Control cannot grant, renew or execute approval.

Acceptance: chat and Mission Control references point to the same decision identity and reviewed payload; show source and last-checked time. A changed payload requires fresh review through the existing gate. Expired, rejected, already-consumed or unverifiable requests cannot appear actionable, including after restart. Verify one row per decision and no extra execution, with synthetic fixtures explicitly labeled as such. The view can be disabled without affecting approvals. This adds no runtime, authority, spending or publication and does not change P2.4.

Reference: [FounderOS approval design](https://github.com/Bennettxai/FounderOS/blob/main/SPEC.md#610-approvals-platform), design reference only.

### Usage per completed job (P7, informed by P6 measurements; design only)

Add a read-only usage summary to each completed job in Mission Control's existing Outbox. Use broker and workflow receipts linked by task and attempt identity: measured model service time (separate from queue wait), input and output tokens, retries, and verified spend with currency and receipt when known. Show provenance and distinguish estimates, verified zero and unknown. A swarm total is not a per-job measurement. Do not infer prices from tokens, invent missing retry counts, or attribute unmatched receipts. Include resource usage from attributable failed attempts without treating them as completed work. No separate ledger, spending authority or change to the P2.4 trial.

Acceptance: match one real completed task to its authoritative receipts; prove repeat reads and restart do not double-count a duplicate attempt, and missing or foreign evidence stays unknown rather than zero. Distinguish scratch fixtures from live measurements. Compare extra work (for example, a second review) only against a defined quality measure and actual usage. [FounderOS metering design](https://github.com/Bennettxai/FounderOS/blob/main/SPEC.md#612-metering-budgets-and-the-spend-gate) is a design reference, not a dependency.

### ARTEX design requirements (P2.5–P8; not yet implemented)

Owner-adopted 27 December 2026. See [ADR-0016](adr/0016-evidence-driven-execution.md). This extends, rather than replaces, the StarNet handoff, Outbox and returning-owner requirements. It does not reorder development: P2.4 still defines eight profiles and exercises only the read-only Valuer in scratch, with separate independent review. No ARTEX feature, new grant or additional specialist integration enters that trial.

| Milestone | Increment | Acceptance evidence |
| --- | --- | --- |
| P2.5 Handoffs | Carry stable task, dependency, attempt and evidence IDs, current scope and the original budget across existing handoffs. Recheck current grants immediately before consequential tool invocation. | Unmet prerequisites, cycles and stale or foreign evidence cannot advance work; revoked or out-of-scope actions never invoke the tool. |
| P2.6 Recovery | Restore dependency state, completion receipts, claims and remaining budgets. Preserve uncertain effects in quarantine. | Restart neither repeats verified effects nor refreshes expired budgets; unresolved effects stay held. |
| P2.7 Idle scheduling | Decompose authorized objectives into bounded tasks and wake the existing controller on relevant state changes, with bounded fallback timers. | Dispatch only eligible tasks with a claim, available capability, authority, budget and deadline; no duplicate claims or unnecessary polling. |
| P3 Nexus | Project evidence-linked technical findings from existing records; use isolated deterministic workers, coverage gaps and independent retests. | Workers cannot escape authorized scope; retests bind the original criteria, evidence and capability version without replacing history. |
| P4 Venture | Link opportunities, observations, hypotheses and outcomes to evidence; govern source freshness, request budgets, cooldowns, backoff and deduplication. | Show provenance and uncertainty; keep observed demand and settlement separate from estimates. Use authorized interfaces only. |
| P5 Inter-swarm | Resolve capability dependencies through protected Nexus engineering and resume only eligible Venture work under its original scope and budget. | A verified, compatible resolution releases one eligible wait; stale, revoked or uncertain work stays held. |
| P6 Improvement | Preserve unsuccessful approaches and experiment history; derive coverage gaps from accepted evidence, not activity counts. | A stale or missing result can trigger bounded follow-up; accepted evidence prevents unnecessary repeats. |
| P7 Native qualification | Project objective, task, receipt, budget and recovery status into the existing Outbox/briefing, using authoritative records only. | Native resource, isolation and restart evidence; missing or stale records display unknown or held, not done. |
| P8 Commercial | Use qualified, separately authorized workflows and reconcile actual effects and settlements to receipts. | Independently evidenced outcomes; no unsupported completion, duplicate effects, production activation or spending without authority. |

Keep existing SQLite and the controller as the sources of truth, with one resident model and one active inference request. No new runtime, database, dependency, authority or expenditure is approved. Apply ADR-0013 to any later migration. Use scoped negative tests and reversible increments; implementation and release acceptance remain separate.

## Development and handover

Use only the AUREX V4.1 gateway on GAMINGPC. Recover actual Git state, check idle locks and acquire an exclusive authenticated grant before mutation. Preserve local work. Keep one trunk and isolate XORTRON, RC20 and unrelated systems. For each bounded change record impact, failure reproduction, corrective implementation, focused checks, security review, full manifest-approved Windows regression, exact source identity, rollback and remaining gates. Checkpoint locally and update this roadmap. Release through authenticated handover after verifying idleness.

## Architecture decisions

Retain [orchestration](adr/0001-orchestration.md), [boundaries](adr/0002-boundaries.md), [broker](adr/0003-broker.md), [experimentation](adr/0004-experimentation.md), [capability development](adr/0005-capability-development.md), [authenticated web](adr/0006-authenticated-web.md) and [system evolution](adr/0007-system-evolution.md).

- [ADR-0008 — Four agents per swarm](adr/0008-four-agent-swarms.md)
- [ADR-0009 — Persistent operational controller](adr/0009-persistent-controller.md)
- [ADR-0010 — Controlled engineering execution](adr/0010-controlled-engineering.md)
- [ADR-0011 — Evidence-bound engineering transitions](adr/0011-engineering-evidence.md)
- [ADR-0012 — Measured continuous improvement](adr/0012-continuous-improvement.md)
- [ADR-0013 — Persistence migration and compatibility](adr/0013-persistence-compatibility.md)
- [ADR-0014 — Durable inter-swarm handover](adr/0014-swarm-handover.md)
- [ADR-0015 — Operational monitoring and Mission Control](adr/0015-operational-monitoring.md)
- [ADR-0016 — Evidence-driven execution and persistent intelligence](adr/0016-evidence-driven-execution.md)

## P1.3 candidate tests

Parent 7ad675f. The first RED receipt was invalid. A fresh approval of the same manifest 13c11d38056cd2b0594fc50831508ac985fdf31fde03de2d0563b48f33e98626 isolated the signed wrong-manifest defect, one failure in 263 tests. GREEN 59b3c451c65048ef9b9b95a61e9aefb08f1ea9a35aa13573862e8975b63cdce6 passed 266/266 with no skips, errors or failures.

Stage v3 validates the signed fixed-suite result, including consumed approval, generation format and clean counts. It reproduces the gateway v2 Python snapshot in memory, substituting only the candidate adapter and binding the interpreter and venv configuration. Recheck at review, replay and resolution. A separate encoding test checked the snapshot contract. Tests used simulated signed results. Only the protected gateway ran the actual suite. Independent verification of origin remains essential because a manifest alone cannot authenticate a receipt. No live signature or deployment was claimed. Older records remain readable. Keep incompatible work held on rollback.

## P1.4–P1.6 review and rejection

Parent d45f525. RED 6d8dc814d40892eb7b867c798cde3b1b6af2007df0924b802b15b64e1909fe29 failed the verdict-only and revoked replay cases. GREEN bcae4798241c5e311abbedf6db45348ce8922721419e6c66cb83c2d6e2d2efee passed 273/273 on Windows with no skips or errors. Stage v4 requires the machine verifier signature to attest the builder attribution, distinct reviewer fingerprint, exact build, criteria, adapter, test receipt, manifest, permission and isolated rollback action. The internal recipe identifies its deterministic builder. Resolution replay rechecks trust and deployment.

Fixtures used temporary keys and synthetic receipts. Attribution depends on the independent publisher. No live reviewer independence or deployment is proven. Rejection prevented further candidate access, preserved original source and retained history on ledger reopen. Unattested history stayed readable and could not gain resolution. This covers isolated discard only. Real installation and rollback remain protected. Never downgrade an active hold to gain credit.

P2.1 starts with bounded transitions and restart-safe wake conditions over existing journal state. No new schema without ADR-0013 checks.
