"""Reserve a bounded research hypothesis, never authorize commercial execution."""
from .assessment import assess_store
from .core import Store, Denied
from .experiments import Experiments

OWNER="venture-selection"
CRITERION="Verify advertised reward, eligibility, costs and technical feasibility independently before commercial review."

RESEARCH_CRITERION="Collect public leads through authorized discovery; reward evidence remains advisory."

def submit_next(store, book):
    if type(store) is not Store or type(book) is not Experiments:
        raise ValueError("Expected existing AUREX stores")
    if store.path.absolute()!=book.path.with_name("opportunities.sqlite"):
        raise Denied("Mismatched state roots")
    def result(status, experiment=None):
        return {"status":status,"experiment":experiment,"execution_started":False,
                "actual_profit_cents":None}
    current=book.recover()
    if current:
        return result("active",current)
    rows=assess_store(store)["assessments"]
    # Advertised rewards are advisory; unknown rewards remain selectable.
    rows=sorted(rows,key=lambda r:(-(r["advertised_aud_cents"] or 0),r["provider_id"]))
    for row in rows:
        candidate=book.registry.add("GitHub discovery research "+str(row["provider_id"]),
            method="Collect public leads associated with "+row["url"],origin="research")
        try:
            reservation=book.reserve(candidate["id"],OWNER,RESEARCH_CRITERION,attempts=2,seconds=2100)
        except Denied:
            current=book.recover()
            if current: return result("active",current)
            raise
        if reservation["state"]=="reserved":
            return result("reserved",reservation)
        if reservation["state"] not in ("expired","completed","failed","cancelled","rejected"):
            return result("active",reservation)
    return result("no_candidate")
