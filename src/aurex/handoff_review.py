"""Admission and return checks for the existing read-only research journal."""
from dataclasses import asdict, dataclass
import json
import re
import time

from . import core
from .core import Denied
from .handoff_contract import verify_origin, verify_request
from .engineering import NEXT, _sha
from .experiments import Experiments
from .research_operation import MIN_REMAINING, PERMISSION, Research, _validate, _verify_return


@dataclass(frozen=True, slots=True)
class ReviewedResearchHandoff:
    experiment_id: str
    worker: str
    attempt: int
    evidence_sha256: str
    original_deadline: int
    recorded_at: int
    reservation_sha256: str
    request_ids: tuple[str, ...]
    original_seconds: int
    max_attempts: int
    permission: str



def _retry_history(db, row, attempt, now, *, resuming=False):
    """Bind every earlier typed dispatch and retry receipt to this reservation."""
    origin = db.execute("SELECT * FROM events WHERE experiment=? ORDER BY seq LIMIT 1",
                        (row["id"],)).fetchone()
    verify_origin(row, origin)
    if type(attempt) is not int or not 1 <= attempt <= row["max_attempts"]:
        raise Denied("Invalid research attempt")
    events = db.execute(
        "SELECT * FROM events WHERE experiment=? AND attempt<? AND "
        "(state='running' OR (state='cooldown' AND outcome IS NOT 'nexus_reviewed')) "
        "ORDER BY seq LIMIT 5", (row["id"], attempt)).fetchall()
    if len(events) != 2 * (attempt - 1):
        raise Denied("Incomplete retry history")
    earliest = origin["recorded"]
    for number in range(1, attempt):
        start, end = events[2*number-2:2*number]
        if (start["state"] != "running" or start["source"] != PERMISSION
                or start["outcome"] is not None or start["digest"] is not None
                or start["attempt"] != number or end["attempt"] != number
                or end["state"] != "cooldown" or end["outcome"] != "unavailable"
                or type(start["recorded"]) is not int or type(end["recorded"]) is not int
                or not earliest <= start["recorded"] <= end["recorded"] < row["deadline"]
                or type(end["source"]) is not str):
            raise Denied("Invalid retry history")
        _verify_return(Research(row["id"], row["owner"], number), end)
        earliest = end["recorded"] + 60
    if not resuming and now < earliest:
        raise Denied("Premature retry")


def require_admission(db, row, attempt, *, resuming=False):
    """Called under the existing write transaction, after dependency checks."""
    latest = db.execute("SELECT * FROM events WHERE experiment=? ORDER BY seq DESC LIMIT 1",
                        (row["id"],)).fetchone()
    if (not latest or latest["recorded"] != row["updated"]
            or any(latest[k] != row[k] for k in ("attempt", "state", "outcome", "source", "digest"))):
        raise Denied("Stale research checkpoint")
    now = int(time.time())
    _retry_history(db, row, attempt, now, resuming=resuming)
    boundary = dict(seq=latest["seq"] + 1, recorded=now, attempt=attempt)
    _reservation(db, row, boundary, resuming=resuming)
    if resuming:
        return
    if core.authorize(PERMISSION) is not True or row["deadline"] - int(time.time()) < MIN_REMAINING:
        raise Denied("Research grant or time unavailable")


