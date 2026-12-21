"""Qualification-only native read-timeout transport and recovery observation."""
import json
import time
import httpx
from .inference.kobold import PORT, BackendError

IDLE_FAULT="recovery-timeout-idle"
RESTART_FAULT="recovery-timeout-restart"
FAULTS=(IDLE_FAULT,RESTART_FAULT)

class FaultTransport(httpx.BaseTransport):
    def __init__(self,inner=None):
        self.inner=inner if inner is not None else httpx.HTTPTransport(retries=0,trust_env=False)
        self.sent=[]
        self.timed_out=set()

    def handle_request(self,request):
        u=request.url
        if (u.scheme,u.host,u.port)!=("http","127.0.0.1",PORT) or u.username or u.password or u.query:
            raise RuntimeError("Non-qualified transport origin")
        key=None
        if request.method=="POST" and u.path=="/api/v1/generate":
            key=json.loads(request.content).get("genkey")
            if not isinstance(key,str) or not key or key in self.sent or len(self.sent)>=32:
                raise RuntimeError("Unexpected or replayed generation")
            self.sent.append(key)
            if key in FAULTS:
                request.extensions["timeout"]={**request.extensions.get("timeout",{}),"read":1.0}
        elif request.method=="GET" and u.path=="/api/extra/perf":
            request.extensions["timeout"]={**request.extensions.get("timeout",{}),"read":3.0}
        elif (request.method,u.path) not in (("GET","/api/v1/model"),("GET","/api/extra/version"),
                ("GET","/api/extra/true_max_context_length"),("POST","/api/extra/tokencount")):
            raise RuntimeError("Unqualified native route")
        try:
            return self.inner.handle_request(request)
        except httpx.ReadTimeout:
            if key in FAULTS: self.timed_out.add(key)
            raise

    def close(self):
        self.inner.close()

def await_idle(owner,client,before):
    deadline=time.monotonic()+90
    stable=False
    while time.monotonic()<deadline:
        owner.verify()
        try: perf=client.perf()
        except BackendError:
            stable=False
            time.sleep(.5)
            continue
        if not before<=perf.generations<=before+1:
            raise RuntimeError("Unexpected generation count")
        good=perf.idle and perf.queue==0 and perf.generations==before+1
        if good and stable: return perf
        stable=good
        time.sleep(.5)
    raise RuntimeError("Interrupted generation did not establish stable idle completion")

def await_started(owner,client,before):
    deadline=time.monotonic()+20
    while time.monotonic()<deadline:
        owner.verify()
        try: perf=client.perf()
        except BackendError:
            time.sleep(.5)
            continue
        if not before<=perf.generations<=before+1:
            raise RuntimeError("Unexpected generation count")
        if not perf.idle or perf.queue or perf.generations==before+1:
            return {"busy":not perf.idle,"queue":perf.queue,"generations":perf.generations}
        time.sleep(.5)
    raise RuntimeError("No native evidence of interrupted request")
