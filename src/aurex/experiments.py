"""One durable Venture primary per AUREX state root. No execution grants."""
from contextlib import closing, contextmanager
import re
import sqlite3
import time
import uuid

from .controller import MAX_ROWS, text
from .core import Denied, check_state_path

APP = 0x41555245
END = ("expired", "completed", "failed", "cancelled", "rejected")
OUTCOMES = {"completed": "completed", "unavailable": "cooldown",
            "permanent": "failed", "uncertain": "quarantined"}
DDL = (
    """CREATE TABLE experiments (
    id TEXT PRIMARY KEY, hypothesis TEXT UNIQUE NOT NULL, owner TEXT NOT NULL,
    criterion TEXT NOT NULL, max_attempts INTEGER NOT NULL, seconds INTEGER NOT NULL,
    deadline INTEGER NOT NULL, slot INTEGER UNIQUE CHECK(slot=1 OR slot IS NULL),
    state TEXT NOT NULL, attempt INTEGER NOT NULL, updated INTEGER NOT NULL,
    outcome TEXT, source TEXT, digest TEXT,
    CHECK((slot IS NULL) = (state IN ('expired','completed','failed','cancelled','rejected'))))""",
    """CREATE TABLE events (
    seq INTEGER PRIMARY KEY, experiment TEXT NOT NULL REFERENCES experiments(id),
    state TEXT NOT NULL, attempt INTEGER NOT NULL, recorded INTEGER NOT NULL,
    outcome TEXT, source TEXT, digest TEXT)""",
    "CREATE TRIGGER no_edit BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT,'immutable'); END",
    "CREATE TRIGGER no_delete BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT,'immutable'); END",
)


def _label(value):
    if type(value) is not str or not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", value):
        raise ValueError("Invalid actor or source")
    return value


def _view(row):
    return {**dict(row), "executable": False, "actual_profit_cents": None}


