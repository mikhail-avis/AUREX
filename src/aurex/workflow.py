"""LangGraph read-only vertical slice. No external writes or live model."""
import os
import time
from typing import TypedDict
# Disable framework tracing and restrict checkpoint decoding before importing graph dependencies.
os.environ["LANGGRAPH_STRICT_MSGPACK"]="true"
os.environ["LANGSMITH_TRACING"]="false"
os.environ["LANGCHAIN_TRACING_V2"]="false"
from langgraph.graph import StateGraph, START, END
from .core import Store, scan, value_opportunity, Deferred, SourceError
from .review import QualificationReviewer, ReviewRejected

class State(TypedDict,total=False):
    status: str
    scan_result: dict
    leads: list[dict]
    valuations: list[dict]
    review: dict | None
    actual_profit_cents: None

def build_graph(store:Store, assumptions:dict, *, transport=None, now=None,
                reviewer:QualificationReviewer|None=None,checkpointer=None):
    if reviewer is not None and type(reviewer) is not QualificationReviewer:
        raise TypeError("Only the qualification review interface is enabled")
    # Copy caller-supplied scenario assumptions; never infer purchase probability.
    inputs={k:dict(v) for k,v in assumptions.items()}
    def acquire(state):
        fresh={"scan_result":{},"leads":[],"valuations":[],"review":None,"actual_profit_cents":None}
        timestamp=int(time.time()) if now is None else now
        try:
            result=scan(store,transport=transport,now=timestamp)
        except Deferred as exc:
            return {**fresh,"status":"deferred","scan_result":{"retry_after_seconds":exc.seconds}}
        except SourceError:
            return {**fresh,"status":"source_error"}
        return {**fresh,"status":"acquired","scan_result":result,
                "leads":[r for r in store.leads() if r["last_seen"]==timestamp]}
    def value(state):
        rows=[]
        for lead in state["leads"]:
            ident=lead["provider_id"]
            reward=lead["advertised_aud_cents"]
            if reward is None or ident not in inputs:
                continue
            item=value_opportunity(reward_cents=reward,**inputs[ident])
            rows.append({"provider_id":ident,"evidence_sha256":lead["evidence_sha256"],**item})
        rows.sort(key=lambda r:(-r["expected_net_cents_per_hour"],r["provider_id"]))
        eligible=any(r["eligible_for_review"] for r in rows)
        status=("needs_evidence" if not rows else "no_eligible_scenario" if not eligible
                else "review_unavailable" if reviewer is None else "review_ready")
        return {"valuations":rows,"status":status}
    def review(state):
        candidate=next(r for r in state["valuations"] if r["eligible_for_review"])
        try:
            verdict=reviewer.review(candidate)
        except ReviewRejected:
            return {"status":"review_rejected","review":None}
        return {"status":"qualification_reviewed","review":verdict}
    graph=StateGraph(State)
    graph.add_node("acquire",acquire)
    graph.add_node("value",value)
    graph.add_node("review",review)
    graph.add_edge(START,"acquire")
    graph.add_conditional_edges("acquire",lambda s:"value" if s["status"]=="acquired" else "stop",
        {"value":"value","stop":END})
    graph.add_conditional_edges("value",lambda s:"review" if s["status"]=="review_ready" else "stop",
        {"review":"review","stop":END})
    graph.add_edge("review",END)
    return graph.compile(checkpointer=checkpointer)
