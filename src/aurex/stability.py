"""Explicit local sustained workload; never production activation."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import time
import uuid

from .core import check_state_path
from .qualification import inventory, _select, progress, digest_file
from .inference.ownership import ROOT, NativeSpec, WindowsOwner
from .inference.kobold import Kobold, BASE
from .inference.broker import Broker
from .inference.recovery import Journal
from .inference.scheduler import Request
from .stability_metrics import WINDOW, GIB, owned_instance, gpu_rows, assess, Sampler

def save_receipt(result):
    root=ROOT/"workspace"/"state-aurex"/"inference"/"receipts"
    check_state_path(root)
    root.mkdir(parents=True,exist_ok=True)
    check_state_path(root)
    path=root/("stability-"+uuid.uuid4().hex+".json")
    check_state_path(path)
    data=json.dumps(result,ensure_ascii=True,allow_nan=False,sort_keys=True,indent=2).encode("utf-8")
    with path.open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    return {"path":str(path),"sha256":hashlib.sha256(data).hexdigest()}

def run(exe_sha,model_sha,*,approved=False):
    if approved is not True:
        raise RuntimeError("Explicit local stability approval required")
    progress("Verifying assets and process inventory")
    info=inventory()
    if (info["platform"]!="win32" or info["inspection_errors"] or info["competitors"]
            or info["listeners"] or info.get("unresolved_lease") or not info["dependencies"].get("pywin32")
            or info["memory"]["available"]<3*GIB):
        raise RuntimeError("Native stability preflight blocked")
    spec=NativeSpec(_select(info["assets"]["executables"],exe_sha),exe_sha,
                    _select(info["assets"]["models"],model_sha),model_sha,context=4096,gpu_layers=20)
    owner=WindowsOwner(spec)
    owner._inspect()
    journal=Journal(ROOT/"workspace"/"state-aurex"/"inference"/"native-qualification.sqlite")
    if journal.state()["phase"] not in ("ready","terminated"):
        raise RuntimeError("Unresolved journal")
    source=Path(__file__)
    result={"schema":"aurex-native-stability-v1","status":"failed","production_enabled":False,
            "asset_sha256":{"executable":exe_sha,"model":model_sha},"dependencies":info["dependencies"],
            "required_seconds":WINDOW,"samples":[],"requests":[],"cleanup":"not_started",
            "fault_recovery":"not_run","sources":{p.name:digest_file(p)["sha256"] for p in
                (source,source.with_name("stability_metrics.py"))}}
    broker=client=sampler=None
    try:
        progress("Starting owned Windows job")
        owner.start(local_qualification=True)
        result["cleanup"]="required"
        import httpx
        with httpx.Client(base_url=BASE,trust_env=False,follow_redirects=False,timeout=5) as probe:
            if probe.post("/api/extra/tokencount",json={"prompt":"AUREX auth check"}).status_code not in (401,403):
                raise RuntimeError("Native authentication check failed")
        client=Kobold(owner.key)
        broker=Broker(owner,client,journal)
        result["native_identity"]=list(client.identity())
        if client.context()!=spec.context:
            raise RuntimeError("Native context mismatch")
        cal=broker.calibrate(local_qualification=True)
        result["calibration"]={"context":cal.context,"overhead":cal.overhead,"minimum_delta":cal.minimum_delta}
        sampler=Sampler(owner)
        progress("Checking GPU performance counters")
        result["initial_resources"]=sampler.sample()
        before=client.perf().generations
        seq=0
        pending={}
        def put(s):
            nonlocal seq
            ident="stability-"+str(seq)
            seq+=1
            prompt="AUREX qualification "+str(seq)+": Continue with a numbered list of short neutral facts about arithmetic and geometry."
            broker.submit(Request(ident,s,prompt,32))
            pending[ident]=s
        for s in ("nexus","venture"):
            put(s)
            put(s)
        start=time.monotonic()
        sampler.start(start)
        contended=True
        progress("Sustained contended workload started (600 seconds)")
        while time.monotonic()-start<WINDOW:
            if sampler.error:
                raise RuntimeError("Telemetry failed: "+sampler.error)
            if len(result["requests"])>=512:
                raise RuntimeError("Request bound reached")
            if owner.members()!=sampler.ids:
                raise RuntimeError("Owned process set changed")
            metrics=broker.scheduler.metrics()
            if not all(metrics[s]["queued"]>=1 for s in ("nexus","venture")):
                contended=False
                raise RuntimeError("Workload contention lost")
            r=broker.run_next()
            if r is None or r.status!="completed" or not r.output_tokens:
                raise RuntimeError("Native sustained request failed")
            s=pending.pop(r.ident)
            put(s)
            result["requests"].append({"id":r.ident,"swarm":s,"input_tokens":r.input_tokens,
                                       "output_tokens":r.output_tokens,"service_ns":r.service_ns})
            if len(result["requests"])%4==0:
                progress("Completed "+str(len(result["requests"]))+" requests; elapsed "+str(round(time.monotonic()-start))+"s")
        elapsed=time.monotonic()-start
        sampler.stop()
        if sampler.error:
            raise RuntimeError("Telemetry failed: "+sampler.error)
        owner.verify()
        if client.perf().generations!=before+len(result["requests"]):
            raise RuntimeError("Native generation count mismatch")
        metrics=broker.scheduler.metrics()
        result["elapsed_seconds"]=round(elapsed,3)
        result["scheduler_metrics"]=metrics
        result["assessment"]=assess(sampler.rows,metrics,elapsed,contended)
        if all(result["assessment"]["checks"].values()):
            result["status"]="stability_passed"
        else:
            result["reason"]="Sustained acceptance criteria failed"
    except Exception as exc:
        result["error_type"]=type(exc).__name__
        if isinstance(exc,RuntimeError):
            result["reason"]=str(exc)[:180]
    finally:
        if sampler is not None:
            try:
                sampler.stop()
            except Exception:
                result["status"]="failed"
                result["telemetry_cleanup"]="uncertain"
            result["samples"]=list(sampler.rows)
        if owner.process is not None:
            progress("Verifying owned job shutdown")
            try:
                if broker is None:
                    owner.stop()
                else:
                    broker.shutdown(local_qualification=True)
                result["cleanup"]="verified"
            except Exception as exc:
                result["status"]="failed"
                result["cleanup"]="uncertain_lease_retained"
                result["cleanup_error_type"]=type(exc).__name__
        elif owner.lease.held:
            result["cleanup"]="unresolved_lease_retained"
        if client is not None:
            client.close()
    receipt=save_receipt(result)
    rows=result.pop("samples")
    requests=result.pop("requests")
    service=sum(r["service_ns"] for r in requests)
    return {**result,"receipt":receipt,"samples_recorded":len(rows),"requests_completed":len(requests),
            "effective_output_tokens_per_s":sum(r["output_tokens"] for r in requests)*1e9/service if service else None}

def main():
    p=argparse.ArgumentParser(description="AUREX native stability qualification")
    p.add_argument("--exe-sha",required=True)
    p.add_argument("--model-sha",required=True)
    p.add_argument("--approve-native-stability",action="store_true")
    a=p.parse_args()
    try:
        result=run(a.exe_sha,a.model_sha,approved=a.approve_native_stability)
    except Exception as exc:
        result={"status":"blocked","error_type":type(exc).__name__}
        if isinstance(exc,RuntimeError):
            result["reason"]=str(exc)[:180]
    print(json.dumps(result,indent=2,allow_nan=False))
    return 0 if result["status"]=="stability_passed" else 1

if __name__=="__main__":
    raise SystemExit(main())
