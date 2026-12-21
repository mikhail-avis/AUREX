"""Explicit local Windows qualification; no automatic activation."""
import argparse
import hashlib
import importlib.metadata as md
import json
import os
from pathlib import Path
import shutil
import sys
import time

from .core import check_state_path
from .inference.ownership import ROOT, NativeSpec, WindowsOwner, discover, COMPETITORS, HEX, verified_secure_system
from .inference.kobold import Kobold, BASE, PORT
from .inference.broker import Broker
from .inference.recovery import Journal
from .inference.scheduler import Request

def digest_file(path):
    path=Path(path)
    check_state_path(path)
    with path.open("rb") as f:
        a=os.fstat(f.fileno())
        digest=hashlib.file_digest(f,"sha256").hexdigest()
        b=os.fstat(f.fileno())
    if (a.st_size,a.st_mtime_ns)!=(b.st_size,b.st_mtime_ns):
        raise RuntimeError("Asset changed while hashing")
    return {"path":str(path),"bytes":a.st_size,"sha256":digest}

def dependencies():
    result={}
    for package in ("psutil","pywin32","httpx","crewai","langgraph","langgraph-checkpoint-sqlite"):
        try: result[package]=md.version(package)
        except md.PackageNotFoundError: result[package]=None
    return result

def inventory():
    """Only AUREX asset filenames, bounded relevant process inventory, no secrets."""
    result={"schema":"aurex-native-inventory-v1","platform":sys.platform,
            "python":sys.version.split()[0],"dependencies":dependencies(),
            "assets":{},"competitors":[],"inspection_errors":0,
            "reserved_port":PORT,"listeners":[],"verified_protected_processes":[]}
    found=discover([ROOT])
    for kind,paths in found.items():
        if len(paths)>8: raise RuntimeError("Too many candidate assets")
        result["assets"][kind]=[digest_file(p) for p in paths]
    if result["dependencies"]["psutil"] is None:
        result["inspection_errors"]+=1
        return result
    import psutil
    for proc in psutil.process_iter(["pid","name"]):
        try:
            name=proc.info["name"]
            if not name:
                if verified_secure_system(proc.pid):
                    result["verified_protected_processes"].append({"pid":proc.pid,"name":"Secure System"})
                else:
                    result["inspection_errors"]+=1
                continue
            if COMPETITORS.search(name):
                result["competitors"].append({"pid":proc.pid,"name":name})
            elif name.lower().startswith(("python","node")):
                if any(COMPETITORS.search(a) for a in proc.cmdline()[1:]):
                    result["competitors"].append({"pid":proc.pid,"name":name})
        except psutil.NoSuchProcess: continue
        except psutil.Error: result["inspection_errors"]+=1
    try:
        result["listeners"]=[{"pid":c.pid,"port":c.laddr.port}
            for c in psutil.net_connections(kind="tcp")
            if c.status==psutil.CONN_LISTEN and c.laddr.port==PORT]
    except psutil.Error: result["inspection_errors"]+=1
    memory=psutil.virtual_memory()
    disk=shutil.disk_usage(ROOT)
    result["memory"]={"total":memory.total,"available":memory.available}
    result["disk_free_bytes"]=disk.free
    result["unresolved_lease"]=(ROOT/"workspace"/"state-aurex"/"inference"/"resident.lease").exists()
    return result

def _select(rows,expected):
    if type(expected) is not str or not HEX.fullmatch(expected):
        raise RuntimeError("Approved asset SHA256 required")
    matches=[x for x in rows if x["sha256"]==expected]
    if len(matches)!=1: raise RuntimeError("Approved asset missing or ambiguous")
    return Path(matches[0]["path"])

def _resource(owner):
    import psutil
    owner.verify()
    memory=psutil.virtual_memory()
    page=psutil.swap_memory()
    ids=owner.members()
    rss=sum(psutil.Process(pid).memory_info().rss for pid in ids)
    owner.verify()
    return {"available_ram_bytes":memory.available,"total_ram_bytes":memory.total,
            "pagefile_used_bytes":page.used,"resident_bytes":rss,"owned_process_count":len(ids)}

def progress(message):
    print(time.strftime("%H:%M:%S")+" AUREX "+message,file=sys.stderr,flush=True)