class Experiments:
    """Internal ledger. Owner is a worker identifier, never a permission credential."""
    def __init__(self, registry):
        self.registry = registry
        self.path = registry.path.with_name("experiments.sqlite")
        check_state_path(self.path)
        try:
            with self.path.open("xb"):
                pass
        except FileExistsError:
            new = False
        else:
            new = True
        with self._db(new):
            pass

    @contextmanager
    def _db(self, new=False):
        check_state_path(self.path)
        if not self.path.is_file() or (not new and not self.path.stat().st_size):
            raise Denied("Missing or unowned experiment ledger")
        try:
            with closing(sqlite3.connect(self.path.as_uri()+"?mode=rw", uri=True, timeout=10)) as db:
                db.row_factory = sqlite3.Row
                db.execute("PRAGMA trusted_schema=OFF")
                db.execute("PRAGMA foreign_keys=ON")
                db.execute("PRAGMA recursive_triggers=ON")
                db.execute("BEGIN IMMEDIATE")
                app = db.execute("PRAGMA application_id").fetchone()[0]
                if new:
                    if app or db.execute("SELECT 1 FROM sqlite_master").fetchone():
                        raise Denied("Foreign ledger")
                    db.execute(f"PRAGMA application_id={APP}")
                    for sql in DDL:
                        db.execute(sql)
                elif app != APP:
                    raise Denied("Wrong ledger identity")
                schema = db.execute("SELECT sql FROM sqlite_master WHERE sql IS NOT NULL")
                if sorted(r[0] for r in schema) != sorted(DDL):
                    raise Denied("Unexpected experiment schema")
                yield db
                db.commit()
        except sqlite3.DatabaseError:
            raise Denied("Experiment transaction refused") from None

    @staticmethod
    def _append(db, eid):
        db.execute("""INSERT INTO events(experiment,state,attempt,recorded,outcome,source,digest)
                    SELECT id,state,attempt,updated,outcome,source,digest FROM experiments
                    WHERE id=?""", (eid,))

    def _change(self, db, row, state, now, outcome=None, source=None, digest=None):
        if now < row["updated"]:
            raise Denied("Clock moved backwards")
        attempt = row["attempt"] + int(state == "running")
        db.execute("""UPDATE experiments SET state=?,slot=?,attempt=?,updated=?,
                   outcome=?,source=?,digest=? WHERE id=?""",
                   (state, None if state in END else 1, attempt, now,
                    outcome, source, digest, row["id"]))
        self._append(db, row["id"])
        return _view(db.execute("SELECT * FROM experiments WHERE id=?", (row["id"],)).fetchone())

    @staticmethod
    def _owned(db, eid, owner):
        row = db.execute("SELECT * FROM experiments WHERE id=? AND owner=?",
                         (eid, _label(owner))).fetchone()
        if not row:
            raise Denied("Unknown reservation or worker")
        return row

    def next_candidate(self):
        ranked = self.registry.ranked(limit=MAX_ROWS)
        with self._db() as db:
            if db.execute("SELECT 1 FROM experiments WHERE slot=1").fetchone():
                return None
            used = {r[0] for r in db.execute("SELECT hypothesis FROM experiments")}
            return next((r for r in ranked if r["id"] not in used), None)

    def reserve(self, hypothesis, owner, criterion, *, attempts=2, seconds=900):
        if (type(attempts) is not int or not 1 <= attempts <= 3 or
                type(seconds) is not int or not 1 <= seconds <= 3600):
            raise ValueError("Invalid experiment limits")
        spec = (_label(owner), text(criterion, 300), attempts, seconds)
        if type(hypothesis) is not str or not any(r["id"] == hypothesis for r in self.registry.ranked(limit=MAX_ROWS)):
            raise Denied("Unknown hypothesis")
        with self._db() as db:
            row = db.execute("SELECT * FROM experiments WHERE hypothesis=?", (hypothesis,)).fetchone()
            if row:
                if (row["owner"], row["criterion"], row["max_attempts"], row["seconds"]) != spec:
                    raise Denied("Conflicting reservation")
                return _view(row)
            now = int(time.time())
            eid = uuid.uuid4().hex
            db.execute("""INSERT INTO experiments VALUES(?,?,?,?,?,?,?,1,'reserved',0,?,NULL,NULL,NULL)""",
                       (eid, hypothesis, *spec, now+seconds, now))
            from .handoff_contract import reservation_id
            identity = reservation_id(self._owned(db, eid, owner), now)
            db.execute("UPDATE experiments SET digest=? WHERE id=?", (identity, eid))
            self._append(db, eid)
            return _view(self._owned(db, eid, owner))

    def start(self, eid, owner):
        return self._start(eid, owner)

    @staticmethod
    def _check_recovery(db, row):
        query = "SELECT * FROM events WHERE experiment=? ORDER BY seq"
        first = db.execute(query+" LIMIT 1", (row["id"],)).fetchone()
        last = db.execute(query+" DESC LIMIT 1", (row["id"],)).fetchone()
        if (first is None or last is None or first["state"] != "reserved" or first["attempt"] != 0
                or type(row["seconds"]) is not int or not 1 <= row["seconds"] <= 3600
                or type(first["recorded"]) is not int or first["recorded"]+row["seconds"] != row["deadline"]
                or row["updated"] != last["recorded"]
                or any(row[k] != last[k] for k in ("state", "attempt", "outcome", "source", "digest"))):
            raise Denied("Experiment snapshot disagrees with recovery history")

    def _start(self, eid, owner, research_attempt=None):
        with self._db() as db:
            row = self._owned(db, eid, owner)
            self._check_recovery(db, row)
            now = int(time.time())
            if (row["state"] not in ("reserved", "cooldown") or now >= row["deadline"]
                    or row["attempt"] >= row["max_attempts"]
                    or (row["state"] == "cooldown" and now < row["updated"]+60)):
                raise Denied("Attempt unavailable")
            if research_attempt is not None and research_attempt != row["attempt"]+1:
                raise Denied("Stale research admission")
            if db.execute("SELECT 1 FROM events WHERE experiment=? AND state='engineering' LIMIT 1",
                          (eid,)).fetchone():
                from .engineering import Engineering
                Engineering.require_current(db, eid)
                now = int(time.time())
                if now >= row["deadline"]:
                    raise Denied("Experiment expired during verification")
            if research_attempt is not None:
                from .handoff_review import require_admission
                require_admission(db, row, research_attempt)
                now = int(time.time())
            source = "research.github_bounties" if research_attempt is not None else None
            return self._change(db, row, "running", now, source=source)

    def finish(self, eid, owner, attempt, outcome, source, digest):
        return self._finish(eid, owner, attempt, outcome, source, digest)

    def _finish(self, eid, owner, attempt, outcome, source, digest, *, research=False):
        _label(source)
        if (type(attempt) is not int or attempt < 1 or type(outcome) is not str
                or outcome not in OUTCOMES or type(digest) is not str
                or not re.fullmatch("[0-9a-f]{64}", digest)):
            raise ValueError("Invalid outcome receipt")
        with self._db() as db:
            row = self._owned(db, eid, owner)
            self._check_recovery(db, row)
            if attempt != row["attempt"]:
                raise Denied("Stale attempt")
            if row["state"] == "running" and research != (row["source"] == "research.github_bounties"):
                raise Denied("Wrong operation for reservation")
            if (research and row["state"] == "quarantined" and row["digest"] is None
                    and row["source"] == "research.github_bounties"):
                # A cancel or recovery overtook the scanner. Persist its result but hold the slot.
                return self._change(db, row, "quarantined", int(time.time()), outcome, source, digest)
            if row["state"] != "running":
                if (row["outcome"], row["source"], row["digest"]) == (outcome, source, digest):
                    return _view(row)
                raise Denied("No matching running attempt")
            now = int(time.time())
            state = OUTCOMES[outcome]
            if now >= row["deadline"]:
                state = "quarantined"
            elif state == "cooldown" and (attempt >= row["max_attempts"] or now+60 >= row["deadline"]):
                state = "failed"
            return self._change(db, row, state, now, outcome, source, digest)

    def cancel(self, eid, owner, *, reject=False):
        if type(reject) is not bool:
            raise ValueError("Invalid rejection flag")
        with self._db() as db:
            row = self._owned(db, eid, owner)
            state = "rejected" if reject else "cancelled"
            if row["state"] == state:
                return _view(row)
            if row["state"] == "running":
                return self._change(db, row, "quarantined", int(time.time()),
                                    "cancel_requested", row["source"])
            elif row["state"] not in ("reserved", "cooldown", "engineering"):
                raise Denied("Cannot cancel")
            return self._change(db, row, state, int(time.time()))

    def recover(self):
        with self._db() as db:
            row = db.execute("SELECT * FROM experiments WHERE slot=1").fetchone()
            if not row:
                return None
            self._check_recovery(db, row)
            now = int(time.time())
            if now < row["updated"]:
                raise Denied("Clock moved backwards")
            if row["state"] == "quarantined" or now < row["deadline"]:
                return _view(row)
            state = "expired" if row["state"] in ("reserved", "cooldown", "engineering") else "quarantined"
            if state == "quarantined":
                return self._change(db, row, state, now, "deadline", row["source"])
            return self._change(db, row, state, now)

    def history(self, eid):
        with self._db() as db:
            return [dict(r) for r in db.execute(
                "SELECT * FROM events WHERE experiment=? ORDER BY seq", (eid,))]
