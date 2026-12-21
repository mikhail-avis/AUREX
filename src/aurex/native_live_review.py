"""Explicit local qualification of the live CrewAI/LangGraph advisory path."""
import argparse
import hashlib
import importlib.metadata as md
import json
import os
from pathlib import Path
import uuid
import httpx
from .core import check_state_path
from .qualification import inventory, _select, progress, digest_file
from .inference.ownership import ROOT, NativeSpec, WindowsOwner, OwnershipError, HELPER_SHA
from .inference.kobold import Kobold, BASE
from .inference.broker import Broker
from .inference.recovery import Journal
from .native_template import load_template
from .review import _load_crewai
from .job_diagnostics import capture
from .live_review import BrokerReviewer, qualification_flow, TEMPLATE_SHA

def require(condition,reason):
    if not condition: raise RuntimeError(reason)

def save(result):
    root=ROOT/"workspace"/"state-aurex"/"inference"/"receipts"
    check_state_path(root);root.mkdir(parents=True,exist_ok=True);check_state_path(root)
    path=root/("live-review-"+uuid.uuid4().hex+".json")
    check_state_path(path)
    data=json.dumps(result,ensure_ascii=True,allow_nan=False,sort_keys=True,indent=2).encode("utf-8")
    with path.open("xb") as f:
        f.write(data);f.flush();os.fsync(f.fileno())
    return {"path":str(path),"sha256":hashlib.sha256(data).hexdigest()}

