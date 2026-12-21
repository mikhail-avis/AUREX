"""Fixed read-only Venture capability. No generic dispatch or dynamic destinations."""
from dataclasses import dataclass
import hashlib
import json
import re
import time

from . import core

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


def execute(book, op):
    """One explicit attempt. Deferred work requires a fresh eligibility check.

    Completion means the scanner returned unverified observations. No payment,
    demand or satisfaction of the experiment criterion is inferred.
    """
    if (type(op) is not Research or type(op.experiment) is not str
            or not re.fullmatch("[0-9a-f]{32}", op.experiment)
            or type(op.worker) is not str or not re.fullmatch("[A-Za-z0-9_.-]{1,80}", op.worker)
            or type(op.attempt) is not int or not 1 <= op.attempt <= 3):
        raise ValueError("Invalid research operation")
    if core.authorize(PERMISSION) is not True:
        raise core.Denied("Research permission unavailable")
    current = book.recover()
    if (not current or current["id"] != op.experiment or current["owner"] != op.worker
            or current["state"] not in ("reserved", "cooldown")
            or current["attempt"]+1 != op.attempt
            or current["deadline"]-int(time.time()) < MIN_REMAINING):
        raise core.Denied("Research reservation unavailable")
    store = core.Store(book.path.with_name("opportunities.sqlite"))
    wait = store.status()["next_at"] - int(time.time())
    if wait > 0:
        raise core.Deferred(wait)
    started = book.start(op.experiment, op.worker)
    if started["attempt"] != op.attempt:
        book.cancel(op.experiment, op.worker)
        raise core.Denied("Reservation changed during admission")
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
    return book.finish(op.experiment, op.worker, op.attempt, outcome, source, digest)
