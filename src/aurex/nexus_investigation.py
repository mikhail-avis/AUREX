"""Deterministic scanner integrity investigations. No source write or signing authority."""
import time

from . import capabilities, core
from .engineering import Engineering, _encode, _sha
from .venture_selection import OWNER, RESEARCH_CRITERION


def observe():
    """One confirmed mismatch is critical. Unknown readings never imply drift."""
    spec = capabilities.lookup("research.github_bounties", "scan", "1.0.3")
    observed = {}
    try:
        for name, _ in spec.sources:
            observed[name] = capabilities._source_digest(name)
    except (OSError, core.Denied):
        return None
    mismatches = [name for name, expected in spec.sources if observed[name] != expected]
    if not mismatches:
        return None
    return dict(trigger="source_drift", severity="critical", version=spec.version,
                expected=dict(spec.sources), observed=observed, mismatches=mismatches,
                owner="nexus", permissions=["inspect"], budget_aud=0,
                objective="Restore reviewed scanner bytes in an isolated candidate.",
                constraints="Never refresh a digest to bless unexpected bytes.",
                acceptance="Verify source identity, exclusion, cooldown and offline dispatch.",
                recovery="Recheck the original observation before scoping. Hold on change.")


def investigate(book, current):
    if (current["owner"] != OWNER or current["criterion"] != RESEARCH_CRITERION
            or current["state"] not in ("reserved", "cooldown")):
        return False
    evidence = observe()
    if not evidence:
        return False
    queue = Engineering(book)
    item = queue.submit(current["id"], OWNER, capability="research.github_bounties",
                        operation="scan", requirements=evidence["objective"],
                        criteria=evidence["acceptance"], priority=5,
                        evidence=_sha(_encode(evidence)))
    scope_drift(queue, item)
    return True


def scope_drift(queue, item):
    """Re-read under the existing journal transaction, including after interruption."""
    if (item["state"] != "queued" or item["capability"] != "research.github_bounties"
            or item["operation"] != "scan"):
        return
    eid = item["experiment"]
    with queue.book._db() as db:
        row, items = queue._load(db, eid)
        if row["owner"] != OWNER or row["criterion"] != RESEARCH_CRITERION:
            return
        evidence = observe()
        now = int(time.time())
        live = queue._ready(row, items, item["id"], now)
        if (live["state"] != "queued" or not evidence
                or live["evidence"] != _sha(_encode(evidence))):
            return
        queue._dependencies(live, items, now)
        proof = _sha(_encode([live["id"], live["attempt"], live["deadline"], evidence]))
        live.update(investigation=evidence, state="scoped", cycles=1, proof=proof,
                    updated=now, receipts={"scoped": proof})
        queue._save(db, row, live, now)


def progress(book, eid):
    """Only the independent machine publication can close a verified request."""
    queue = Engineering(book)
    for item in queue.pending(eid):
        if item["state"] == "queued":
            scope_drift(queue, item)
        elif item["state"] == "verified":
            proof = capabilities.deployment(item)
            if proof:
                queue.advance(eid, item["id"], "resolved", proof)
    return queue.resume(eid, OWNER)
