"""Independent inspection of registered scanner integrity. No execution authority."""
from pathlib import Path
import time
import uuid

from . import build_identity, capabilities, core
from .checkpoints import _checkpoint_saver
from .engineering import _encode, _sha

THREAD = "aurex-nexus-integrity-v1"
CONFIG = {"configurable": {"thread_id": THREAD, "checkpoint_ns": ""}}
MAX_EVENTS = 256


def _observation():
    spec = capabilities.lookup("research.github_bounties", "scan", "1.0.3")
    observed = {}
    mismatches = []
    expected_sources = dict(spec.sources)
    for name, expected in spec.sources:
        observed[name] = capabilities._source_digest(name)
        if observed[name] != expected:
            mismatches.append(name)
    finding = "registered_bytes"
    if mismatches:
        line_endings_only = True
        for name in mismatches:
            path = Path(capabilities.__file__).with_name(name)
            core.check_state_path(path)
            raw = build_identity.read_file(path)
            if build_identity.digest(raw) != observed[name]:
                raise core.Denied("Changed Nexus input")
            if build_identity.digest(raw.replace(b"\r\n", b"\n")) != expected_sources[name]:
                line_endings_only = False
        finding = "exact_line_ending_drift" if line_endings_only else "unrecognized_drift"
    return dict(version=spec.version, expected=dict(spec.sources), observed=observed,
                mismatches=mismatches, finding=finding)


def _previous(saver):
    saved = saver.get_tuple(CONFIG)
    if saved is None:
        return None, None
    try:
        event = saved.checkpoint["channel_values"]["integrity"]
        task = event["task"]
        if (event["digest"] != _sha(_encode(task)) or task["owner"] != "Nexus"
                or task["permissions"] != ["inspect"] or task["deployment_verified"] is not False
                or task["state"] not in ("diagnosed", "source_restored")
                or task["evidence_digest"] != _sha(_encode(task["evidence"]))):
            raise core.Denied("Inconsistent Nexus event")
        return saved, task
    except (TypeError, ValueError, KeyError, RecursionError):
        raise core.Denied("Malformed Nexus event") from None


def inspect(store):
    """One confirmed observation per call. Reopen the shared saver under its own thread."""
    from langgraph.checkpoint.base import empty_checkpoint

    if type(store) is not core.Store:
        raise core.Denied("Expected scanner store")
    try:
        evidence = _observation()
        path = store.path.with_name("workflow.sqlite")
        if not evidence["mismatches"] and not path.exists():
            return dict(state="clear", deployment_verified=False)
        with _checkpoint_saver(path, store) as saver:
            saver.setup()
            saver.conn.execute("BEGIN IMMEDIATE")
            saved, old = _previous(saver)
            now = int(time.time())
            if old and now < old["updated"]:
                raise core.Denied("Nexus clock moved backwards")
            if evidence != _observation():
                raise core.Denied("Unstable scanner observation")
            if old and old["evidence"] == evidence:
                return old
            restored = not evidence["mismatches"]
            if restored and not old:
                return dict(state="clear", deployment_verified=False)
            # A confirmed change from formatting drift to unknown source bytes
            # warrants a new read-only diagnosis without waiting for the cooldown.
            escalated = (old is not None
                         and old["evidence"]["finding"] == "exact_line_ending_drift"
                         and evidence["finding"] == "unrecognized_drift")
            if old and not restored and not escalated and now - old["updated"] < 60:
                return dict(state="deferred", retry_at=old["updated"] + 60, deployment_verified=False)
            count = saver.conn.execute(
                "SELECT count(*) FROM checkpoints WHERE thread_id=? AND checkpoint_ns=''",
                (THREAD,)).fetchone()[0]
            if count >= MAX_EVENTS:
                raise core.Denied("Nexus inspection retention limit")
            task = dict(id=old["id"] if restored else uuid.uuid4().hex, owner="Nexus",
                        origin="scanner_integrity", role="Architect", priority=5,
                        objective="Classify scanner drift against registered source hashes.",
                        acceptance="Two identical local observations and an exact digest comparison.",
                        state="source_restored" if restored else "diagnosed",
                        finding=evidence["finding"], evidence=evidence, evidence_digest=_sha(_encode(evidence)),
                        previous=_sha(_encode(old)) if old else None, updated=now,
                        permissions=["inspect"], attempts=1, budget_aud=0, deployment_verified=False,
                        next_action="No action" if restored else "Independent review required")
            checkpoint = empty_checkpoint()
            if saved and checkpoint["id"] <= saved.checkpoint["id"]:
                raise core.Denied("Nonmonotonic Nexus checkpoint")
            checkpoint["channel_values"] = {"integrity": dict(task=task, digest=_sha(_encode(task)))}
            checkpoint["channel_versions"] = {"integrity": count+1}
            saver.put(saved.config if saved else CONFIG, checkpoint,
                      {"source": "update", "step": count}, {"integrity": count+1})
            return task
    except OSError:
        raise core.Denied("Scanner inspection unavailable") from None
