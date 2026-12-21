"""Bounded, work-conserving weighted scheduling using measured service time."""
from collections import deque
from dataclasses import dataclass
import re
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
    def __init__(self,capacity=64):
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

    def put(self,request):
        if type(request) is not Request: raise QueueRejected("Request required")
        with self.lock:
            pending=[r.ident for q in self.queues.values() for r,_ in q]
            if self.active: pending.append(self.active[0].ident)
            if len(pending)>=self.capacity or request.ident in pending:
                raise QueueRejected("Queue full or duplicate request")
            self.queues[request.swarm].append((request,time.monotonic_ns()))

    def take(self):
        with self.lock:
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
            return request

    def complete(self,request,service_ns,input_tokens,output_tokens,*,success=True):
        with self.lock:
            if not self.active or self.active[0]!=request:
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
            self.active=None

    def metrics(self):
        with self.lock:
            return {s:{**self.data[s],"queued":len(self.queues[s]),"weight":WEIGHTS[s]} for s in SWARMS}
