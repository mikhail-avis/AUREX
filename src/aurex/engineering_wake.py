"""In-process wake hints for read-only engineering advisories.

The journal and Scheduler remain authoritative. Cross-process changes are
rechecked at the bounded timeout; no watcher grants execution or updates a claim.
"""
from threading import Condition
from time import monotonic
from weakref import WeakValueDictionary

from .core import Denied


class _Wake:
    def __init__(self):
        self.condition = Condition()
        self.generation = 0


_wakes = WeakValueDictionary()
_registry = Condition()


def notify_resolution(path, eid):
    with _registry:
        wake = _wakes.get((path, eid))
    if wake is not None:
        with wake.condition:
            wake.generation += 1
            wake.condition.notify_all()


def enqueue_when_ready(engineering, eid, rid, scheduler, timeout):
    """Offer one eligible advisory to the existing duplicate-safe scheduler."""
    if type(timeout) not in (int, float) or not 0 <= timeout <= 60:
        raise ValueError("Invalid advisory wait")
    key = (engineering.book.path, eid)
    with _registry:
        wake = _wakes.get(key)
        if wake is None:
            wake = _Wake()
            _wakes[key] = wake
    until = monotonic()+timeout
    while True:
        with wake.condition:
            observed = wake.generation
        try:
            request = engineering.advisory(eid, rid)
        except Denied:
            remaining = until-monotonic()
            if remaining <= 0:
                return False
            with wake.condition:
                wake.condition.wait_for(lambda: wake.generation != observed, remaining)
        else:
            scheduler.put(request)
            return True
