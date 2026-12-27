"""Nexus advisory wake path for an isolated qualification broker only."""
from threading import Lock

from . import core
from .engineering_wake import enqueue_when_ready
from .inference.admission import AdmissionRejected
from .inference.broker import Broker
from .inference.scheduler import QueueRejected


class NexusAdvisoryWorker:
    def __init__(self, engineering, experiment, owner, backend, journal):
        self._engineering = engineering
        self._experiment = experiment
        self._broker = Broker(owner, backend, journal, advisory_gate=self._guard)
        self._offered = set()
        self._lock = Lock()

    def _guard(self, request):
        try:
            item = self._engineering.get(self._experiment, request.ident)
            if (core.authorize(item["capability"]) is not True
                    or self._engineering.advisory(self._experiment, request.ident) != request):
                raise AdmissionRejected("Advisory is no longer eligible")
        except core.Denied as exc:
            raise AdmissionRejected("Advisory is no longer eligible") from exc

    def put(self, request):
        with self._lock:
            if request.ident in self._offered or len(self._offered) >= 8:
                raise QueueRejected("Advisory already offered or request limit reached")
            self._guard(request)
            self._broker.submit(request)
            self._offered.add(request.ident)

    def offer(self, request_id, timeout):
        try:
            return enqueue_when_ready(self._engineering, self._experiment, request_id, self, timeout)
        except AdmissionRejected:
            # A not-yet-authorized offer must not consume a one-shot slot.
            return False

    def set_calibration(self, calibration):
        return self._broker.set_calibration(calibration)

    def runtime_identity(self):
        return self._broker.runtime_identity()

    def run_next(self):
        return self._broker.run_next()