def _reservation(db, row, admitted, *, resuming=False):
    """Validate the original budget source and pre-dispatch engineering resumes."""
    invalid = db.execute(
        "SELECT 1 FROM events WHERE experiment=? AND ((state='reserved' AND attempt!=0) "
        "OR (attempt=0 AND (seq>=? OR state NOT IN ('reserved','engineering')))) LIMIT 1",
        (row["id"], admitted["seq"]),
    ).fetchone()
    if invalid:
        raise Denied("Unexpected reservation history")
    events = db.execute(
        "SELECT * FROM events WHERE experiment=? ORDER BY seq LIMIT 170",
        (row["id"],),
    ).fetchall()
    if not events or len(events) >= 170:
        raise Denied("Missing or oversized reservation history")
    origin = events[0]
    verify_origin(row, origin)
    contracts = {}
    previous = origin["recorded"]
    requests = {}
    pending = False
    attempt = 0
    running = False
    for event in events[1:]:
        if event["seq"] >= admitted["seq"]:
            break
        if (type(event["recorded"]) is not int
                or not previous <= event["recorded"] <= admitted["recorded"]):
            raise Denied("Misordered reservation event")
        previous = event["recorded"]
        if event["state"] == "running":
            if running or pending or event["attempt"] != attempt + 1:
                raise Denied("Unexpected earlier dispatch")
            attempt += 1
            running = True
            continue
        if event["attempt"] != attempt:
            raise Denied("Misordered attempt")
        if running:
            if event["state"] != "cooldown" or event["outcome"] != "unavailable":
                raise Denied("Missing prior retry checkpoint")
            running = False
            continue
        if event["state"] == "engineering":
            payload = event["source"]
            if (type(payload) is not str or len(payload) > 20000
                    or _sha(payload) != event["digest"]):
                raise Denied("Invalid engineering event")
            try:
                item = json.loads(payload)
                key, state = item["id"], item["state"]
                prior = requests.get(key)
                if (not re.fullmatch("[0-9a-f]{32}", key)
                        or item["experiment"] != row["id"] or item["hypothesis"] != row["hypothesis"]
                        or item["deadline"] != row["deadline"] or type(item["attempt"]) is not int
                        or item["attempt"] != attempt
                        or item["updated"] != previous or state != event["outcome"]
                        or state not in (*NEXT, "resolved")):
                    raise Denied("Foreign or stale engineering event")
                verify_request(item, contracts, requests)
                if prior is None:
                    if state != "queued" or len(requests) >= 8:
                        raise Denied("Missing engineering request")
                else:
                    retry = state == "retry" and prior in ("scoped", "built", "measured", "verified")
                    if not retry and NEXT.get(prior) != state:
                        raise Denied("Invalid engineering progression")
                if state == "resolved" and not re.fullmatch("[0-9a-f]{64}", item["proof"]):
                    raise Denied("Missing deployment reference")
                requests[key] = state
                pending = True
            except (ValueError, KeyError, TypeError, RecursionError):
                raise Denied("Invalid engineering payload") from None
        elif (event["state"] == ("cooldown" if attempt else "reserved")
              and event["outcome"] == "nexus_reviewed"
              and event["source"] is None and event["digest"] is None
              and pending and all(state == "resolved" for state in requests.values())):
            pending = False
        else:
            raise Denied("Unexpected reservation or unverified resume")
    if resuming and (not requests or any(state != "resolved" for state in requests.values())):
        raise Denied("Incomplete engineering handoff")
    if pending != resuming or running or admitted["attempt"] != attempt + 1:
        raise Denied("Unresolved engineering hold")
    return origin, tuple(contracts)

def review_research_handoff(book: Experiments, operation: Research,
                            expected_digest: str) -> ReviewedResearchHandoff:
    """Read verification only; the result cannot dispatch or spend."""
    if type(book) is not Experiments:
        raise ValueError("Expected the existing experiments journal")
    _validate(operation)
    if type(expected_digest) is not str or not re.fullmatch(r"[a-f0-9]{64}", expected_digest):
        raise ValueError("Expected a research evidence digest")
    with book._db() as db:
        row = book._owned(db, operation.experiment, operation.worker)
        if (row["attempt"] != operation.attempt or row["state"] != "completed"
                or row["outcome"] != "completed" or row["digest"] != expected_digest):
            raise Denied("Stale or non-completed research handoff")
        events = db.execute(
            "SELECT * FROM events WHERE experiment=? AND attempt=? ORDER BY seq LIMIT 3",
            (operation.experiment, operation.attempt),
        ).fetchall()
        if len(events) != 2:
            raise Denied("Missing exact research dispatch and return")
        admitted, returned = events
        if type(admitted["recorded"]) is not int or type(row["max_attempts"]) is not int:
            raise Denied("Malformed admission")
        _retry_history(db, row, operation.attempt, admitted["recorded"])
        origin, request_ids = _reservation(db, row, admitted)
        if (origin["seq"] >= admitted["seq"] or admitted["outcome"] is not None
                or type(admitted["recorded"]) is not int or type(returned["recorded"]) is not int
                or origin["recorded"] > admitted["recorded"]
                or admitted["state"] != "running" or admitted["source"] != PERMISSION
                or admitted["digest"] is not None
                or not admitted["recorded"] <= returned["recorded"] < row["deadline"]
                or returned["recorded"] != row["updated"]
                or returned["recorded"] > int(time.time())
                or any(returned[key] != row[key] for key in
                       ("state", "source", "outcome", "digest"))):
            raise Denied("Research handoff evidence disagrees with the journal")
        _verify_return(operation, returned)
        return ReviewedResearchHandoff(operation.experiment, operation.worker,
                                      operation.attempt, expected_digest, row["deadline"],
                                      returned["recorded"], origin["digest"], request_ids,
                                      row["seconds"], row["max_attempts"], PERMISSION)

def execute_reviewed(book, operation):
    """Return a completed observation to the supervisor only after journal verification."""
    from .research_operation import execute
    row = execute(book, operation)
    if row["state"] != "completed":
        return row
    reviewed = review_research_handoff(book, operation, row["digest"])
    return dict(row, handoff=asdict(reviewed))
