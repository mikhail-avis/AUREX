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
    from . import nexus_investigation as nexus
    from .venture_selection import OWNER, CRITERION
    from .experiments import END
    from .research_operation import Research, reconcile
    if type(store) is not core.Store or store.path.absolute()!=book.path.with_name("opportunities.sqlite"):
        raise core.Denied("Mismatched state roots")
    def result(status, **details):
        return dict(status=status, actual_profit_cents=None, commercial_execution_enabled=False, **details)
    current=book.recover()
    if current and current["state"] in END:
        current=None
    if current:
        if current["owner"]!=OWNER:
            return result("held",experiment=current)
        # Recheck and retire only never-started reward-only work atomically.
        with book._db() as db:
            row, items=Engineering._load(db,current["id"])
            if row["owner"]==OWNER and row["state"]=="engineering" and current["state"]!="engineering":
                return result("engineering_hold",experiment_id=current["id"])
            if row["owner"]!=OWNER or row["state"]!=current["state"] or row["attempt"]!=current["attempt"]:
                return result("held",experiment=current)
            advisory=(row["criterion"]==CRITERION and row["attempt"]==0
                and row["state"] in ("reserved","engineering")
                and (row["state"]=="reserved" and not items or bool(items)
                     and all(i["capability"]=="research.github_reward" and i["operation"]=="verify" for i in items.values())))
            if advisory:
                book._change(db,row,"cancelled",int(time.time()),"reward_advisory_retired")
        if advisory:
            current=None
        elif current["state"]=="engineering":
            try:
                resumed=nexus.progress(book,current["id"])
            except core.Denied:
                return result("engineering_hold",experiment=book.recover())
            return result("resumed",experiment=resumed)
        elif current["state"]=="quarantined" and current["digest"]:
            try:
                recovered=reconcile(book,Research(current["id"],OWNER,current["attempt"]),current["digest"])
            except (core.Denied,ValueError):
                return result("held",experiment=current)
            return result("reconciled",experiment=recovered)
        elif current["state"] not in ("reserved","cooldown"):
            return result("held",experiment=current)
    if not capabilities.healthy(capabilities.lookup("research.github_bounties","scan","1.0.3")):
        if current:
            try:
                if nexus.investigate(book, current):
                    return result("engineering_hold",experiment=book.recover())
            except core.Denied:
                return result("held",experiment=book.recover())
        return result("capability_hold")
    try:
        store.recover_claim()
    except core.Denied:
        return result("recovery_required")
    if current and store.status()["next_at"]<=int(time.time()):
        from .research_operation import execute
        try:
            return result("research_returned",experiment=execute(book,Research(current["id"],OWNER,current["attempt"]+1)))
        except core.Deferred:
            return result("deferred")
        except core.Denied:
            return result("held",experiment=current)
    if store.status()["next_at"]<=int(time.time()):
        try:
            return result("discovered",discovery=core.scan(store))
        except core.Deferred:
            return result("deferred")
        except core.Denied:
            return result("recovery_required")
        except core.SourceError:
            return result("source_error")
    if current:
        return result("advisory_wait",experiment=current)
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
