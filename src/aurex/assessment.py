"""Pure advisory assessment of existing scanner evidence; no execution authority."""
import hmac
import re
from .core import URL, _digest, value_opportunity

def assess(lead, *, fee_cents=None, upfront_cents=None, other_cost_cents=None,
           probability_bps=None, minutes=None, capability_available=None):
    if type(lead) is not dict:
        raise ValueError("Invalid lead")
    keys=("provider_id","url","advertised_aud_cents","status")
    if any(k not in lead for k in (*keys,"evidence_sha256")):
        raise ValueError("Missing evidence")
    evidence={k:lead[k] for k in keys}
    ident,url,reward,status=(evidence[k] for k in keys)
    digest=lead["evidence_sha256"]
    if (type(ident) is not int or not 0<ident<2**63 or type(url) is not str
        or len(url)>300 or not URL.fullmatch(url)
        or any(p in (".","..") for p in url.split("/")[3:5])
        or status!="unverified_lead"
        or (reward is not None and (type(reward) is not int or not 0<reward<=100_000_000))
        or type(digest) is not str or not re.fullmatch("[0-9a-f]{64}",digest)
        or not hmac.compare_digest(digest,_digest(evidence))):
        raise ValueError("Invalid lead evidence")
    assumptions=dict(fee_cents=fee_cents,upfront_cents=upfront_cents,
                     other_cost_cents=other_cost_cents,probability_bps=probability_bps,
                     minutes=minutes,capability_available=capability_available)
    for key,value in assumptions.items():
        if value is None: continue
        if key=="capability_available":
            if type(value) is not bool: raise ValueError("Invalid capability assumption")
        elif type(value) is not int or not (1 if key=="minutes" else 0)<=value<=(10000 if key=="probability_bps" else 100_000_000):
            raise ValueError("Invalid numeric assumption")
    unknown=[k for k,v in assumptions.items() if v is None]
    if reward is None: unknown.insert(0,"reward_cents")
    result=dict(expected_net_cents=None,expected_net_cents_per_hour=None,eligible_for_review=False)
    if not unknown:
        result.update(value_opportunity(reward_cents=reward,**assumptions))
    return {**result,"provider_id":ident,"url":url,"evidence_sha256":digest,
            "advertised_aud_cents":reward,"reward_status":"unknown" if reward is None else "advertised_unverified",
            "assumptions":assumptions,"unknown":unknown,"status":"unverified_assessment",
            "executable":False,"actual_profit_cents":None}

def rank_opportunities(leads, **assumptions):
    if type(leads) not in (list,tuple) or len(leads)>100:
        raise ValueError("Invalid assessment batch")
    rows=[assess(lead,**assumptions) for lead in leads]
    if len({r["provider_id"] for r in rows})!=len(rows):
        raise ValueError("Duplicate provider identity")
    return sorted(rows,key=lambda r:(not r["eligible_for_review"],
        r["expected_net_cents_per_hour"] is None,-(r["expected_net_cents_per_hour"] or 0),r["provider_id"]))

def assess_store(store, *, now=None, **assumptions):
    """Read existing observations; stale records cannot become candidates."""
    import time
    from .core import Store
    if type(store) is not Store:
        raise ValueError("Expected scanner store")
    now=int(time.time()) if now is None else now
    if type(now) is not int or now<0:
        raise ValueError("Invalid assessment clock")
    leads=store.leads()
    if any(type(row.get("last_seen")) is not int or row["last_seen"]>now for row in leads):
        raise ValueError("Invalid observation clock")
    rows=rank_opportunities([row for row in leads if now-row["last_seen"]<=7*86400],**assumptions)
    return {"assessments":rows,
            "review_candidates":[r["provider_id"] for r in rows if r["eligible_for_review"]],
            "research_required":[{"provider_id":r["provider_id"],"unknown":r["unknown"],
                                  "reward_verification_required":True} for r in rows],
            "execution_started":False,"actual_profit_cents":None}
