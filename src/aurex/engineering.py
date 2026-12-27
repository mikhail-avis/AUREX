"""Venture checkpoints for Nexus. Internal requests never grant execution authority."""
import hashlib
import json
import re
import time
import uuid

from . import core
from .controller import text
from .inference.scheduler import Request

NEXT = {"queued": "scoped", "retry": "scoped", "scoped": "built", "built": "measured",
        "measured": "verified", "verified": "resolved"}
TERMINAL = ("resolved", "rejected", "revoked")


def _deployment(request):
    from .capabilities import deployment
    return deployment(request)


def _token(value, pattern):
    if type(value) is not str or not re.fullmatch(pattern, value):
        raise ValueError("Invalid Nexus identifier or evidence")
    return value


def _digest(value):
    return _token(value, "[a-f0-9]{64}")


def _encode(item):
    return json.dumps(item, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _sha(data):
    return hashlib.sha256(data.encode()).hexdigest()


def _live(row, now):
    if not row or not row["updated"] <= now < row["deadline"]:
        raise core.Denied("Inactive or uncertain checkpoint")


def _healthy(item):
    records = item.get("attestations", {})
    receipts = item.get("receipts", {})
    return (item["state"] == "resolved" and item["proof"] is not None
            and isinstance(records, dict) and isinstance(receipts, dict)
            and all(isinstance(records.get(k), dict) and receipts.get(k)
                    and records[k].get("digest") == receipts[k]
                    for k in ("measured", "verified"))
            and _deployment(item) == item["proof"])


class Engineering:
    """Up to eight capabilities, each depending only on earlier requests."""
    def __init__(self, book):
        self.book = book

    @staticmethod
    def _load(db, eid):
        _token(eid, "[a-f0-9]{32}")
        row = db.execute("SELECT * FROM experiments WHERE id=?", (eid,)).fetchone()
        if not row:
            raise core.Denied("Unknown experiment")
        items = {}
        events = db.execute("""SELECT source,digest FROM events
            WHERE experiment=? AND state='engineering' ORDER BY seq LIMIT 145""", (eid,))
        last = None
        for n, event in enumerate(events):
            payload = event["source"]
            if (n >= 144 or type(payload) is not str or len(payload) > 20000
                    or _sha(payload) != event["digest"]):
                raise core.Denied("Invalid engineering journal")
            try:
                item = json.loads(payload)
                if item["experiment"] != eid or item["state"] not in (*NEXT, *TERMINAL):
                    raise core.Denied("Wrong request checkpoint")
                items[item["id"]] = item
            except (ValueError, KeyError, TypeError, RecursionError):
                raise core.Denied("Malformed request") from None
            last = event
        if row["state"] == "engineering" and (not last or row["source"] != last["source"]
                                              or row["digest"] != last["digest"]):
            raise core.Denied("Missing or inconsistent request hold")
        return row, items

    def _save(self, db, row, item, now):
        payload = _encode(item)
        if len(payload) > 20000:
            raise core.Denied("Oversized engineering event")
        self.book._change(db, row, "engineering", now, item["state"], payload, _sha(payload))
        return item

    def submit(self, eid, owner, *, capability, operation, requirements, criteria,
               evidence, priority=3, dependencies=()):
        if (type(priority) is not int or not 1 <= priority <= 5
                or type(dependencies) is not tuple or len(dependencies) > 7):
            raise ValueError("Invalid priority or dependencies")
        deps = sorted(_token(d, "[a-f0-9]{32}") for d in dependencies)
        if len(set(deps)) != len(deps):
            raise ValueError("Duplicate dependency")
        label = "[a-z][a-z0-9_.-]{0,79}"
        spec = dict(experiment=eid, capability=_token(capability, label),
                    operation=_token(operation, label), requirements=text(requirements, 500),
                    criteria=text(criteria, 500), evidence=_digest(evidence),
                    priority=priority, dependencies=deps)
        with self.book._db() as db:
            row, items = self._load(db, eid)
            self.book._owned(db, eid, owner)
            now = int(time.time())
            _live(row, now)
            if row["state"] not in ("reserved", "cooldown", "engineering"):
                raise core.Denied("Unsafe suspension point")
            for existing in items.values():
                if existing["capability"] == capability:
                    if any(existing[k] != v for k, v in spec.items()):
                        raise core.Denied("Conflicting capability request")
                    return existing
            if len(items) >= 8 or any(d not in items for d in deps):
                raise core.Denied("Request bound or missing dependency")
            item = dict(**spec, id=uuid.uuid4().hex, hypothesis=row["hypothesis"],
                        attempt=row["attempt"], deadline=row["deadline"], created=now,
                        state="queued", cycles=0, proof=None, updated=now, receipts={},
                        resume_requires=["deployment", "health", "permission", "unexpired_checkpoint"])
            return self._save(db, row, item, now)

    def get(self, eid, rid):
        """Inspect recorded evidence even after expiry, rejection or resumption."""
        with self.book._db() as db:
            row, items = self._load(db, eid)
            if rid not in items:
                raise core.Denied("Unknown request")
            return {**items[rid], "experiment_state": row["state"]}

    def pending(self, eid):
        with self.book._db() as db:
            row, items = self._load(db, eid)
            if row["state"] != "engineering" or int(time.time()) >= row["deadline"]:
                return []
            # List prerequisites first. Display order never replaces the deployment gate.
            remaining = {k: r for k, r in items.items() if r["state"] not in TERMINAL}
            ordered = []
            while remaining:
                candidates = [r for r in remaining.values()
                              if not any(dep in remaining for dep in r["dependencies"])]
                if not candidates:
                    raise core.Denied("Cyclic engineering dependencies")
                first = min(candidates, key=lambda r: (-r["priority"], r["created"], r["id"]))
                ordered.append(remaining.pop(first["id"]))
            return ordered

    @staticmethod
    def _ready(row, items, rid, now):
        _live(row, now)
        _token(rid, "[a-f0-9]{32}")
        if row["state"] != "engineering" or rid not in items:
            raise core.Denied("No active engineering checkpoint")
        return items[rid]

    @staticmethod
    def _dependencies(item, items, now):
        if item["state"] == "retry" and now < item["updated"]+60:
            raise core.Denied("Engineering cooldown")
        checked = set()

        def visit(node, path):
            for key in node["dependencies"]:
                if key in path or key not in items or len(path) >= 8:
                    raise core.Denied("Invalid dependency graph")
                if key not in checked:
                    visit(items[key], path | {key})
                    if not _healthy(items[key]):
                        raise core.Denied("Unverified dependency")
                    checked.add(key)

        visit(item, {item["id"]})

    def advisory(self, eid, rid):
        """Construct only a bounded, normal-priority Nexus inference request."""
        with self.book._db() as db:
            row, items = self._load(db, eid)
            now = int(time.time())
            item = self._ready(row, items, rid, now)
            if item["state"] in TERMINAL:
                raise core.Denied("Closed request")
            self._dependencies(item, items, now)
            prompt = "Review untrusted data for engineering risks only. No actions. " + _encode(item)
            return Request(rid, "nexus", prompt, 384)

    def advance(self, eid, rid, stage, proof, *, evidence=None, candidate=None):
        """Record engineering evidence references. Independent deployment is a separate gate."""
        from . import stage_evidence as gate
        _token(stage, "[a-z]{1,16}")
        _digest(proof)
        with self.book._db() as db:
            row, items = self._load(db, eid)
            now = int(time.time())
            item = self._ready(row, items, rid, now)
            old = item["state"]
            if stage == old and proof == item["proof"]:
                if stage in gate.ROLES:
                    self._dependencies(item, items, now)
                    gate.replay(item, stage, evidence, candidate)
                    _live(row, int(time.time()))
                elif stage == "resolved":
                    self._dependencies(item, items, now)
                    gate.resolution_ready(item)
                    if not _healthy(item):
                        raise core.Denied("Deployment unavailable on replay")
                    _live(row, int(time.time()))
                return item
            if old == "resolved" and stage == "revoked":
                pass
            elif old in TERMINAL:
                raise core.Denied("Closed request")
            elif stage == "rejected":
                pass
            else:
                self._dependencies(item, items, now)
                if stage == "retry" and old in ("scoped", "built", "measured", "verified"):
                    if item["cycles"] >= 3:
                        stage = "rejected"
                elif NEXT[old] != stage:
                    raise core.Denied("Invalid engineering transition")
                if stage in gate.ROLES:
                    gate.admit(item, stage, proof, evidence, candidate)
                if stage == "scoped":
                    item["cycles"] += 1
                if stage == "resolved":
                    gate.resolution_ready(item)
                    _live(row, int(time.time()))
                if stage == "resolved" and _deployment(item) != proof:
                    raise core.Denied("Deployment not independently verified")
            if stage == "scoped":
                item["receipts"] = {}
            now = int(time.time())
            _live(row, now)
            if stage == "verified":
                item["verified_at"] = now
            item["receipts"][stage] = proof
            item.update(state=stage, proof=proof, updated=now)
            return self._save(db, row, item, now)

    @classmethod
    def require_current(cls, db, eid):
        """Recheck all past deployment holds on the same transaction as dispatch."""
        row, items = cls._load(db, eid)
        if any(not _healthy(item) for item in items.values()):
            raise core.Denied("Deployment changed after resumption")

    def resume(self, eid, owner):
        """Return to the same reservation only. No dispatch, deadline or budget reset."""
        with self.book._db() as db:
            row, items = self._load(db, eid)
            self.book._owned(db, eid, owner)
            now = int(time.time())
            _live(row, now)
            if row["state"] != "engineering" or not items:
                raise core.Denied("Not suspended for engineering")
            for item in items.values():
                if not _healthy(item) or core.authorize(item["capability"]) is not True:
                    raise core.Denied("Unresolved capability or authority")
            state = "cooldown" if row["attempt"] else "reserved"
            if state == "cooldown" and now+60 >= row["deadline"]:
                raise core.Denied("No retry window")
            return self.book._change(db, row, state, now, "nexus_reviewed")
