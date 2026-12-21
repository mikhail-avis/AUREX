"""Bounded scheduler over existing durable selection state; no new authority."""
import time
from .venture_selection import submit_next

def run(store,book,*,cycles=1,interval=60):
    if type(cycles) is not int or not 1<=cycles<=60 or type(interval) is not int or not 60<=interval<=900:
        raise ValueError("Invalid loop bounds")
    for index in range(cycles):
        last=submit_next(store,book)
        if last["status"]!="no_candidate":
            return {"status":"held","cycles":index+1,"last":last,
                    "execution_started":False,"actual_profit_cents":None}
        if index+1<cycles:
            time.sleep(interval)
    return {"status":"bounded_complete","cycles":cycles,"last":last,
            "execution_started":False,"actual_profit_cents":None}


def operational_step(store, book):
    """One authorized discovery or durable engineering transition, never commerce."""
    from . import core, capabilities
    from .engineering import Engineering
    from .venture_selection import OWNER
    import hashlib
    if type(store) is not core.Store or store.path.absolute()!=book.path.with_name("opportunities.sqlite"):
        raise core.Denied("Mismatched state roots")
    def result(status, **details):
        return dict(status=status, actual_profit_cents=None, commercial_execution_enabled=False, **details)
    current=book.recover()
    if current:
        if current["owner"]!=OWNER:
            return result("held",experiment=current)
        if current["state"]=="engineering":
            try:
                resumed=Engineering(book).resume(current["id"],OWNER)
            except core.Denied:
                return result("engineering_hold",experiment=current)
            return result("resumed",experiment=resumed)
        if current["state"]=="reserved":
            # The general scanner cannot verify a particular reward. Request the
            # missing capability, without registering or granting it.
            request=Engineering(book).submit(current["id"],OWNER,
                capability="research.github_reward",operation="verify",
                requirements="Implement bounded independent public reward and eligibility verification for the selected issue.",
                criteria="Verify source provenance, eligibility and reward consistency; require revision-bound authorization before dispatch.",
                evidence=hashlib.sha256(current["criterion"].encode()).hexdigest())
            return result("engineering_requested",request=request)
        return result("held",experiment=current)
    if not capabilities.healthy(capabilities.lookup("research.github_bounties","scan","1.0.1")):
        return result("capability_hold")
    if store.status()["last_status"]=="started":
        return result("recovery_required")
    if store.status()["next_at"]<=int(time.time()):
        try:
            return result("discovered",discovery=core.scan(store))
        except core.Deferred:
            return result("deferred")
        except core.SourceError:
            return result("source_error")
    return result("selection",selection=submit_next(store,book))


def operate(store,book,*,cycles=10,interval=60):
    if type(cycles) is not int or not 1<=cycles<=60 or type(interval) is not int or not 60<=interval<=900:
        raise ValueError("Invalid loop bounds")
    for index in range(cycles):
        last=operational_step(store,book)
        if last["status"] in ("held","engineering_hold","capability_hold","recovery_required"):
            break
        if index+1<cycles:
            time.sleep(interval)
    return dict(cycles=index+1,last=last,actual_profit_cents=None,commercial_execution_enabled=False)
