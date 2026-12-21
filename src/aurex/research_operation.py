"""Fixed read-only Venture capability. No generic dispatch or dynamic destinations."""
from dataclasses import dataclass
import hashlib
import json
import re
import time

from . import core
from .experiments import _view

PERMISSION = "research.github_bounties"
# Admission margin, in addition to the scanner's HTTP and response limits.
MIN_REMAINING = 60


@dataclass(frozen=True)
class Research:
    experiment: str
    worker: str
    attempt: int


def _receipt(op, outcome, source, data):
    record = [PERMISSION, op.experiment, op.worker, op.attempt, outcome, source, data]
    raw = json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def _validate(op):
    if (type(op) is not Research or type(op.experiment) is not str
            or not re.fullmatch("[0-9a-f]{32}", op.experiment)
            or type(op.worker) is not str or not re.fullmatch("[A-Za-z0-9_.-]{1,80}", op.worker)
            or type(op.attempt) is not int or not 1 <= op.attempt <= 3):
        raise ValueError("Invalid research operation")


def execute(book, op):
    """One explicit attempt. Deferred work requires a fresh eligibility check.

    Completion means the scanner returned unverified observations. No payment,
    demand or satisfaction of the experiment criterion is inferred.
    """
    _validate(op)
    if core.authorize(PERMISSION) is not True:
        raise core.Denied("Research permission unavailable")
    current = book.recover()
    if (not current or current["id"] != op.experiment or current["owner"] != op.worker
            or current["state"] not in ("reserved", "cooldown")
            or current["attempt"]+1 != op.attempt
            or current["deadline"]-int(time.time()) < MIN_REMAINING):
        raise core.Denied("Research reservation unavailable")
    if not callable(getattr(core, "scan", None)) or not callable(getattr(core, "fetch_leads", None)):
        from .engineering import Engineering
        Engineering(book).submit(
            op.experiment, op.worker, capability=PERMISSION, operation="scan",
            requirements="Restore the existing bounded read-only public issue scanner.",
            criteria="Offline scanner and permission regressions pass and deployed adapter is healthy.",
            evidence=_receipt(op, "missing", PERMISSION, None))
        raise core.Denied("Missing scanner. Nexus engineering review required")
    store = core.Store(book.path.with_name("opportunities.sqlite"))
    store.recover_claim()
    wait = store.status()["next_at"] - int(time.time())
    if wait > 0:
        raise core.Deferred(wait)
    started = book._start(op.experiment, op.worker, op.attempt)
    source = PERMISSION
    data = None
    try:
        if started["deadline"]-int(time.time()) < MIN_REMAINING:
            raise core.Denied("Insufficient remaining time")
        result = core.scan(store)
        new, observed = result["new_leads"], result["observed_leads"]
        if (type(new) is not int or type(observed) is not int or not 0 <= new <= observed <= 20
                or result["classification"] != "unverified_leads"
                or result["actual_profit_cents"] is not None):
            raise ValueError("Unexpected result")
        data = [new, observed]
        source += f".new-{new}.observed-{observed}"
        outcome = "completed"
    except core.Deferred:
        outcome, source = "unavailable", PERMISSION + ".deferred"
    except core.SourceError:
        outcome, source = "unavailable", PERMISSION + ".source_error"
    except core.Denied:
        outcome, source = "uncertain", PERMISSION + ".blocked"
    except Exception:
        outcome, source = "uncertain", PERMISSION + ".interrupted"
    digest = _receipt(op, outcome, source, data)
    return book._finish(op.experiment, op.worker, op.attempt, outcome, source, digest, research=True)


def _verify_return(op, event):
    """Reconstruct only the fixed adapter's bounded return formats."""
    source, outcome = event["source"], event["outcome"]
    data = None
    if outcome == "completed":
        match = re.fullmatch(re.escape(PERMISSION) + r"\.new-([0-9]{1,2})\.observed-([0-9]{1,2})", source or "")
        if not match or not 0 <= int(match[1]) <= int(match[2]) <= 20:
            raise core.Denied("Invalid observation counts")
        data = [int(match[1]), int(match[2])]
    else:
        allowed = {"uncertain": ("interrupted", "blocked"),
                   "unavailable": ("source_error", "deferred")}
        if source not in {PERMISSION+"."+s for s in allowed.get(outcome, ())}:
            raise core.Denied("Unrecognized research result")
    if _receipt(op, outcome, source, data) != event["digest"]:
        raise core.Denied("Receipt mismatch")


def reconcile(book, op, expected_digest):
    """Close a returned read-only scan without replay, success or commercial authority.

    The trusted local journal must show typed dispatch and the adapter's own return.
    No receipt, generic operations and unknown side effects remain quarantined.
    """
    _validate(op)
    if type(expected_digest) is not str or not re.fullmatch("[a-f0-9]{64}", expected_digest):
        raise ValueError("Expected a receipt digest")
    with book._db() as db:
        row = book._owned(db, op.experiment, op.worker)
        if row["attempt"] != op.attempt or row["digest"] != expected_digest:
            raise core.Denied("Stale review")
        events = db.execute("""SELECT * FROM events WHERE experiment=? AND attempt=?
                             ORDER BY seq LIMIT 5""", (op.experiment, op.attempt)).fetchall()
        if not events or events[0]["state"] != "running" or events[0]["source"] != PERMISSION:
            raise core.Denied("Missing typed dispatch")
        if any(row[k] != events[-1][k] for k in ("state", "outcome", "source", "digest")):
            raise core.Denied("Ledger disagrees with journal")
        replay = row["outcome"] == "reconciled"
        if replay:
            events.pop()
        if len(events) not in (2, 3) or any(e["state"] != "quarantined" for e in events[1:]):
            raise core.Denied("Missing quarantine history")
        receipt = events[-1]
        if receipt["digest"] != expected_digest:
            raise core.Denied("Missing return evidence")
        _verify_return(op, receipt)
        state = "expired" if receipt["recorded"] >= row["deadline"] else "failed"
        if len(events) == 3:
            hold = events[1]
            if hold["source"] != PERMISSION or hold["digest"] is not None:
                raise core.Denied("Invalid hold")
            if hold["outcome"] == "cancel_requested":
                state = "cancelled"
            elif hold["outcome"] != "deadline" or hold["recorded"] < row["deadline"]:
                raise core.Denied("Unknown quarantine reason")
        if replay:
            if row["state"] != state:
                raise core.Denied("Inconsistent review")
            return _view(row)
        return book._change(db, row, state, int(time.time()), "reconciled", PERMISSION, expected_digest)
