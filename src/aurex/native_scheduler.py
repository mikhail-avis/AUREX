"""Opt-in native scheduler qualification; never enables production."""
import argparse
import json
import os
from pathlib import Path
import tempfile

import httpx

from .core import check_state_path
from .inference.broker import Broker
from .inference.kobold import BASE, Kobold
from .inference.ownership import NativeSpec, WindowsOwner
from .inference.recovery import Journal
from .inference.scheduler import QueueRejected, Request, Scheduler
from .native_recovery import calibration, require
from .qualification import _select, inventory

FIRST = Request("scheduler-qualification-nexus", "nexus", "AUREX qualification: reply with one color.", 16)
SECOND = Request("scheduler-qualification-venture", "venture", "AUREX qualification: reply with one number.", 16)


def qualification_broker(owner, backend, directory):
    """Use only the private state directory allocated by this qualification."""
    directory = Path(directory).absolute()
    check_state_path(directory)
    require(directory.is_dir(), "Qualification state directory missing")
    journal = Journal(directory / "broker.sqlite")
    scheduler = Scheduler(state_path=directory / "scheduler.sqlite")
    return Broker(owner, backend, journal, qualification_only=True, scheduler=scheduler)


def _completed(broker, request):
    before = broker.backend.perf().generations
    result = broker.run_next()
    require(result is not None and result.ident == request.ident and
            result.status == "completed", "Unexpected native scheduler result")
    require(broker.backend.perf().generations == before + 1, "Unexpected generation count")
    return {"input_tokens": result.input_tokens, "output_tokens": result.output_tokens,
            "service_ns": result.service_ns}


def first_session(broker):
    baseline = broker.scheduler.metrics()
    require(all(row[k] == 0 for row in baseline.values()
                for k in ("completed", "rejected", "queued", "input_tokens", "output_tokens", "service_ns")),
            "Qualification state is not fresh")
    broker.submit(FIRST)
    usage = _completed(broker, FIRST)
    broker.submit(SECOND)
    checkpoint = broker.scheduler.metrics()
    require(checkpoint["nexus"]["completed"] == 1 and checkpoint["venture"]["queued"] == 1 and
            all(checkpoint["nexus"][k] == v for k, v in usage.items()), "Invalid first checkpoint")
    return checkpoint


def second_session(broker, checkpoint):
    require(broker.journal.state()["phase"] == "ready", "Existing journal hold; no dispatch")
    require(broker.scheduler.metrics() == checkpoint, "Restart changed queue or accounting")
    for request in (FIRST, SECOND):
        try:
            broker.submit(request)
        except QueueRejected:
            pass
        else:
            raise RuntimeError("Duplicate request admitted after restart")
    usage = _completed(broker, SECOND)
    require(broker.run_next() is None, "Unexpected pending request after resume")
    after = broker.scheduler.metrics()
    require(after["nexus"] == checkpoint["nexus"] and after["venture"]["completed"] == 1 and
            after["venture"]["queued"] == 0 and all(after["venture"][k] == v for k, v in usage.items()),
            "Restart lost or repeated measured usage")
    return after


def _owned_session(spec, directory, action, result, label):
    owner = WindowsOwner(spec)
    owner._inspect()
    broker = client = None
    try:
        owner.start(local_qualification=True)
        with httpx.Client(base_url=BASE, trust_env=False, follow_redirects=False, timeout=5) as probe:
            denied = probe.post("/api/extra/tokencount", json={"prompt": "AUREX auth check"})
            require(denied.status_code in (401, 403), "Native authentication check failed")
        client = Kobold(owner.key)
        broker = qualification_broker(owner, client, directory)
        require(client.context() == owner.spec.context, "Native context mismatch")
        calibration(broker, client)
        return action(broker)
    finally:
        try:
            if owner.process is not None:
                if broker is None:
                    owner.stop()
                else:
                    broker.shutdown(local_qualification=True)
            require(owner.process is None and not owner.lease.held, "Owned cleanup not verified")
            result[label] = "verified"
        except Exception:
            result[label] = "uncertain_lease_retained"
            raise
        finally:
            if client is not None:
                client.close()


def run(exe_sha, model_sha, *, approved=False):
    require(approved is True, "Explicit local scheduler qualification approval required")
    info = inventory()
    require(info["platform"] == "win32" and not info["inspection_errors"] and not info["competitors"]
            and not info["listeners"] and not info.get("unresolved_lease") and info["dependencies"].get("pywin32")
            and info["memory"]["available"] >= 3 * 1024**3, "Native scheduler preflight blocked")
    spec = NativeSpec(_select(info["assets"]["executables"], exe_sha), exe_sha,
                      _select(info["assets"]["models"], model_sha), model_sha, context=4096, gpu_layers=20)
    temp_root = Path(tempfile.gettempdir()).absolute()
    check_state_path(temp_root)
    directory = Path(tempfile.mkdtemp(prefix="aurex-scheduler-qualification-", dir=temp_root))
    result = {"schema": "aurex-scheduler-qualification-v1", "status": "failed",
              "production_enabled": False, "scratch": str(directory),
              "assets": {"executable_sha256": exe_sha, "model_sha256": model_sha},
              "first_cleanup": "not_started", "second_cleanup": "not_started"}
    try:
        checkpoint = _owned_session(spec, directory, first_session, result, "first_cleanup")
        result["checkpoint"] = checkpoint
        result["resumed"] = _owned_session(
            spec, directory, lambda broker: second_session(broker, checkpoint), result, "second_cleanup")
        result["status"] = "scheduler_passed"
    except Exception as exc:
        result["error_type"] = type(exc).__name__
        if type(exc) is RuntimeError:
            result["reason"] = str(exc)[:180]
    path = directory / "receipt.json"
    check_state_path(path)
    with path.open("xb") as handle:
        handle.write(json.dumps(result, allow_nan=False, sort_keys=True, indent=2).encode("utf-8"))
        handle.flush()
        os.fsync(handle.fileno())
    return result


def main():
    parser = argparse.ArgumentParser(description="AUREX persistent native scheduler qualification")
    parser.add_argument("--exe-sha", required=True)
    parser.add_argument("--model-sha", required=True)
    parser.add_argument("--approve-native-scheduler", action="store_true")
    args = parser.parse_args()
    try:
        result = run(args.exe_sha, args.model_sha, approved=args.approve_native_scheduler)
    except Exception as exc:
        result = {"status": "blocked", "error_type": type(exc).__name__}
        if type(exc) is RuntimeError:
            result["reason"] = str(exc)[:180]
    print(json.dumps(result, allow_nan=False, indent=2))
    return 0 if result["status"] == "scheduler_passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
