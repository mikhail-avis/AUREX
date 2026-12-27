"""Negative contracts for the existing event ledger. No model, network or grant."""
from unittest import TestCase
from unittest.mock import patch
import test_engineering
from aurex import core, engineering, research_operation as research
from aurex.engineering import Engineering
from aurex.experiments import Experiments
from aurex.handoff_review import review_research_handoff


class DependencyTests(TestCase):
    def setUp(self):
        t = self.case = test_engineering.EngineeringTests()
        self.addCleanup(t.doCleanups)
        t.setUp()
        self.book, self.eid, self.queue = t.book, t.eid, t.queue
        self.op = research.Research(t.eid, "worker", 1)

    def append(self, item):
        with self.book._db() as db:
            row = self.book._owned(db, self.eid, "worker")
            self.queue._save(db, row, item, item["updated"])

    def resolved(self):
        t = self.case
        rid = t.file()["id"]
        t.build(rid)
        self.queue.advance(self.eid, rid, "resolved", "5"*64)
        return rid

    def test_transitive_revocation_denies_advisory(self):
        a = dict(id="a", dependencies=[], state="revoked", proof="x")
        b = dict(id="b", dependencies=["a"], state="resolved", proof="y")
        c = dict(id="c", dependencies=["b"], state="queued")
        items = {"a": a, "b": b, "c": c}
        with patch.object(engineering, "_healthy", side_effect=lambda r: r["state"] == "resolved"):
            with self.assertRaises(core.Denied):
                self.queue._dependencies(c, items, 1000)
            a["state"] = "resolved"
            self.queue._dependencies(c, items, 1000)
            a["dependencies"] = ["c"]
            with self.assertRaises(core.Denied):
                self.queue._dependencies(c, items, 1000)

    def test_legacy_resolution_is_readable_but_cannot_resume(self):
        request = self.case.file()
        self.append(dict(request, state="resolved", proof="5"*64, receipts={"resolved": "5"*64}))
        self.assertEqual(self.queue.get(self.eid, request["id"])["state"], "resolved")
        with patch.object(engineering, "_deployment", return_value="5"*64), self.assertRaises(core.Denied):
            self.queue.resume(self.eid, "worker")

    def later_return(self, duplicate=False):
        with patch.object(core, "scan", side_effect=core.SourceError("offline")):
            research.execute(self.book, self.op)
        with patch.object(engineering, "_deployment", return_value="5"*64):
            if duplicate:
                self.append(self.case.file())
            self.resolved()
            if duplicate:
                with self.assertRaises(core.Denied):
                    self.queue.resume(self.eid, "worker")
                # Recreate the former unsafe history to retain the review regression.
                op = research.Research(self.eid, "worker", 2)
                source = research.PERMISSION + ".new-0.observed-0"
                digest = research._receipt(op, "completed", source, [0, 0])
                with self.book._db() as db:
                    row = self.book._owned(db, self.eid, "worker")
                    row = self.book._change(db, row, "cooldown", row["updated"], "nexus_reviewed")
                    self.case.clock.return_value += 61
                    now = self.case.clock.return_value
                    row = self.book._change(db, row, "running", now, source=research.PERMISSION)
                    self.book._change(db, row, "completed", now, "completed", source, digest)
                return op, digest
            self.queue.resume(self.eid, "worker")
            with patch.object(core, "scan") as scan, self.assertRaises(core.Denied):
                research.execute(self.book, research.Research(self.eid, "worker", 2))
            scan.assert_not_called()
            self.case.clock.return_value += 61
            op = research.Research(self.eid, "worker", 2)
            with patch.object(core, "fetch_leads", return_value=[]):
                row = research.execute(self.book, op)
        return op, row["digest"]

    def test_duplicate_later_engineering_event_denied_on_review(self):
        op, digest = self.later_return(duplicate=True)
        with self.assertRaises(core.Denied):
            review_research_handoff(Experiments(self.case.reg), op, digest)

    def test_valid_later_engineering_resume(self):
        op, digest = self.later_return()
        result = review_research_handoff(Experiments(self.case.reg), op, digest)
        self.assertEqual(result.attempt, 2)
        self.assertEqual(result.original_deadline, self.case.job["deadline"])

    def test_engineering_contract_cannot_change_before_resume(self):
        with patch.object(engineering, "_deployment", return_value="5"*64):
            rid = self.resolved()
            item = self.queue.get(self.eid, rid)
            item.pop("experiment_state")
            self.append(dict(item, dependencies=[rid]))
            with self.assertRaises(core.Denied):
                self.queue.resume(self.eid, "worker")
        self.assertEqual(self.book.recover()["state"], "engineering")

    def test_review_carries_request_and_budget_without_grant(self):
        op, digest = self.later_return()
        result = review_research_handoff(Experiments(self.case.reg), op, digest)
        history = self.book.history(self.eid)
        import json
        ids = {json.loads(e["source"])["id"] for e in history if e["state"] == "engineering"}
        self.assertEqual(set(result.request_ids), ids)
        self.assertEqual(result.reservation_sha256, history[0]["digest"])
        self.assertEqual((result.original_seconds, result.max_attempts), (900, 2))
        self.assertEqual(result.permission, research.PERMISSION)
