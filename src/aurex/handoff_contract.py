"""Immutable reservation and engineering references. No execution authority."""
import hashlib
import json
from .core import Denied


def reservation_id(row, created):
    fields = ("id", "hypothesis", "owner", "criterion", "max_attempts", "seconds", "deadline")
    data = ["aurex.reservation.v1", created, *(row[k] for k in fields)]
    return hashlib.sha256(json.dumps(data, separators=(",", ":")).encode()).hexdigest()


def verify_origin(row, origin):
    if (not origin or origin["state"] != "reserved" or origin["attempt"] != 0
            or origin["source"] is not None or origin["outcome"] is not None
            or type(origin["recorded"]) is not int or origin["recorded"] < 0
            or type(row["max_attempts"]) is not int or not 1 <= row["max_attempts"] <= 3
            or type(row["seconds"]) is not int or not 1 <= row["seconds"] <= 3600
            or type(row["deadline"]) is not int
            or origin["recorded"] + row["seconds"] != row["deadline"]
            or origin["digest"] != reservation_id(row, origin["recorded"])):
        raise Denied("Unbound or inconsistent original reservation")


def verify_request(item, contracts, states):
    """A prerequisite must already exist. Only a resolved predecessor can support progress."""
    key = item["id"]
    deps = item["dependencies"]
    if (type(deps) is not list or len(deps) > 7 or deps != sorted(set(deps))
            or any(d == key or d not in contracts for d in deps)
            or (item["state"] != "queued" and any(states[d] != "resolved" for d in deps))):
        raise Denied("Missing, cyclic or unresolved prerequisite")
    fields = ("experiment", "hypothesis", "attempt", "deadline", "created", "capability",
              "operation", "priority", "criteria", "requirements", "evidence",
              "dependencies", "resume_requires")
    contract = json.dumps([item[k] for k in fields], separators=(",", ":"), allow_nan=False)
    if contracts.setdefault(key, contract) != contract:
        raise Denied("Engineering contract changed during handoff")
