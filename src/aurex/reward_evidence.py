"""Conservative comparison of reward observations, not source authentication."""
import re

def evaluate(advertised_cents, observations, *, now):
    def amount(v):
        return type(v) is int and 0<v<=100_000_000
    if advertised_cents is not None and not amount(advertised_cents):
        raise ValueError("Invalid advertised reward")
    if type(now) is not int or now<0 or type(observations) is not list or len(observations)>20:
        raise ValueError("Invalid observation batch")
    seen=set()
    fresh=[]
    for row in observations:
        if type(row) is not dict or set(row)!={"source","amount_cents","observed_at"}:
            raise ValueError("Invalid observation")
        source=row["source"]
        stamp=row["observed_at"]
        if (type(source) is not str or not re.fullmatch(r"[a-z0-9.-]{1,80}",source)
            or source in seen or not amount(row["amount_cents"])
            or type(stamp) is not int or not 0<=stamp<=now):
            raise ValueError("Invalid or duplicate observation")
        seen.add(source)
        if now-stamp<=86400:
            fresh.append(row)
    values={r["amount_cents"] for r in fresh}
    if advertised_cents is not None: values.add(advertised_cents)
    status="contradictory" if len(values)>1 else (
        "consistent_unverified" if len(fresh)>=2 else "unverified")
    return {"status":status,"fresh_observations":len(fresh),
            "stale_observations":len(observations)-len(fresh),
            "source_authentication_required":True,
            "eligibility_verified":False,"executable":False,"actual_profit_cents":None}
