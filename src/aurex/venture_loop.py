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
