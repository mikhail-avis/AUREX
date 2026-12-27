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


_NO_HANDOFF = object()


def _valuer_step(store, book, expected, task_scope):
    """Gate the original reserved operation without falling back to discovery."""
    from . import capabilities, core, specialist_profiles
    from .handoff_scope import effective_actions
    from .research_operation import MIN_REMAINING, PERMISSION, Research
    from .handoff_review import execute_reviewed
    from .venture_selection import OWNER, RESEARCH_CRITERION

    def result(status, current):
        return dict(status=status, experiment=current, actual_profit_cents=None,
                    commercial_execution_enabled=False)

    current = book.recover()
    now = int(time.time())
    if (type(expected) is not dict or not current or _checkpoint(current) != expected
            or current["owner"] != OWNER or current["criterion"] != RESEARCH_CRITERION
            or current["state"] not in ("reserved", "cooldown")
            or current["deadline"] - now < MIN_REMAINING):
        return result("held", current)

    spec = capabilities.lookup(PERMISSION, "scan", "1.0.3")
    if not capabilities.healthy(spec):
        return result("held", current)
    observed = book.recover()
    if _checkpoint(observed) != expected:
        return result("held", observed)

    now = int(time.time())
    if (current["deadline"] - now < MIN_REMAINING
            or (current["state"] == "cooldown" and now < current["updated"] + 60)):
        return result("held", current)
    if store.status()["next_at"] > now:
        return result("deferred", current)

    # This fixed route bounds parent authority and the supervisor allowlist.
    # Neither the specialist profile nor its task can create a current grant.
    ceiling = specialist_profiles.profile("venture.valuer", 1)
    action = (spec.permission,)
    grant = action if core.authorize(spec.permission) is True else ()
    if spec.permission not in effective_actions(action, ceiling, task_scope, grant, (PERMISSION,)):
        return result("held", current)
    try:
        return result("research_returned", execute_reviewed(
            book, Research(current["id"], OWNER, current["attempt"] + 1)))
    except core.Deferred:
        return result("deferred", current)
    except core.Denied:
        return result("held", current)


def operational_step(store, book, *, expected=None, valuer_scope=_NO_HANDOFF):
    """One authorized discovery or durable engineering transition, never commerce."""
    from . import core, capabilities
    from .engineering import Engineering
    from . import nexus_investigation as nexus
    from .venture_selection import OWNER, CRITERION
    from .experiments import END
    from .research_operation import Research, reconcile
    if type(store) is not core.Store or store.path.absolute()!=book.path.with_name("opportunities.sqlite"):
        raise core.Denied("Mismatched state roots")
    if valuer_scope is not _NO_HANDOFF:
        return _valuer_step(store, book, expected, valuer_scope)
    def result(status, **details):
        return dict(status=status, actual_profit_cents=None, commercial_execution_enabled=False, **details)
    current=book.recover()
    if expected is not None and _checkpoint(current) != expected:
        return result("held", experiment=current)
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
                after = book.recover()
                return result("engineering_hold", experiment=after,
                              progressed=bool(after and after["id"] == current["id"]
                                              and after["digest"] != current["digest"]))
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
                    after = book.recover()
                    return result("engineering_hold", experiment=after,
                                  progressed=bool(after and after["id"] == current["id"]))
            except core.Denied:
                return result("held",experiment=book.recover())
        if current is None:
            from .nexus_monitor import inspect
            try:
                return result("capability_hold", nexus=inspect(store))
            except (core.Denied, ImportError):
                return result("capability_hold", nexus={"state":"unavailable"})
        return result("capability_hold")
    try:
        store.recover_claim()
    except core.Denied:
        return result("recovery_required")
    if current and current["state"] == "cooldown" and int(time.time()) < current["updated"] + 60:
        return result("advisory_wait", experiment=current)
    if current and store.status()["next_at"]<=int(time.time()):
        from .handoff_review import execute_reviewed
        try:
            return result("research_returned",experiment=execute_reviewed(book,Research(current["id"],OWNER,current["attempt"]+1)))
        except core.Deferred:
            return result("deferred", experiment=current)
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


def _checkpoint(row):
    if row is None:
        return None
    return {k:row[k] for k in ("id", "state", "owner", "attempt", "updated", "deadline", "digest")}


def _wake(last, store, book, interval):
    """Derive the next condition from durable state. A wake never grants dispatch."""
    from .engineering import Engineering
    from .research_operation import MIN_REMAINING
    from .venture_selection import OWNER, RESEARCH_CRITERION

    now = int(time.time())
    status = last["status"]
    current = last.get("experiment")
    if status == "selection":
        current = last["selection"]["experiment"]
    eid = current["id"] if current else last.get("experiment_id")

    def condition(reason, at=None):
        return dict(reason=reason, at=at, experiment=eid)

    if status == "engineering_hold":
        if (current and current["state"] == "engineering" and current["owner"] == OWNER
                and current["criterion"] == RESEARCH_CRITERION and last.get("progressed")):
            pending = Engineering(book).pending(eid)
            if (len(pending) == 1 and pending[0]["state"] == "scoped"
                    and pending[0].get("investigation", {}).get("mismatches") == ["research_operation.py"]):
                return condition("local_build", now), _checkpoint(current)
        return condition("engineering_evidence", current["deadline"] if current else None), None
    if status in ("held", "capability_hold", "recovery_required"):
        return condition(status), None
    if current and current["state"] in ("reserved", "cooldown"):
        if current["owner"] != OWNER:
            return condition("held"), None
        ready = store.status()["next_at"]
        if current["state"] == "cooldown":
            ready = max(ready, current["updated"] + 60)
        if ready + MIN_REMAINING > current["deadline"] or now + MIN_REMAINING > current["deadline"]:
            return condition("expiry", current["deadline"]), None
        return condition("research_due", max(now, ready)), _checkpoint(current)
    if status in ("selection", "source_error", "deferred") and current is None:
        return condition("discovery_due", max(now + interval, store.status()["next_at"])), None
    return condition("recheck", now + interval), None


def operate(store, book, *, cycles=10, interval=60):
    """Run within the original cycle and sleep budgets. No background worker."""
    if type(cycles) is not int or not 1 <= cycles <= 60 or type(interval) is not int or not 60 <= interval <= 900:
        raise ValueError("Invalid loop bounds")
    from .research_operation import MIN_REMAINING
    remaining = (cycles - 1) * interval
    expected = None
    for index in range(cycles):
        last = operational_step(store, book, expected=expected)
        wake, expected = _wake(last, store, book, interval)
        if (index + 1 == cycles or wake["at"] is None
                or wake["reason"] in ("expiry", "engineering_evidence")):
            break
        if wake["reason"] == "local_build":
            continue
        wait = wake["at"] - int(time.time())
        if wait <= 0:
            wait = interval
            if expected and int(time.time()) + wait > expected["deadline"] - MIN_REMAINING:
                break
        if wait > remaining:
            break
        time.sleep(wait)
        remaining -= wait
    return dict(cycles=index+1, last=last, wake=wake, actual_profit_cents=None,
                commercial_execution_enabled=False)
