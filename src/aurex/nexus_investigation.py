"""Deterministic scanner integrity investigations. No source write or signing authority."""
import time
import hashlib
from pathlib import Path

from . import build_identity, capabilities, core
from .engineering import Engineering, _encode, _sha
from .nexus_acceptance_gaps import acceptance_gaps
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
    inputs = build_identity.inputs(spec, observed)
    return dict(inputs=inputs, trigger="source_drift", severity="critical", version=spec.version,
                expected=dict(spec.sources), observed=observed, mismatches=mismatches,
                owner="nexus", permissions=["inspect", "offline_exact_restore"], budget_aud=0,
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
        elif item["state"] == "scoped" and item.get("investigation"):
            _materialize(book, eid, item["id"], build=True)
        elif item["state"] == "verified":
            proof = capabilities.deployment(item)
            if proof:
                queue.advance(eid, item["id"], "resolved", proof)
    return queue.resume(eid, OWNER)


def candidate(book, eid, rid):
    """Reconstruct the isolated bytes only while an exact built hold is current."""
    return _materialize(book, eid, rid, build=False)


def _materialize(book, eid, rid, *, build):
    queue = Engineering(book)
    name = "research_operation.py"
    with book._db() as db:
        row, items = queue._load(db, eid)
        now = int(time.time())
        item = queue._ready(row, items, rid, now)
        report = item.get("investigation")
        if (row["owner"] != OWNER or row["criterion"] != RESEARCH_CRITERION
                or item["capability"] != "research.github_bounties" or item["operation"] != "scan"
                or item["state"] != ("scoped" if build else "built")
                or item["cycles"] != 1 or not report or report != observe()
                or report["mismatches"] != [name]
                or item["evidence"] != _sha(_encode(report))
                or item["receipts"]["scoped"] != _sha(_encode(
                    [rid, item["attempt"], item["deadline"], report]))):
            raise core.Denied("No current exact restoration scope")
        queue._dependencies(item, items, now)
        path = Path(capabilities.__file__).with_name(name)
        core.check_state_path(path)
        try:
            with path.open("rb") as source:
                raw = source.read(12001)
        except OSError:
            raise core.Denied("Source unavailable") from None
        before = hashlib.sha256(raw).hexdigest()
        if len(raw) > 12000 or before != report["observed"][name]:
            raise core.Denied("Changed repair input")
        data = raw.replace(b"\r\n", b"\n")
        after = hashlib.sha256(data).hexdigest()
        # These prerequisites were established by the protected scope checks above.
        # No model output or caller-supplied verdict may satisfy the checklist.
        required = ["current-scope", "observed-input", "registered-output"]
        checked = ["current-scope", "observed-input"]
        if after == report["expected"][name] and data != raw:
            checked.append("registered-output")
        gaps = acceptance_gaps(required, checked, [])
        if gaps:
            raise core.Denied("Candidate acceptance incomplete: " + ", ".join(gaps))
        # Compile only exact registered bytes. Never import or run a candidate.
        compile(data, name, "exec", dont_inherit=True)
        if observe() != report:
            raise core.Denied("Source or build environment changed during reconstruction")
        receipt = dict(recipe=build_identity.RECIPE, inputs=report["inputs"],
                       source=name, before=before, after=after,
                       size=len(data), scoped=item["receipts"]["scoped"],
                       rollback="Discard isolated bytes. Original source is unchanged.")
        proof = _sha(_encode(receipt))
        now = int(time.time())
        queue._ready(row, items, rid, now)
        if build:
            item["receipts"]["built"] = proof
            item.update(state="built", proof=proof, updated=now, candidate=receipt, native_build=proof)
            queue._save(db, row, item, now)
        elif (item.get("candidate") != receipt or item["proof"] != proof
              or item["receipts"].get("built") != proof):
            raise core.Denied("Candidate receipt mismatch")
        return data
