from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from aurex import core, research_operation as research
from aurex.controller import Registry
from aurex.experiments import Experiments
from aurex.handoff_review import review_research_handoff
from aurex.research_operation import Research, execute


class ReturnedHandoffTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.registry = Registry(Path(folder.name) / "hypotheses.sqlite")
        self.book = Experiments(self.registry)
        self.job = self.book.reserve(self.registry.add("Review existing tasks")["id"],
                                     "worker1", "Observe at least one lead", seconds=900)
        self.op = Research(self.job["id"], "worker1", 1)

    def test_restart_read_does_not_dispatch_change_history_or_extend_budget(self):
        with patch.object(core, "fetch_leads", return_value=[]) as fetch:
            row = execute(self.book, self.op)
            initial = self.book.history(self.op.experiment)
            first = review_research_handoff(self.book, self.op, row["digest"])
            reopened = Experiments(self.registry)
            second = review_research_handoff(reopened, self.op, row["digest"])
            with self.assertRaises(core.Denied):
                execute(reopened, self.op)
        fetch.assert_called_once()
        self.assertEqual(first, second)
        self.assertEqual(first.original_deadline, self.job["deadline"])
        self.assertEqual(reopened.history(self.op.experiment), initial)

    def test_wrong_attempt_owner_or_digest_is_denied(self):
        with patch.object(core, "fetch_leads", return_value=[]):
            row = execute(self.book, self.op)
        for operation, digest in ((Research(self.op.experiment,"worker1",2), row["digest"]),
                                  (Research(self.op.experiment,"worker2",1), row["digest"]),
                                  (self.op, "0"*64)):
            with self.subTest(operation=operation), self.assertRaises(core.Denied):
                review_research_handoff(self.book, operation, digest)

    def test_generic_return_is_not_typed_evidence(self):
        self.book.start(self.op.experiment, self.op.worker)
        row=self.book.finish(self.op.experiment,self.op.worker,1,"completed",
                             "research.github_bounties.new-0.observed-0","a"*64)
        with self.assertRaises(core.Denied):
            review_research_handoff(self.book, self.op, row["digest"])

    def test_return_after_original_deadline_cannot_qualify(self):
        self.book._start(self.op.experiment,self.op.worker,1)
        with patch("time.time",return_value=self.job["deadline"]+1):
            row=self.book._finish(self.op.experiment,self.op.worker,1,"completed",
                                  "research.github_bounties.new-0.observed-0","a"*64,research=True)
            with self.assertRaises(core.Denied):
                review_research_handoff(self.book,self.op,row["digest"])

    def test_deadline_must_match_original_reservation(self):
        with patch.object(core, "fetch_leads", return_value=[]):
            row = execute(self.book, self.op)
        for delta in (600, -60):
            with self.subTest(delta=delta):
                with self.book._db() as db:
                    db.execute("UPDATE experiments SET deadline=? WHERE id=?",
                               (self.job["deadline"] + delta, self.op.experiment))
                with self.assertRaises(core.Denied):
                    review_research_handoff(self.book, self.op, row["digest"])

    def test_other_completed_experiment_cannot_supply_this_receipt(self):
        with patch.object(core, "fetch_leads", return_value=[]):
            row = execute(self.book, self.op)
            other = self.book.reserve(self.registry.add("Second task")["id"],
                                      "worker1", "Another observation", seconds=900)
            op = Research(other["id"], "worker1", 1)
            with patch.object(core.Store, "status", return_value={"next_at": 0}):
                second = execute(self.book, op)
        self.assertNotEqual(row["digest"], second["digest"])
        with self.assertRaises(core.Denied):
            review_research_handoff(self.book, op, row["digest"])

    def test_duplicate_origin_and_unbacked_resume_are_denied(self):
        for outcome in (None, "nexus_reviewed"):
            with self.subTest(outcome=outcome):
                folder = TemporaryDirectory()
                self.addCleanup(folder.cleanup)
                registry = Registry(Path(folder.name) / "hypotheses.sqlite")
                book = Experiments(registry)
                job = book.reserve(registry.add("Another task")["id"], "worker1", "Observe leads")
                with book._db() as db:
                    row = book._owned(db, job["id"], "worker1")
                    book._change(db, row, "reserved", row["updated"], outcome)
                op = Research(job["id"], "worker1", 1)
                with patch.object(core, "scan") as scanner, self.assertRaises(core.Denied):
                    execute(book, op)
                scanner.assert_not_called()
                # Historical invalid dispatches must also fail retrospective review.
                source = research.PERMISSION + ".new-0.observed-0"
                digest = research._receipt(op, "completed", source, [0, 0])
                with book._db() as db:
                    row = book._owned(db, op.experiment, op.worker)
                    row = book._change(db, row, "running", row["updated"], source=research.PERMISSION)
                    result = book._change(db, row, "completed", row["updated"], "completed", source, digest)
                with self.assertRaises(core.Denied):
                    review_research_handoff(book, op, result["digest"])

    def test_completed_after_engineering_resume_keeps_the_original_budget(self):
        from test_engineering import EngineeringTests
        case = EngineeringTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        rid = case.file()["id"]
        case.build(rid)
        case.clock.return_value += 10
        with patch("aurex.engineering._deployment", return_value="5"*64):
            case.queue.advance(case.eid, rid, "resolved", "5"*64)
            case.queue.resume(case.eid, "worker")
            op = Research(case.eid, "worker", 1)
            with patch.object(core, "fetch_leads", return_value=[]) as fetch:
                row = execute(case.book, op)
            fetch.assert_called_once()
        original = case.book.history(case.eid)
        with patch.object(core, "scan", side_effect=AssertionError("dispatch")), patch.object(
                core, "authorize", side_effect=AssertionError("authority")):
            review = review_research_handoff(Experiments(case.reg), op, row["digest"])
            self.assertEqual(review.original_deadline, case.job["deadline"])
            self.assertEqual(case.book.history(case.eid), original)
        with case.book._db() as db:
            db.execute("UPDATE experiments SET deadline=deadline+10 WHERE id=?", (case.eid,))
        with self.assertRaises(core.Denied):
            review_research_handoff(case.book, op, row["digest"])
