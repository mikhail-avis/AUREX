"""Persistent fail-closed journal; no automatic replay or foreign termination."""
from contextlib import closing
from pathlib import Path
import sqlite3
from ..core import check_state_path

class Quarantined(RuntimeError): pass

class Journal:
    def __init__(self,path):
        self.path=Path(path).absolute()
        check_state_path(self.path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        check_state_path(self.path)
        try:
            with self.path.open("xb"): pass
            new=True
        except FileExistsError:
            new=False
        with closing(self._connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if new and not tables:
                db.execute("CREATE TABLE aurex_broker_state(id INTEGER PRIMARY KEY CHECK(id=1),identity TEXT NOT NULL,phase TEXT NOT NULL,request_id TEXT,session TEXT,reason TEXT)")
                db.execute("INSERT INTO aurex_broker_state VALUES(1,'aurex-broker-v1','ready',NULL,NULL,NULL)")
            elif tables!={"aurex_broker_state"}:
                raise Quarantined("Foreign broker journal")
            self._state(db)

    def _connect(self):
        check_state_path(self.path)
        db=sqlite3.connect(self.path,timeout=5)
        db.row_factory=sqlite3.Row
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA synchronous=FULL")
        return db

    @staticmethod
    def _state(db):
        row=db.execute("SELECT * FROM aurex_broker_state WHERE id=1").fetchone()
        if not row or row["identity"]!="aurex-broker-v1" or row["phase"] not in ("ready","inflight","quarantined","terminated"):
            raise Quarantined("Invalid broker journal")
        return dict(row)

    def state(self):
        with closing(self._connect()) as db: return self._state(db)

    def begin(self,request,session):
        if not request or not session: raise Quarantined("Missing request identity")
        with closing(self._connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            if self._state(db)["phase"]!="ready":
                raise Quarantined("Unresolved native request")
            db.execute("UPDATE aurex_broker_state SET phase='inflight',request_id=?,session=?,reason=NULL WHERE id=1",(request,session))

    def finish(self,request,session):
        with closing(self._connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            r=self._state(db)
            if (r["phase"],r["request_id"],r["session"])!=("inflight",request,session):
                raise Quarantined("Journal completion mismatch")
            db.execute("UPDATE aurex_broker_state SET phase='ready',request_id=NULL,session=NULL,reason=NULL WHERE id=1")

    def quarantine(self,reason):
        with closing(self._connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            if self._state(db)["phase"] not in ("inflight","quarantined"):
                raise Quarantined("No owned request to quarantine")
            db.execute("UPDATE aurex_broker_state SET phase='quarantined',reason=? WHERE id=1",(str(reason)[:120],))

    def recover(self,session,proof):
        # Proof must be supplied by the owning broker, not an agent or remote user.
        with closing(self._connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            r=self._state(db)
            if r["phase"] not in ("inflight","quarantined") or r["session"]!=session:
                raise Quarantined("Recovery session mismatch")
            if proof() is not True: raise Quarantined("Verified idle recovery required")
            db.execute("UPDATE aurex_broker_state SET phase='ready',request_id=NULL,session=NULL,reason=NULL WHERE id=1")

    def record_termination(self,session):
        """Called only after the broker verifies its owned process has exited."""
        with closing(self._connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            r=self._state(db)
            if r["phase"] not in ("inflight","quarantined") or r["session"]!=session:
                raise Quarantined("Termination session mismatch")
            db.execute("UPDATE aurex_broker_state SET phase='terminated',reason='verified_owned_termination' WHERE id=1")

    def begin_calibration(self,request,session):
        """A fresh session may qualify only after verified owned termination."""
        if not request or not session: raise Quarantined("Missing calibration identity")
        with closing(self._connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            r=self._state(db)
            if r["phase"]!="ready" and not (
                r["phase"]=="terminated" and r["session"]!=session
            ):
                raise Quarantined("Previous native failure unresolved")
            db.execute("UPDATE aurex_broker_state SET phase='inflight',request_id=?,session=?,reason=NULL WHERE id=1",(request,session))