def run(exe_sha,model_sha,*,approved=False):
    require(approved is True,"Explicit local live review approval required")
    progress("Verifying authenticated assets and exclusive ownership")
    info=inventory()
    require(info["platform"]=="win32" and not info["inspection_errors"] and not info["competitors"]
            and not info["listeners"] and not info.get("unresolved_lease") and info["dependencies"].get("pywin32")
            and info["memory"]["available"]>=3*1024**3,"Native live review preflight blocked")
    require(info["dependencies"]["crewai"]=="1.15.44" and info["dependencies"]["langgraph"]=="1.3.5"
            and info["dependencies"]["langgraph-checkpoint-sqlite"]=="3.2.0" and md.version("jinja2")=="3.1.6",
            "Framework or template dependency version not qualified")
    spec=NativeSpec(_select(info["assets"]["executables"],exe_sha),exe_sha,
                    _select(info["assets"]["models"],model_sha),model_sha,context=4096,gpu_layers=20)
    owner=WindowsOwner(spec)
    owner._inspect()
    journal=Journal(ROOT/"workspace"/"state-aurex"/"inference"/"native-qualification.sqlite")
    require(journal.state()["phase"] in ("ready","terminated"),"Unresolved prior journal")
    # Initialise actual framework under already-qualified private storage and tracing opt-out.
    progress("Initialising CrewAI qualification storage")
    _load_crewai()
    root=ROOT/"workspace"/"state-aurex"/"inference"/"live-review-runs"/uuid.uuid4().hex
    check_state_path(root);root.mkdir(parents=True,exist_ok=False);check_state_path(root)
    source=Path(__file__)
    result={"schema":"aurex-native-live-review-v1","status":"failed","production_enabled":False,
            "asset_sha256":{"executable":exe_sha,"model":model_sha},
            "dependencies":{**info["dependencies"],"jinja2":md.version("jinja2")},
            "sources":{p.name:digest_file(p)["sha256"] for p in (source,source.with_name("live_review.py"),source.with_name("job_diagnostics.py"),source.parent/"inference"/"ownership.py")},
            "source_kind":"synthetic_fixture","actual_profit_cents":None,
            "run_directory":str(root),"checks":{},"cleanup":"not_started","requests":[]}
    checks=result["checks"]
    client=broker=bridge=None
    try:
        progress("Starting single owned native model")
        owner.start(local_qualification=True)
        result["cleanup"]="required"
        owner.verify()
        members=len(owner.members())
        owner.verify()
        checks["startup_runtime_sealed"]=not owner.booting and 1<=members<=3
        require(checks["startup_runtime_sealed"],"Runtime ownership not sealed")
        result["startup_policy"]={"approved_helper_sha256":HELPER_SHA,
            "helper_observed_and_verified":bool(getattr(owner,"h",0)),
            "runtime_limit_verified":3,"runtime_members_observed":members}
        with httpx.Client(base_url=BASE,trust_env=False,follow_redirects=False,timeout=5) as probe:
            require(probe.post("/api/extra/tokencount",json={"prompt":"AUREX auth check"}).status_code in (401,403),
                    "Native authentication check failed")
        client=Kobold(owner.key);broker=Broker(owner,client,journal)
        identity=client.identity()
        require(identity[1]=="1.124.2" and client.context()==spec.context,"Native identity or context mismatch")
        result["native_identity"]=list(identity)
        template=load_template(owner,client)
        require(template.sha256==TEMPLATE_SHA,"Loaded template not the accepted Ornith identity")
        result["template_sha256"]=template.sha256
        checks["qualified_template_identity"]=True
        cal=broker.calibrate(local_qualification=True)
        result["calibration"]={"context":cal.context,"overhead":cal.overhead,"minimum_delta":cal.minimum_delta}
        bridge=BrokerReviewer(broker,template)
        before=client.perf().generations
        progress("Executing actual CrewAI Valuer inside checkpointed LangGraph workflow")
        flow=qualification_flow(root,bridge)
        result["workflow"]=flow
        checks["actual_framework_review"]=flow["eligible"]["status"]=="qualification_reviewed"
        review=flow["eligible"]["review"]
        checks["native_schema_validation"]=bool(review and not bridge.failed and 1<=len(bridge.records)<=2
            and review["calls"]==len(bridge.records)==bridge.attempts and all(r["schema_valid"] for r in bridge.records))
        checks["deterministic_valuation"]=flow["eligible"]["valuation"]["expected_net_cents"]==2250 and flow["eligible"]["valuation"]["expected_net_cents_per_hour"]==4500
        checks["ineligible_without_inference"]=flow["ineligible"]["status"]=="no_eligible_scenario" and flow["ineligible_no_review"]
        checks["durable_checkpoint_restore"]=flow["checkpoint_restored"]
        checks["no_commercial_authority"]=bool(review and review["qualification_only"] is True and review["executable"] is False
            and flow["eligible"]["actual_profit_cents"] is None and flow["ineligible"]["actual_profit_cents"] is None)
        checks["native_generation_reconciliation"]=client.perf().generations==before+len(bridge.records) and journal.state()["phase"]=="ready"
        checks["template_identity_stable"]=load_template(owner,client).sha256==TEMPLATE_SHA
        result["scheduler_metrics"]=broker.scheduler.metrics()
        if all(checks.values()): result["status"]="live_review_passed"
        else: result["reason"]="One or more native framework acceptance criteria failed"
    except Exception as exc:
        result["error_type"]=type(exc).__name__
        if isinstance(exc,RuntimeError): result["reason"]=str(exc)[:180]
        if isinstance(exc,OwnershipError) and str(exc)=="Unexpected job size":
            try: result["job_diagnostics"]=capture(owner,exc)
            except Exception as err: result["job_diagnostics"]={"error_type":type(err).__name__}
    finally:
        if bridge is not None: result["requests"]=bridge.records
        if owner.process is not None:
            progress("Verifying owned model shutdown")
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
    result["receipt"]=save(result)
    return result

def main():
    p=argparse.ArgumentParser(description="AUREX native CrewAI/LangGraph advisory qualification")
    p.add_argument("--exe-sha",required=True);p.add_argument("--model-sha",required=True)
    p.add_argument("--approve-native-live-review",action="store_true")
    a=p.parse_args()
    try: result=run(a.exe_sha,a.model_sha,approved=a.approve_native_live_review)
    except Exception as exc:
        result={"status":"blocked","error_type":type(exc).__name__}
        if isinstance(exc,RuntimeError): result["reason"]=str(exc)[:180]
    print(json.dumps(result,indent=2,allow_nan=False))
    return 0 if result["status"]=="live_review_passed" else 1

if __name__=="__main__":
    raise SystemExit(main())
