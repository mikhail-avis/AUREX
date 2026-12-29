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
        try:
            prompt_bytes = len(self.prompt.encode("utf-8")) if type(self.prompt) is str else 0
        except UnicodeEncodeError as exc:
            raise QueueRejected("Invalid bounded inference request") from exc
        if (type(self.ident) is not str or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",self.ident)
                or self.swarm not in SWARMS or type(self.prompt) is not str
                or not self.prompt or prompt_bytes>262144
                or type(self.output) is not int or not 1<=self.output<=2048
                or type(self.critical) is not bool or self.critical and self.swarm!="nexus"):
            raise QueueRejected("Invalid bounded inference request")

class Scheduler:
    def __init__(self,capacity=64,*,state_path=None,history_limit=10000,payload_limit=16*1024*1024):
        if type(capacity) is not int or not 1<=capacity<=256:
            raise QueueRejected("Invalid queue capacity")
        if type(history_limit) is not int or not 1<=history_limit<=100000:
            raise QueueRejected("Invalid persistent identity budget")
        if type(payload_limit) is not int or not 4096<=payload_limit<=64*1024*1024:
            raise QueueRejected("Invalid persistent payload limit")
        self.payload_limit=payload_limit
        self.history_limit=history_limit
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
        raw=json.dumps(dict(capacity=self.capacity,
            queues={s:[[asdict(r),t] for r,t in q] for s,q in self.queues.items()},
            active=[asdict(self.active[0]),*self.active[1:]] if self.active else None,
            debt=self.debt,contended=self.contended,critical_streak=self.critical_streak,
            nexus_critical_streak=self.nexus_critical_streak,data=self.data,
            finished=sorted(self.finished)),separators=(",",":"))
        if len(raw)>self.payload_limit:
            raise QueueRejected("Persistent payload budget exhausted")
        return raw

    def _restore(self,raw):
        def require(condition):
            if not condition:
                raise QueueRejected("Invalid persistent scheduler state")
        def uint(n):
            return type(n) is int and n>=0
        def exact(obj,keys):
            return type(obj) is dict and set(obj)==set(keys)
        def unique_pairs(pairs):
            result={}
            for k,val in pairs:
                require(k not in result)
                result[k]=val
            return result
        try:
            require(type(raw) is str and len(raw.encode('utf-8'))<=self.payload_limit)
            v=json.loads(raw,object_pairs_hook=unique_pairs)
            require(exact(v,("capacity","queues","active","debt","contended",
                "critical_streak","nexus_critical_streak","data","finished")))
            require(type(v["capacity"]) is int and v["capacity"]==self.capacity)
            require(exact(v["queues"],SWARMS))
            queues={s:deque() for s in SWARMS}
            ids=[]
            for s in SWARMS:
                require(type(v["queues"][s]) is list and len(v["queues"][s])<=self.capacity)
                for entry in v["queues"][s]:
                    require(type(entry) is list and len(entry)==2 and uint(entry[1]))
                    require(exact(entry[0],("ident","swarm","prompt","output","critical")))
                    r=Request(**entry[0])
                    require(r.swarm==s)
                    queues[s].append((r,entry[1]))
                    ids.append(r.ident)
            a=v["active"]
            active=None
            if a is not None:
                require(type(a) is list and len(a)==3 and uint(a[1]) and type(a[2]) is bool)
                require(exact(a[0],("ident","swarm","prompt","output","critical")))
                active=(Request(**a[0]),a[1],a[2])
                ids.append(active[0].ident)
            require(len(ids)<=self.capacity and len(ids)==len(set(ids)))
            require(exact(v["debt"],SWARMS) and all(uint(n) for n in v["debt"].values()))
            require(type(v["contended"]) is bool)
            require(uint(v["critical_streak"]) and v["critical_streak"]<=2)
            require(uint(v["nexus_critical_streak"]))
            data=v["data"]
            fields=("completed","rejected","service_ns","input_tokens","output_tokens","queue_wait_ns")
            require(exact(data,SWARMS) and all(exact(d,fields) and all(uint(n) for n in d.values()) for d in data.values()))
            finished=v["finished"]
            require(type(finished) is list and all(type(i) is str and re.fullmatch(r"[A-Za-z0-9_-]{1,64}",i) for i in finished))
            require(len(finished)+len(ids)<=self.history_limit)
            require(len(finished)==len(set(finished)) and not set(ids).intersection(finished))
            require(len(finished)==sum(d["completed"]+d["rejected"] for d in data.values()))
        except (TypeError,KeyError,ValueError,OverflowError,RecursionError) as exc:
            raise QueueRejected("Invalid persistent scheduler state") from exc
        self.queues=queues
        self.active=active
        self.debt=v["debt"]
        self.contended=v["contended"]
        self.critical_streak=v["critical_streak"]
        self.nexus_critical_streak=v["nexus_critical_streak"]
        self.data=data
        self.finished=set(finished)

    @contextmanager
    def _transaction(self,initialize=False,*,read_only=False):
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
                if read_only: db.execute("PRAGMA query_only=ON")
                db.execute("BEGIN" if read_only else "BEGIN IMMEDIATE")
                tables=db.execute("SELECT name,type FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchall()
                if not tables and initialize:
                    db.execute("CREATE TABLE scheduler_fixture_v1 (id INTEGER PRIMARY KEY CHECK(id=1), payload TEXT NOT NULL)")
                    db.execute("INSERT INTO scheduler_fixture_v1 VALUES (1,?)",(self._snapshot(),))
                elif tables!=[("scheduler_fixture_v1","table")]:
                    raise QueueRejected("Unknown scheduler store")
                if db.execute("PRAGMA table_info(scheduler_fixture_v1)").fetchall()!=[(0,"id","INTEGER",0,None,1),(1,"payload","TEXT",1,None,0)]:
                    raise QueueRejected("Unknown scheduler schema")
                sizes=db.execute("SELECT id,length(CAST(payload AS BLOB)) FROM scheduler_fixture_v1 LIMIT 2").fetchall()
                if len(sizes)!=1 or sizes[0][0]!=1 or sizes[0][1]>self.payload_limit:
                    raise QueueRejected("Invalid persistent payload size")
                rows=db.execute("SELECT id,payload FROM scheduler_fixture_v1").fetchall()
                if len(rows)!=1 or rows[0][0]!=1:
                    raise QueueRejected("Invalid scheduler state")
                self._restore(rows[0][1])
                yield
                if not read_only: db.execute("UPDATE scheduler_fixture_v1 SET payload=? WHERE id=1",(self._snapshot(),))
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
            if self.state_path is not None and len(self.finished)+len(pending)>=self.history_limit:
                raise QueueRejected("Persistent identity budget exhausted")
            self.queues[request.swarm].append((request,time.monotonic_ns()))

    def take(self, *, before_claim=None):
        """Run a broker fence before making a selected claim durable."""
        with self._transaction():
            if self.active: raise QueueRejected("Inference already active")
            available=[s for s in SWARMS if self.queues[s]]
            if not available: return None
            both=len(available)==2
            debt=self.debt if both and self.contended else {s:0 for s in SWARMS}
            critical=next((i for i,(r,_) in enumerate(self.queues["nexus"]) if r.critical),None)
            normal=next((i for i,(r,_) in enumerate(self.queues["nexus"]) if not r.critical),None)
            normal_due=normal is not None and self.nexus_critical_streak>=2
            # Nexus wins the opening tie. Only a second critical request may
            # extend that turn before Venture gets its first measured service.
            opening=both and debt["venture"]==0
            if both and self.critical_streak>=2:
                swarm="venture"
            elif opening and self.critical_streak==1 and critical is not None and not normal_due:
                swarm="nexus"
            else:
                swarm=min(available,key=lambda s:debt[s]*(100-WEIGHTS[s]))

            # Prioritise within Nexus without letting either class bypass its share.
            index=0
            if swarm=="nexus" and critical is not None:
                index=normal if normal_due else critical
            request,queued=self.queues[swarm][index]
            if before_claim is not None:
                before_claim(request)
            self.debt=debt
            self.contended=both
            del self.queues[swarm][index]
            if both and swarm=="nexus":
                self.critical_streak+=int(request.critical)
            else:
                self.critical_streak=0
            if request.swarm=="nexus":
                self.nexus_critical_streak=self.nexus_critical_streak+1 if request.critical else 0
            self.active=(request,max(0,time.monotonic_ns()-queued),both)
            self.claim_owned=True
            return request

    def complete(self,request,service_ns,input_tokens,output_tokens,*,success=True):
        with self._transaction():
            if not self.active or self.active[0]!=request or not self.claim_owned:
                raise QueueRejected("Completion does not match active request")
            if type(success) is not bool or any(type(v) is not int or v<0 for v in (service_ns,input_tokens,output_tokens)):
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
        with self._transaction(read_only=True):
            return {s:{**self.data[s],"queued":len(self.queues[s]),"weight":WEIGHTS[s]} for s in SWARMS}
