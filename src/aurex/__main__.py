"""Explicit read-only operations with durable LangGraph checkpoints."""
import argparse
import json
import sqlite3
from importlib.metadata import PackageNotFoundError
from pathlib import Path

from .core import Store, Denied, check_state_path
from .controller import Registry
from .checkpoints import checkpointed_graph

THREAD_ID="aurex-opportunity-scan-v1"

def _emit(value, code=0):
    print(json.dumps(value,indent=2))
    return code

def main(argv=None, *, state_root=None, transport=None):
    p=argparse.ArgumentParser(description="AUREX read-only development candidate")
    p.add_argument("operation",choices=("nexus-investigate","status","leads","scan","checkpoint","hypothesis-add","hypotheses","hypothesis-next","venture-cycle","venture-loop","venture-operate"))
    p.add_argument("--hypothesis")
    p.add_argument("--method")
    p.add_argument("--upfront-cents",type=int)
    p.add_argument("--scores")
    args=p.parse_args(argv)
    root=Path(state_root) if state_root is not None else Path(__file__).absolute().parents[2]/"state-aurex"
    state=root/"opportunities.sqlite"
    cp=root/"workflow.sqlite"
    config={"configurable":{"thread_id":THREAD_ID}}
    try:
        options=(args.hypothesis,args.method,args.upfront_cents,args.scores)
        if args.operation!="hypothesis-add" and any(v is not None for v in options):
            return _emit({"status":"blocked","reason":"Hypothesis arguments only allowed for hypothesis-add"},2)
        if args.operation == "nexus-investigate":
            from .nexus_monitor import inspect
            return _emit(inspect(Store(state)))
        if args.operation in ("hypothesis-add","hypotheses","hypothesis-next"):
            path=root/"hypotheses.sqlite"
            try:
                if args.operation=="hypothesis-add":
                    scores={} if args.scores is None else json.loads(args.scores)
                    if type(scores) is not dict:raise ValueError("Scores must be an object")
                    return _emit(Registry(path).add(args.hypothesis,method=args.method,
                        upfront_cents=args.upfront_cents,scores=scores))
                check_state_path(path)
                rows=Registry(path).ranked() if path.exists() else []
                if args.operation=="hypotheses":return _emit(rows)
                return _emit({"candidate":rows[0] if rows else None,"execution_started":False,
                              "actual_profit_cents":None})
            except (ValueError,RecursionError):
                return _emit({"status":"blocked","reason":"Invalid hypothesis or estimates"},2)
        if args.operation in ("venture-cycle","venture-loop","venture-operate"):
            from .experiments import Experiments
            from .venture_selection import submit_next
            try:
                store=Store(state)
                book=Experiments(Registry(root/"hypotheses.sqlite"))
                if args.operation=="venture-operate":
                    from .venture_loop import operate
                    return _emit(operate(store,book))
                if args.operation=="venture-loop":
                    from .venture_loop import run
                    return _emit(run(store,book,cycles=10))
                return _emit(submit_next(store,book))
            except ValueError:
                return _emit({"status":"blocked","reason":"Invalid Venture evidence"},2)
        check_state_path(cp)
        if args.operation=="checkpoint":
            if not cp.exists():
                return _emit({"status":"no_checkpoint"})
            if not state.is_file():
                return _emit({"status":"blocked","reason":"Scanner state missing"},2)
        store=Store(state)
        if args.operation=="status":
            return _emit(store.status())
        if args.operation=="leads":
            return _emit(store.leads())
        with checkpointed_graph(cp,store,{},transport=transport) as graph:
            snapshot=graph.get_state(config)
            if args.operation=="checkpoint":
                return _emit({
                    "status":"incomplete" if snapshot.next else
                        "completed" if snapshot.values else "no_checkpoint",
                    "pending_nodes":list(snapshot.next),
                    "workflow":snapshot.values,
                })
            if snapshot.next:
                return _emit({"status":"recovery_required",
                              "pending_nodes":list(snapshot.next)},2)
            result=graph.invoke({},config)
    except (Denied,PackageNotFoundError,ImportError,sqlite3.DatabaseError,OSError):
        return _emit({"status":"blocked","reason":"State or persistence dependency unavailable"},2)
    return _emit(result,3 if result.get("status")=="deferred" else
                        2 if result.get("status")=="source_error" else 0)

if __name__=="__main__":
    raise SystemExit(main())