def smoke(exe_sha,model_sha,*,approved=False):
    """First native gate: owned residency, auth, calibration, bounded sequential work.
    Does not claim GPU/paging stability or fault injection acceptance.
    """
    if approved is not True: raise RuntimeError("Local native execution approval required")
    progress("Verifying assets and process inventory")
    info=inventory()
    if (info["platform"]!="win32" or info["inspection_errors"] or info["competitors"]
            or info["listeners"] or info.get("unresolved_lease")):
        raise RuntimeError("Native inventory or exclusive ownership preflight blocked")
    if not info["dependencies"].get("pywin32"):
        raise RuntimeError("Existing pywin32 dependency unavailable")
    if info["memory"]["available"]<3*1024**3:
        raise RuntimeError("Insufficient available memory for qualification")
    executable=_select(info["assets"]["executables"],exe_sha)
    model=_select(info["assets"]["models"],model_sha)
    spec=NativeSpec(executable,exe_sha,model,model_sha,context=4096,gpu_layers=20)
    owner=WindowsOwner(spec)
    owner._inspect() # fail before acquiring a lease on a known competing process
    journal_path=ROOT/"workspace"/"state-aurex"/"inference"/"native-qualification.sqlite"
    journal=Journal(journal_path)
    if journal.state()["phase"] not in ("ready","terminated"):
        raise RuntimeError("Unresolved previous native journal")
    result={"schema":"aurex-native-smoke-v1","status":"failed",
            "asset_sha256":{"executable":exe_sha,"model":model_sha},
            "dependencies":info["dependencies"],"requests":[],"cleanup":"not_started",
            "gpu_stability":"not_run","fault_recovery":"not_run",
            "production_enabled":False}
    broker=None
    client=None
    try:
        start=time.monotonic()
        progress("Starting owned Windows job")
        owner.start(local_qualification=True)
        progress("Owned server listener verified")
        result["startup_seconds"]=round(time.monotonic()-start,3)
        result["cleanup"]="required"
        import httpx
        # Negative native authentication check; no generation or credentials.
        with httpx.Client(base_url=BASE,trust_env=False,follow_redirects=False,timeout=5.0) as probe:
            denied=probe.post("/api/extra/tokencount",json={"prompt":"AUREX auth check"})
            if denied.status_code not in (401,403):
                raise RuntimeError("Native tokenizer authentication not enforced")
        client=Kobold(owner.key)
        broker=Broker(owner,client,journal)
        result["native_identity"]=list(client.identity())
        result["native_context"]=client.context()
        if result["native_context"]!=spec.context:
            raise RuntimeError("Unexpected native context")
        progress("Native token calibration")
        cal=broker.calibrate(local_qualification=True)
        result["calibration"]={"context":cal.context,"overhead":cal.overhead,"minimum_delta":cal.minimum_delta}
        result["resources_before"]=_resource(owner)
        for i in range(4):
            broker.submit(Request("native-smoke-"+str(i),"nexus" if i%2==0 else "venture",
                "AUREX local qualification "+str(i)+": one two three four five six.",16))
        before=client.perf().generations
        for i in range(4):
            progress("Sequential request "+str(i+1)+"/4")
            r=broker.run_next()
            if r is None or r.status!="completed":
                raise RuntimeError("Native request did not complete")
            result["requests"].append({"id":r.ident,"input_tokens":r.input_tokens,
                "output_tokens":r.output_tokens,"service_ns":r.service_ns})
            if _resource(owner)["available_ram_bytes"]<1024**3:
                raise RuntimeError("Low memory; abort qualification")
        if client.perf().generations!=before+4:
            raise RuntimeError("Unexpected native generation count")
        # Admission rejection uses real native tokenizer; no generation expected.
        progress("Native oversized-context rejection")
        before=client.perf().generations
        broker.submit(Request("native-oversized","venture"," token"*5000,16))
        rejected=broker.run_next()
        if rejected is None or rejected.status!="rejected" or client.perf().generations!=before:
            raise RuntimeError("Native oversize rejection failed")
        result["oversize_rejection"]="passed"
        result["resources_after"]=_resource(owner)
        result["scheduler_metrics"]=broker.scheduler.metrics()
        result["status"]="smoke_passed"
    except Exception as exc:
        result["error_type"]=type(exc).__name__
        # Bounded own exception text only, not backend response, prompt or key.
        if isinstance(exc,RuntimeError): result["reason"]=str(exc)[:160]
    finally:
        if owner.process is not None:
            progress("Verifying owned job shutdown")
            try:
                if broker is not None: broker.shutdown(local_qualification=True)
                else: owner.stop()
                result["cleanup"]="verified"
            except Exception as exc:
                result["cleanup"]="uncertain_lease_retained"
                result["cleanup_error_type"]=type(exc).__name__
                result["status"]="failed"
        elif owner.lease.held:
            result["cleanup"]="unresolved_lease_retained"
            result["status"]="failed"
        if client is not None: client.close()
    return result

def reconcile():
    import psutil
    info=inventory()
    if info["inspection_errors"] or info["competitors"] or info["listeners"]:
        raise RuntimeError("Recovery preflight blocked")
    root=ROOT/"workspace"/"state-aurex"/"inference"
    lease=root/"resident.lease"
    check_state_path(lease)
    if not lease.is_file() or lease.stat().st_size!=32 or psutil.boot_time()<=lease.stat().st_mtime+5:
        raise RuntimeError("Verified Windows restart after lease creation required")
    journal=root/"native-qualification.sqlite"
    if not journal.is_file() or Journal(journal).state()["phase"] not in ("ready","terminated"):
        raise RuntimeError("Unresolved journal; retain lease")
    with lease.open("rb") as f: token=f.read(33)
    if len(token)!=32 or any(c not in b"0123456789abcdef" for c in token):
        raise RuntimeError("Unknown lease format")
    target=root/("retired-"+hashlib.sha256(token).hexdigest()+".lease")
    check_state_path(target)
    if target.exists(): raise RuntimeError("Archive exists")
    lease.rename(target)
    return {"status":"lease_archived","archive":str(target)}

def main(argv=None):
    parser=argparse.ArgumentParser(description="AUREX local native qualification; no production")
    sub=parser.add_subparsers(dest="operation",required=True)
    sub.add_parser("inventory")
    sub.add_parser("reconcile-after-restart")
    run=sub.add_parser("smoke")
    run.add_argument("--exe-sha",required=True)
    run.add_argument("--model-sha",required=True)
    run.add_argument("--approve-native-smoke",action="store_true")
    args=parser.parse_args(argv)
    try:
        if args.operation=="inventory": result=inventory()
        elif args.operation=="reconcile-after-restart": result=reconcile()
        else: result=smoke(args.exe_sha,args.model_sha,approved=args.approve_native_smoke)
        print(json.dumps(result,ensure_ascii=True,indent=2))
        return 0 if args.operation!="smoke" or result["status"]=="smoke_passed" else 1
    except Exception as exc:
        print(json.dumps({"status":"blocked","error_type":type(exc).__name__,
            "reason":str(exc)[:160]}))
        return 2

if __name__=="__main__":
    raise SystemExit(main())
