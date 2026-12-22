"""Bounded, work-conserving weighted scheduling using measured service time."""
from collections import deque
from dataclasses import dataclass
import re
import sqlite3
import json
from pathlib import Path
from contextlib import contextmanager
from dataclasses import asdict
import threading
import time

class QueueRejected(ValueError): pass
SWARMS=("nexus","venture")
WEIGHTS={"nexus":35,"venture":65}

@dataclass(frozen=True)
class Request:
    ident:str
    swarm:str
    prompt:str
    output:int
    critical:bool=False
    def __post_init__(self):
        if (type(self.ident) is not str or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",self.ident)
                or self.swarm not in SWARMS or type(self.prompt) is not str
                or not self.prompt or len(self.prompt.encode("utf-8"))>262144
                or type(self.output) is not int or not 1<=self.output<=2048
                or type(self.critical) is not bool or self.critical and self.swarm!="nexus"):
            raise QueueRejected("Invalid bounded inference request")

class Scheduler:
    def __init__(self,capacity=64,*,state_path=None):
        if type(capacity) is not int or not 1<=capacity<=256:
            raise QueueRejected("Invalid queue capacity")
        self.capacity=capacity
        self.lock=threading.RLock()
        self.queues={s:deque() for s in SWARMS}
        self.active=None
        self.debt={s:0 for s in SWARMS}
        self.contended=False
        self.critical_streak=0
        self.nexus_critical_streak=0
        self.data={s:dict(completed=0,rejected=0,service_ns=0,input_tokens=0,output_tokens=0,queue_wait_ns=0) for s in SWARMS}

        self.state_path=Path(state_path) if state_path is not None else None
        self.finished=set()
        self.claim_owned=False
        if self.state_path is not None:
            with self._transaction(initialize=True):
                pass

    def _snapshot(self):
        return json.dumps(dict(capacity=self.capacity,
            queues={s:[[asdict(r),t] for r,t in q] for s,q in self.queues.items()},
            active=[asdict(self.active[0]),*self.active[1:]] if self.active else None,
            debt=self.debt,contended=self.contended,critical_streak=self.critical_streak,
            nexus_critical_streak=self.nexus_critical_streak,data=self.data,
            finished=sorted(self.finished)),separators=(",",":"))

    def _restore(self,raw):
        v=json.loads(raw)
        if v["capacity"]!=self.capacity:
            raise QueueRejected("Persistent capacity mismatch")
        self.queues={s:deque((Request(**r),t) for r,t in v["queues"][s]) for s in SWARMS}
        a=v["active"]
        self.active=(Request(**a[0]),a[1],a[2]) if a else None
        self.debt=v["debt"]
        self.contended=v["contended"]
        self.critical_streak=v["critical_streak"]
        self.nexus_critical_streak=v["nexus_critical_streak"]
        data=v["data"]
        fields={"completed","rejected","service_ns","input_tokens","output_tokens","queue_wait_ns"}
        if type(data) is not dict or set(data)!=set(SWARMS) or any(type(d) is not dict or set(d)!=fields or any(type(n) is not int or n<0 for n in d.values()) for d in data.values()):
            raise QueueRejected("Invalid persistent accounting")
        self.data=data
        self.finished=set(v["finished"])

    @contextmanager
    def _transaction(self,initialize=False):
        # Isolated candidate store only; no operational migration or broker adoption.
        with self.lock:
            if self.state_path is None:
                yield
                return
            db=sqlite3.connect(self.state_path,timeout=5)
            owned=self.claim_owned
            try:
                db.execute("PRAGMA trusted_schema=OFF")
                db.execute("PRAGMA synchronous=FULL")
                db.execute("BEGIN IMMEDIATE")
                tables=db.execute("SELECT name,type FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchall()
                if not tables and initialize:
                    db.execute("CREATE TABLE scheduler_fixture_v1 (id INTEGER PRIMARY KEY CHECK(id=1), payload TEXT NOT NULL)")
                    db.execute("INSERT INTO scheduler_fixture_v1 VALUES (1,?)",(self._snapshot(),))
                elif tables!=[("scheduler_fixture_v1","table")]:
                    raise QueueRejected("Unknown scheduler store")
                if db.execute("PRAGMA table_info(scheduler_fixture_v1)").fetchall()!=[(0,"id","INTEGER",0,None,1),(1,"payload","TEXT",1,None,0)]:
                    raise QueueRejected("Unknown scheduler schema")
                rows=db.execute("SELECT id,payload FROM scheduler_fixture_v1").fetchall()
                if len(rows)!=1 or rows[0][0]!=1:
                    raise QueueRejected("Invalid scheduler state")
                self._restore(rows[0][1])
                yield
                db.execute("UPDATE scheduler_fixture_v1 SET payload=? WHERE id=1",(self._snapshot(),))
                db.commit()
            except BaseException:
                self.claim_owned=owned
                db.rollback()
                raise
            finally:
                db.close()

    def put(self,request):
        if type(request) is not Request: raise QueueRejected("Request required")
        with self._transaction():
            pending=[r.ident for q in self.queues.values() for r,_ in q]
            if self.active: pending.append(self.active[0].ident)
            if len(pending)>=self.capacity or request.ident in pending or request.ident in self.finished:
                raise QueueRejected("Queue full or duplicate request")
            self.queues[request.swarm].append((request,time.monotonic_ns()))

    def take(self):
        with self._transaction():
            if self.active: raise QueueRejected("Inference already active")
            available=[s for s in SWARMS if self.queues[s]]
            if not available: return None
            both=len(available)==2
            if not both or not self.contended:
                self.debt={s:0 for s in SWARMS}
            self.contended=both
            critical=next((i for i,(r,_) in enumerate(self.queues["nexus"]) if r.critical),None)
            normal=next((i for i,(r,_) in enumerate(self.queues["nexus"]) if not r.critical),None)
            if both and self.critical_streak>=2:
                swarm="venture";index=0
            elif normal is not None and self.nexus_critical_streak>=2:
                swarm="nexus";index=normal
            elif critical is not None and (not both or self.critical_streak<2):
                swarm="nexus";index=critical
            elif both:
                swarm=min(available,key=lambda s:self.debt[s]*(100-WEIGHTS[s]));index=0
            else:
                swarm=available[0];index=0
            request,queued=self.queues[swarm][index]
            del self.queues[swarm][index]
            self.critical_streak=(self.critical_streak+1 if both and request.critical else 0)
            if request.swarm=="nexus":
                self.nexus_critical_streak=self.nexus_critical_streak+1 if request.critical else 0
            self.active=(request,max(0,time.monotonic_ns()-queued),both)
            self.claim_owned=True
            return request

    def complete(self,request,service_ns,input_tokens,output_tokens,*,success=True):
        with self._transaction():
            if not self.active or self.active[0]!=request or not self.claim_owned:
                raise QueueRejected("Completion does not match active request")
            if any(type(v) is not int or v<0 for v in (service_ns,input_tokens,output_tokens)):
                raise QueueRejected("Invalid measured usage")
            _,wait,both=self.active
            s=request.swarm
            if both: self.debt[s]+=max(1,service_ns)
            d=self.data[s]
            d["completed" if success else "rejected"]+=1
            d["service_ns"]+=service_ns
            d["input_tokens"]+=input_tokens
            d["output_tokens"]+=output_tokens
            d["queue_wait_ns"]+=wait
            if self.state_path is not None:
                self.finished.add(request.ident)
            self.active=None
            self.claim_owned=False

    def metrics(self):
        with self._transaction():
            return {s:{**self.data[s],"queued":len(self.queues[s]),"weight":WEIGHTS[s]} for s in SWARMS}
