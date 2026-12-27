"""Review a returned read-only handoff against AUREX's existing journal."""
from dataclasses import dataclass
import json
import re
import time

from .core import Denied
from .engineering import NEXT, _sha
from .experiments import Experiments
from .research_operation import PERMISSION, Research, _validate, _verify_return


@dataclass(frozen=True, slots=True)
class ReviewedResearchHandoff:
    experiment_id: str
    worker: str
    attempt: int
    evidence_sha256: str
    original_deadline: int
    recorded_at: int



def _reservation(db, row, admitted):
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
    if (origin["state"] != "reserved" or origin["attempt"] != 0
            or any(origin[k] is not None for k in ("outcome", "source", "digest"))
            or type(origin["recorded"]) is not int or origin["recorded"] < 0):
        raise Denied("Invalid original reservation")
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
    if pending or running or admitted["attempt"] != attempt + 1:
        raise Denied("Unresolved engineering hold")
    return origin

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
        origin = _reservation(db, row, admitted)
        if (origin["attempt"] != 0 or type(origin["recorded"]) is not int
                or type(row["seconds"]) is not int or not 1 <= row["seconds"] <= 3600
                or type(row["deadline"]) is not int
                or origin["recorded"] + row["seconds"] != row["deadline"]
                or not operation.attempt <= row["max_attempts"] <= 3):
            raise Denied("Reservation and budget disagree")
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
                                      returned["recorded"])
