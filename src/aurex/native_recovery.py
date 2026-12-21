"""Locally approved native transport interruption and owned replacement tests."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import uuid
import time
import httpx
from .core import check_state_path
from .qualification import inventory, _select, progress, digest_file
from .inference.ownership import ROOT, NativeSpec, WindowsOwner
from .inference.kobold import Kobold, BASE
from .inference.broker import Broker
from .inference.recovery import Journal
from .inference.scheduler import Request
from .recovery_probe import FaultTransport, IDLE_FAULT, RESTART_FAULT, await_idle, await_started

GIB=1024**3

def require(condition,reason):
    if not condition: raise RuntimeError(reason)

def start_client(owner,journal):
    transport=FaultTransport()
    client=None
    try:
        with httpx.Client(base_url=BASE,trust_env=False,follow_redirects=False,timeout=5) as probe:
            denied=probe.post("/api/extra/tokencount",json={"prompt":"AUREX auth check"})
            require(denied.status_code in (401,403),"Native authentication check failed")
        client=Kobold(owner.key,transport=transport)
        broker=Broker(owner,client,journal)
        require(client.context()==owner.spec.context,"Native context mismatch")
        return client,broker,transport
    except BaseException:
        if client is not None: client.close()
        else: transport.close()
        raise

def calibration(broker,client):
    before=client.perf().generations
    cal=broker.calibrate(local_qualification=True)
    require(client.perf().generations==before+3,"Calibration generation count mismatch")
    return {"context":cal.context,"overhead":cal.overhead,"minimum_delta":cal.minimum_delta}

def fault(owner,broker,client,transport,journal,ident,held):
    owner.verify()
    before=client.perf().generations
    broker.submit(Request(ident,"nexus","AUREX qualification: list many short facts about arithmetic, in numbered order.",128))
    r=broker.run_next()
    require(r is not None and r.ident==ident and r.status=="quarantined" and r.text is None,
            "Interrupted request did not quarantine")
    require(ident in transport.timed_out and transport.sent.count(ident)==1,
            "Expected genuine native read timeout not observed")
    state=Journal(journal.path).state()
    require(state["phase"]=="quarantined" and state["request_id"]==ident and state["session"]==owner.session,
            "Durable quarantine identity mismatch")
    require(broker.calibration is None,"Calibration was not invalidated")
    broker.submit(Request(held,"venture","AUREX qualification: continue counting from one.",16))
    sent=list(transport.sent)
    require(broker.run_next() is None and transport.sent==sent and journal.state()==state,
            "Quarantine failed to block queued dispatch")
    return before

def complete(broker,client,ident):
    before=client.perf().generations
    r=broker.run_next()
    require(r is not None and r.ident==ident and r.status=="completed" and r.output_tokens>0,
            "Post-recovery request failed")
    require(client.perf().generations==before+1,"Post-recovery generation count mismatch")
    return {"id":ident,"input_tokens":r.input_tokens,"output_tokens":r.output_tokens,"service_ns":r.service_ns}

def receipt(result):
    root=ROOT/"workspace"/"state-aurex"/"inference"/"receipts"
    check_state_path(root);root.mkdir(parents=True,exist_ok=True);check_state_path(root)
    path=root/("recovery-"+uuid.uuid4().hex+".json")
    check_state_path(path)
    data=json.dumps(result,ensure_ascii=True,allow_nan=False,sort_keys=True,indent=2).encode("utf-8")
    with path.open("xb") as f:
        f.write(data);f.flush();os.fsync(f.fileno())
    return {"path":str(path),"sha256":hashlib.sha256(data).hexdigest()}

def run(exe_sha,model_sha,*,approved=False):
    require(approved is True,"Explicit local recovery approval required")
    progress("Verifying assets and exclusive ownership")
    info=inventory()
    require(info["platform"]=="win32" and not info["inspection_errors"] and not info["competitors"]
            and not info["listeners"] and not info.get("unresolved_lease") and info["dependencies"].get("pywin32")
            and info["memory"]["available"]>=3*GIB,"Native recovery preflight blocked")
    spec=NativeSpec(_select(info["assets"]["executables"],exe_sha),exe_sha,
                    _select(info["assets"]["models"],model_sha),model_sha,context=4096,gpu_layers=20)
    owner=WindowsOwner(spec)
    owner._inspect()
    journal=Journal(ROOT/"workspace"/"state-aurex"/"inference"/"native-qualification.sqlite")
    require(journal.state()["phase"] in ("ready","terminated"),"Unresolved prior journal")
    source=Path(__file__)
    result={"schema":"aurex-native-recovery-v1","status":"failed","production_enabled":False,
            "asset_sha256":{"executable":exe_sha,"model":model_sha},"dependencies":info["dependencies"],
            "sources":{p.name:digest_file(p)["sha256"] for p in (source,source.with_name("recovery_probe.py"))},
            "checks":{},"cleanup":"not_started","old_cleanup":"not_started"}
    checks=result["checks"]
    client=broker=transport=None
    stopping=False
    try:
        progress("Starting first owned native session")
        owner.start(local_qualification=True);result["cleanup"]="required"
        client,broker,transport=start_client(owner,journal)
        result["native_identity"]=list(client.identity())
        result["initial_calibration"]=calibration(broker,client)
        runtime=broker.runtime_identity()
        progress("Injecting real read timeout; verifying durable quarantine")
        before=fault(owner,broker,client,transport,journal,IDLE_FAULT,"recovery-held-idle")
        checks["idle_fault_quarantine"]=True
        progress("Waiting for same-session native idle proof")
        perf=await_idle(owner,client,before)
        result["interrupted_generation_count_delta"]=perf.generations-before
        broker.recover()
        require(journal.state()["phase"]=="ready" and broker.calibration is None and broker.runtime_identity()==runtime,
                "Same-session recovery identity mismatch")
        require(client.perf().generations==before+1,"Generation count changed during idle proof")
        checks["same_session_idle_recovery"]=True
        result["idle_recalibration"]=calibration(broker,client)
        result["idle_resumed_request"]=complete(broker,client,"recovery-held-idle")
        checks["same_session_resume"]=True
        progress("Injecting second timeout for owned termination")
        before=fault(owner,broker,client,transport,journal,RESTART_FAULT,"recovery-held-restart")
        checks["replacement_fault_quarantine"]=True
        result["pre_termination_native_state"]=await_started(owner,client,before)
        result["first_session_generations"]=list(transport.sent)
        old_session=owner.session
        stopping=True
        progress("Terminating only first owned job and verifying cleanup")
        broker.shutdown(local_qualification=True)
        result["old_cleanup"]="verified";result["cleanup"]="verified"
        require(not owner.lease.held and owner.process is None,"Owned cleanup incomplete")
        old=Journal(journal.path).state()
        require(old["phase"]=="terminated" and old["session"]==old_session and old["request_id"]==RESTART_FAULT,
                "Durable termination proof missing")
        owner._inspect()
        checks["verified_owned_termination"]=True
        client.close();client=broker=transport=None
        owner=WindowsOwner(spec)
        require(owner.session!=old_session,"Replacement session identity reused")
        stopping=False
        result["cleanup"]="not_started"
        progress("Starting fresh owned native session after verified termination")
        owner.start(local_qualification=True);result["cleanup"]="required"
        client,broker,transport=start_client(owner,journal)
        require(list(client.identity())==result["native_identity"],"Replacement native identity changed")
        require(broker.scheduler.metrics()["nexus"]["queued"]==broker.scheduler.metrics()["venture"]["queued"]==0,
                "Old queue replayed into replacement")
        result["replacement_calibration"]=calibration(broker,client)
        checks["fresh_session_recalibration"]=True
        broker.submit(Request("recovery-replacement","venture","AUREX qualification: continue counting from one.",16))
        result["replacement_resumed_request"]=complete(broker,client,"recovery-replacement")
        result["second_session_generations"]=list(transport.sent)
        require(IDLE_FAULT not in transport.sent and RESTART_FAULT not in transport.sent and
                "recovery-held-restart" not in transport.sent and journal.state()["phase"]=="ready",
                "Replay or unresolved journal after recovery")
        checks["replacement_resume_without_replay"]=True
        result["status"]="recovery_passed"
    except Exception as exc:
        result["error_type"]=type(exc).__name__
        if isinstance(exc,RuntimeError): result["reason"]=str(exc)[:180]
        if stopping and result["old_cleanup"]!="verified":
            result["old_cleanup"]="uncertain";result["cleanup"]="uncertain_lease_retained"
    finally:
        if not stopping and owner.process is not None:
            progress("Verifying final owned job shutdown")
            try:
                if broker is not None: broker.shutdown(local_qualification=True)
                else: owner.stop()
                result["cleanup"]="verified"
            except Exception as exc:
                result["status"]="failed";result["cleanup"]="uncertain_lease_retained"
                result["cleanup_error_type"]=type(exc).__name__
        elif owner.lease.held:
            result["status"]="failed";result["cleanup"]="unresolved_lease_retained"
        if client is not None: client.close()
    result["receipt"]=receipt(result)
    return result

def main():
    p=argparse.ArgumentParser(description="AUREX native interrupted inference qualification")
    p.add_argument("--exe-sha",required=True);p.add_argument("--model-sha",required=True)
    p.add_argument("--approve-native-recovery",action="store_true")
    a=p.parse_args()
    try: result=run(a.exe_sha,a.model_sha,approved=a.approve_native_recovery)
    except Exception as exc:
        result={"status":"blocked","error_type":type(exc).__name__}
        if isinstance(exc,RuntimeError): result["reason"]=str(exc)[:180]
    print(json.dumps(result,indent=2,allow_nan=False))
    return 0 if result["status"]=="recovery_passed" else 1

if __name__=="__main__":
    raise SystemExit(main())
