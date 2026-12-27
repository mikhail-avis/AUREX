"""Select one evidence-backed advisory primary using the existing reservation ledger."""
import re
import time

from . import core
from .checkpoints import _checkpoint_saver
from .targeted_research import Target, validate_target
from .experiments import Experiments, END
from .controller import MAX_ROWS
from .venture_feasibility import evaluate

OWNER = "venture-primary"
CRITERION = "Review the exact targeted issue and modeled feasibility before any operational action."
MAX_AGE = 86400
CHECKPOINT_PREFIX = "aurex-venture-primary-v1-"
MAX_CHECKPOINTS = 256


def _rank(task_id, candidates, now):
    ranked, seen = [], set()
    for item in candidates:
        if type(item) is not dict or set(item) != {"observation", "assumptions", "observed_at"}:
            raise ValueError("Invalid primary candidate")
        obs, clock = item["observation"], item["observed_at"]
        advice = evaluate(obs, task_id=task_id, assumptions=item["assumptions"])
        ident, url = obs["provider_id"], obs["url"]
        validate_target(Target(task_id, ident, url, obs["issue_number"], obs["lead_sha256"]))
        if (type(clock) is not int or not 0 <= clock <= now or ident in seen
                or type(obs["observation_sha256"]) is not str
                or not re.fullmatch(r"[0-9a-f]{64}", obs["observation_sha256"])):
            raise ValueError("Invalid, duplicate, or future evidence")
        seen.add(ident)
        scenario = advice["scenario"]
        evidence = core._digest([obs["receipt_sha256"], clock, item["assumptions"]])
        if now - clock <= MAX_AGE and scenario and scenario["eligible_for_review"] is True:
            ranked.append((-scenario["expected_net_cents_per_hour"], ident, evidence))
    return sorted(ranked)


def _checkpoint(book, task_id, candidates, ranked, now):
    """One immutable advisory selection per task, using the existing workflow saver."""
    from langgraph.checkpoint.base import empty_checkpoint

    path = book.path.with_name("workflow.sqlite")
    if not ranked and not path.exists():
        return ranked, False
    store = core.Store(book.path.with_name("opportunities.sqlite"))
    thread = CHECKPOINT_PREFIX + task_id
    config = {"configurable": {"thread_id": thread, "checkpoint_ns": ""}}
    proposed = sorted(candidates, key=lambda x: x["observation"]["provider_id"])
    with _checkpoint_saver(path, store) as saver:
        saver.setup()
        # Match Nexus's SQLite transaction boundary: read and publish under one
        # writer reservation. Never hold it across the experiment ledger write.
        saver.conn.execute("BEGIN IMMEDIATE")
        saved = saver.get_tuple(config)
        if saved is not None:
            try:
                envelope = saved.checkpoint["channel_values"]["primary_selection"]
                record = envelope["record"]
                if (set(envelope) != {"record", "digest"} or
                        set(record) != {"task_id", "saved_at", "candidates"} or
                        record["task_id"] != task_id or type(record["saved_at"]) is not int
                        or not 0 <= record["saved_at"] <= now or type(record["candidates"]) is not list
                        or not 1 <= len(record["candidates"]) <= 32
                        or envelope["digest"] != core._digest(record)):
                    raise ValueError("Invalid primary checkpoint")
                restored = record["candidates"]
                reranked = _rank(task_id, restored, now)
            except (TypeError, ValueError, KeyError, RecursionError):
                raise core.Denied("Invalid primary checkpoint") from None
            if proposed and core._digest(proposed) != core._digest(restored):
                return [], True
            return reranked, False
        if not ranked:
            return ranked, False
        count = saver.conn.execute(
            "SELECT count(*) FROM checkpoints WHERE checkpoint_ns='' AND thread_id GLOB ?",
            (CHECKPOINT_PREFIX + "*",)).fetchone()[0]
        if count >= MAX_CHECKPOINTS:
            raise core.Denied("Primary checkpoint retention limit")
        record = dict(task_id=task_id, saved_at=now, candidates=proposed)
        checkpoint = empty_checkpoint()
        checkpoint["channel_values"] = {
            "primary_selection": dict(record=record, digest=core._digest(record))}
        checkpoint["channel_versions"] = {"primary_selection": 1}
        saver.put(config, checkpoint, {"source":"update", "step":0}, {"primary_selection":1})
        return ranked, False


def select_primary(book, task_id, candidates=(), *, now=None):
    """Recover a task with no resupplied evidence, or preflight and stage new evidence."""
    if (type(book) is not Experiments or type(task_id) is not str
            or not re.fullmatch(r"[0-9a-f]{32}", task_id)
            or type(candidates) not in (tuple, list) or len(candidates) > 32):
        raise ValueError("Invalid primary selection inputs")
    now = int(time.time()) if now is None else now
    if type(now) is not int or now < 0:
        raise ValueError("Invalid observation clock")
    ranked = _rank(task_id, candidates, now)
    ranked, conflict = _checkpoint(book, task_id, candidates, ranked, now)
    alternatives = [ident for _, ident, _ in ranked]
    def result(status, experiment=None, primary=None):
        return dict(status=status,experiment=experiment,primary=primary,
                    alternatives=[i for i in alternatives if i!=primary],
                    executable=False,actual_profit_cents=None)

    def title(ident):
        return f"Venture advisory primary {task_id} issue {ident}"

    def method(binding):
        return "Review evidence " + binding

    def resolve(current):
        if current["owner"] != OWNER:
            return result("busy")
        stored = next((r for r in book.registry.ranked(limit=MAX_ROWS)
                       if r["id"] == current["hypothesis"]), None)
        if stored:
            for _, ident, binding in ranked:
                if (stored["title"], stored["method"], stored["origin"], stored["upfront_cents"]) == (
                        title(ident), method(binding), "research", 0):
                    return result("active",current,ident)
        return result("busy")

    if conflict:
        return result("busy")
    current = book.recover()
    if current and current["state"] not in END:
        return resolve(current)
    for _, ident, binding in ranked:
        row = book.registry.add(title(ident), method=method(binding),
                                origin="research", upfront_cents=0)
        if (row["title"], row["method"], row["origin"], row["upfront_cents"]) != (
                title(ident), method(binding), "research", 0):
            continue
        try:
            reservation = book.reserve(row["id"],OWNER,CRITERION,attempts=1,seconds=900)
        except core.Denied:
            active=book.recover()
            if active and active["state"] not in END:
                return resolve(active)
            raise
        if reservation["state"]=="reserved":
            return result("reserved",reservation,ident)
        if reservation["state"] not in END:
            return resolve(reservation)
    return result("no_eligible_primary")
