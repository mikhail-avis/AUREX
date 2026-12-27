"""Single-request protected broker; native qualification is not production activation."""
from dataclasses import dataclass
import hashlib
import json
import threading
import time
import uuid
from .admission import Calibration, AdmissionRejected, admit
from .kobold import BackendError, Kobold
from .ownership import WindowsOwner, OwnershipError
from .recovery import Journal, Quarantined
from .scheduler import Scheduler, Request

@dataclass(frozen=True)
class Result:
    ident:str
    status:str
    text:str|None=None
    input_tokens:int|None=None
    output_tokens:int|None=None
    service_ns:int=0
    qualification_only:bool=True

class Broker:
    def __init__(self,owner,backend,journal:Journal,*,qualification_only=True,scheduler=None,advisory_gate=None):
        # Production activation is deliberately not implemented in this candidate.
        if qualification_only is not True:
            raise OwnershipError("Production inference activation held")
        if type(owner) is WindowsOwner and type(backend) is not Kobold:
            raise OwnershipError("Native owner requires native backend")
        self.owner=owner
        self.backend=backend
        self.journal=journal
        self.scheduler=scheduler if scheduler is not None else Scheduler()
        if advisory_gate is not None and (not callable(advisory_gate)
                or isinstance(owner,WindowsOwner) or isinstance(backend,Kobold)
                or self.scheduler.state_path is not None):
            raise OwnershipError("Advisory wake trial requires an isolated fixture broker")
        self._advisory_gate=advisory_gate
        self._run=threading.Lock()
        self.calibration=None
        self._expected_runtime=None
        self._blocked=False

    def runtime_identity(self):
        self.owner.verify()
        identity=self.backend.identity()
        context=self.backend.context()
        material=[self.owner.session,*identity,context]
        return hashlib.sha256(json.dumps(material,separators=(",",":")).encode()).hexdigest()

    def set_calibration(self,calibration):
        # Test fixtures may supply measured-count examples, never a native proof.
        if isinstance(self.owner,WindowsOwner) or isinstance(self.backend,Kobold):
            raise AdmissionRejected("Native calibration must be measured")
        if type(calibration) is not Calibration or calibration.runtime!=self.runtime_identity():
            raise AdmissionRejected("Invalid fixture calibration")
        self.calibration=calibration
        self._expected_runtime=calibration.runtime

    def _idle(self):
        self.owner.verify()
        perf=self.backend.perf()
        if not perf.idle or perf.queue!=0:
            raise BackendError("Backend not exclusively idle")
        return perf

    @staticmethod
    def _after(before,after,output):
        if after.generations!=before.generations+1 or not 1<=after.input_tokens or not 0<=after.output_tokens<=output:
            raise BackendError("Native generation or token accounting uncertain")

    def calibrate(self,*,local_qualification=False):
        """Measure native raw-prompt overhead on the owned resident instance.
        No workload inference occurs until this explicit bounded probe succeeds.
        """
        if local_qualification is not True or type(self.owner) is not WindowsOwner or type(self.backend) is not Kobold:
            raise AdmissionRejected("Explicit native calibration required")
        if not self._run.acquire(blocking=False):
            raise Quarantined("Broker already active")
        self.calibration=None
        try:
            runtime=self.runtime_identity()
            self._expected_runtime=runtime
            context=self.backend.context()
            samples=[]
            ident="calibration-"+uuid.uuid4().hex
            self.journal.begin_calibration(ident,self.owner.session)
            try:
                for i,prompt in enumerate(("AUREX qualification.","AUREX native token qualification: 0123456789.",
                           "AUREX Unicode qualification: café, 東京, 0123456789.\nLine two.")):
                    before=self._idle()
                    counted=self.backend.count(prompt)
                    if counted+65>context: raise AdmissionRejected("Calibration prompt exceeds conservative limit")
                    self.backend.generate(prompt,context,1,ident+"-"+str(i))
                    after=self._idle()
                    self._after(before,after,1)
                    if runtime!=self.runtime_identity(): raise BackendError("Native identity drift")
                    if abs(after.input_tokens-counted)>64: raise BackendError("Native accounting discrepancy")
                    samples.append((counted,after.input_tokens))
                calibration=Calibration.from_samples(runtime,context,samples)
                self.journal.finish(ident,self.owner.session)
                self.calibration=calibration
                self._blocked=False
            except BaseException:
                self._blocked=True
                self.journal.quarantine("native_calibration_uncertain")
                raise
            return self.calibration
        finally:
            self._run.release()

    def submit(self,request:Request):
        self.scheduler.put(request)

    def run_next(self):
        if not self._run.acquire(blocking=False): return None
        try:
            if self._blocked or self.journal.state()["phase"]!="ready": return None
            # Set the journal fence before the scheduler commits its claim.
            # A crash before the fence leaves the request pending; a crash
            # after it cannot admit another model call without reconciliation.
            try:
                req=self.scheduler.take(before_claim=lambda request:
                    self.journal.begin(request.ident,self.owner.session))
            except BaseException:
                self.calibration=None
                self._blocked=True
                raise
            if req is None: return None
            started=time.monotonic_ns()
            inp=out=0
            status="rejected"
            text=None
            try:
                if self.calibration is None: raise AdmissionRejected("No native calibration")
                if self._advisory_gate is not None: self._advisory_gate(req)
                before=self._idle()
                runtime=self.runtime_identity()
                context=self.backend.context()
                counted=self.backend.count(req.prompt)
                admitted=admit(self.calibration,runtime,context,counted,req.output)
                if self._advisory_gate is not None: self._advisory_gate(req)
                text=self.backend.generate(req.prompt,context,req.output,req.ident)
                after=self._idle()
                self._after(before,after,req.output)
                if (runtime!=self.runtime_identity() or not self.calibration.minimum_delta<=after.input_tokens-counted<=self.calibration.overhead
                    or after.input_tokens+after.output_tokens>context or admitted.reserved>context):
                    raise BackendError("Native context calibration drift")
                inp,out=after.input_tokens,after.output_tokens
                status="completed"
            except AdmissionRejected:
                pass  # Account for the rejected request before releasing the journal.
            except Exception:
                self.calibration=None
                self._blocked=True
                self.journal.quarantine("native_request_uncertain")
                status="quarantined"
                text=None
            except BaseException:
                self.calibration=None
                self._blocked=True
                self.journal.quarantine("native_request_interrupted")
                raise
            finally:
                elapsed=max(0,time.monotonic_ns()-started)
                try:
                    self.scheduler.complete(req,elapsed,inp,out,success=status=="completed")
                except BaseException:
                    # The backend may already have run. Never dispatch more work on
                    # this broker until its durable completion is reconciled.
                    self.calibration=None
                    self._blocked=True
                    raise
            if status in ("completed","rejected"):
                # Keep the durable journal closed to dispatch until the scheduler
                # has committed the request outcome and its usage together.
                try:
                    self.journal.finish(req.ident,self.owner.session)
                except BaseException:
                    self.calibration=None
                    self._blocked=True
                    raise
            return Result(req.ident,status,text if status=="completed" else None,
                          inp if status=="completed" else None,out if status=="completed" else None,elapsed)
        finally:
            self._run.release()

    def recover(self):
        """Only the same verified owner with two stable idle observations can recover.
        Process death or lost ownership requires separate local reconciliation.
        """
        if not self._run.acquire(blocking=False): raise Quarantined("Broker active")
        try:
            def proof():
                try:
                    if self._expected_runtime is None or self.runtime_identity()!=self._expected_runtime: return False
                    a=self._idle();time.sleep(.25);b=self._idle()
                    return a.generations==b.generations and self.runtime_identity()==self._expected_runtime
                except Exception:
                    return False
            self.journal.recover(self.owner.session,proof)
            self.calibration=None
            self._blocked=False
        finally:
            self._run.release()

    def shutdown(self,*,local_qualification=False):
        """Stop only our process and retain recovery state until a fresh calibration."""
        if local_qualification is not True or type(self.owner) is not WindowsOwner:
            raise OwnershipError("Explicit owned native shutdown required")
        if not self._run.acquire(blocking=False):
            raise Quarantined("Broker active")
        try:
            state=self.journal.state()
            if state["phase"] in ("inflight","quarantined") and state["session"]!=self.owner.session:
                raise Quarantined("Unresolved foreign session")
            self.owner.stop()
            if state["phase"] in ("inflight","quarantined"):
                self.journal.record_termination(self.owner.session)
            self.calibration=None
            self._blocked=True
        finally:
            self._run.release()
