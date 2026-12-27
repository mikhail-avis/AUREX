"""P2.5: typed retry evidence, current authority and time budget, offline only."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from aurex import core, research_operation as research
from aurex.controller import Registry
from aurex.experiments import Experiments
from aurex.handoff_review import review_research_handoff


class RetryBoundaryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        clock = patch("time.time", return_value=1000)
        self.now = clock.start()
        self.addCleanup(clock.stop)
        self.registry = Registry(Path(tmp.name) / "hypotheses.sqlite")
        self.book = Experiments(self.registry)
        job = self.book.reserve(self.registry.add("Observe leads")["id"], "worker", "Read", attempts=3)
        self.eid = job["id"]
        self.first = research.Research(self.eid, "worker", 1)
        self.second = research.Research(self.eid, "worker", 2)
        scan = patch.object(core, "scan", return_value=dict(new_leads=0, observed_leads=0,
                            classification="unverified_leads", actual_profit_cents=None))
        self.scan = scan.start()
        self.addCleanup(scan.stop)

    def denied(self, op):
        prior = self.book.history(self.eid)
        with self.assertRaises(core.Denied):
            research.execute(Experiments(self.registry), op)
        self.scan.assert_not_called()
        self.assertEqual(prior, self.book.history(self.eid))

    def wrong_receipt(self):
        self.book._start(self.eid, "worker", 1)
        source = research.PERMISSION + ".source_error"
        foreign = research.Research(self.eid, "other", 1)
        digest = research._receipt(foreign, "unavailable", source, None)
        self.book._finish(self.eid, "worker", 1, "unavailable", source, digest, research=True)
        self.now.return_value += 61

    def test_foreign_retry_receipt_cannot_dispatch_after_reopen(self):
        self.wrong_receipt()
        self.denied(self.second)

    def test_generic_attempt_cannot_become_research_evidence(self):
        self.book.start(self.eid, "worker")
        self.book.finish(self.eid, "worker", 1, "unavailable", "generic", "a"*64)
        self.now.return_value += 61
        self.denied(self.second)

    def test_historical_foreign_retry_cannot_support_valid_final_receipt(self):
        self.wrong_receipt()
        # Recreate an old completed journal through append-only transitions.
        source = research.PERMISSION + ".new-0.observed-0"
        digest = research._receipt(self.second, "completed", source, [0, 0])
        with self.book._db() as db:
            row = self.book._owned(db, self.eid, "worker")
            row = self.book._change(db, row, "running", 1061, source=research.PERMISSION)
            self.book._change(db, row, "completed", 1061, "completed", source, digest)
        before = self.book.history(self.eid)
        with self.assertRaises(core.Denied):
            review_research_handoff(Experiments(self.registry), self.second, digest)
        self.assertEqual(before, self.book.history(self.eid))

    def test_extended_deadline_denied_before_dispatch(self):
        with self.book._db() as db:
            db.execute("UPDATE experiments SET deadline=deadline+300 WHERE id=?", (self.eid,))
        self.now.return_value = 1910
        self.denied(self.first)

    def test_revocation_during_admission_does_not_consume_attempt(self):
        with patch.object(core, "authorize", side_effect=[True, False]):
            self.denied(self.first)

    def test_valid_third_attempt_preserves_original_deadline(self):
        with patch.object(core, "scan", side_effect=core.SourceError("offline")):
            for op in (self.first, self.second):
                research.execute(Experiments(self.registry), op)
                self.now.return_value += 61
        third = research.Research(self.eid, "worker", 3)
        result = research.execute(Experiments(self.registry), third)
        review = review_research_handoff(Experiments(self.registry), third, result["digest"])
        self.assertEqual((review.attempt, review.original_deadline), (3, 1900))
        with self.assertRaises(core.Denied):
            research.execute(Experiments(self.registry), third)
        self.scan.assert_called_once()

    def test_stale_cooldown_projection_denied_before_dispatch(self):
        with patch.object(core, "scan", side_effect=core.SourceError("offline")):
            research.execute(self.book, self.first)
        with self.book._db() as db:
            db.execute("UPDATE experiments SET digest=? WHERE id=?", ("b"*64, self.eid))
        self.now.return_value += 61
        self.denied(self.second)

    def test_rewriting_both_budget_fields_cannot_extend_reservation(self):
        with self.book._db() as db:
            db.execute("UPDATE experiments SET seconds=seconds+300,deadline=deadline+300")
        self.denied(self.first)

    def test_rewritten_attempt_limit_denied(self):
        with self.book._db() as db:
            db.execute("UPDATE experiments SET max_attempts=2")
        self.denied(self.first)

    def test_rewritten_task_scope_denied(self):
        with self.book._db() as db:
            db.execute("UPDATE experiments SET criterion='Different task'")
        self.denied(self.first)

    def test_unbound_legacy_record_readable_but_not_authority(self):
        import uuid
        other = uuid.uuid4().hex
        self.book.cancel(self.eid, "worker")
        with self.book._db() as db:
            db.execute("""INSERT INTO experiments VALUES(?,?,?,?,?,?,?,1,'reserved',0,?,NULL,NULL,NULL)""",
                       (other, uuid.uuid4().hex, "worker", "Read", 2, 900, 1900, 1000))
            self.book._append(db, other)
        self.assertEqual(Experiments(self.registry).recover()["id"], other)
        with self.assertRaises(core.Denied):
            research.execute(self.book, research.Research(other, "worker", 1))
        self.scan.assert_not_called()
        self.assertEqual(len(self.book.history(other)), 1)

    def test_no_unbacked_resume_before_scan(self):
        with self.book._db() as db:
            row = self.book._owned(db, self.eid, "worker")
            self.book._change(db, row, "reserved", 1000, "nexus_reviewed")
        self.denied(self.first)

    def test_supervisor_reports_only_reviewed_typed_return(self):
        from aurex.venture_selection import OWNER, RESEARCH_CRITERION
        from aurex.venture_loop import operational_step, _checkpoint
        self.book.cancel(self.eid, "worker")
        store = core.Store(self.book.path.with_name("opportunities.sqlite"))
        row = self.book.reserve(self.registry.add("Observe next task")["id"], OWNER, RESEARCH_CRITERION)
        with patch("aurex.capabilities.healthy", return_value=True):
            outcome = operational_step(store, self.book, expected=_checkpoint(row))
            replay = operational_step(store, Experiments(self.registry), expected=_checkpoint(row))
        self.assertEqual(outcome["status"], "research_returned")
        self.assertEqual(replay["status"], "held")
        self.scan.assert_called_once()
        report = outcome["experiment"]["handoff"]
        self.assertEqual(report["experiment_id"], row["id"])
        self.assertEqual(report["reservation_sha256"], row["digest"])
        self.assertEqual(report["evidence_sha256"], outcome["experiment"]["digest"])
        self.assertFalse(outcome["commercial_execution_enabled"])

    def test_review_rejection_cannot_report_success_or_replay(self):
        from aurex.venture_selection import OWNER, RESEARCH_CRITERION
        from aurex.venture_loop import operational_step, _checkpoint
        self.book.cancel(self.eid, "worker")
        store = core.Store(self.book.path.with_name("opportunities.sqlite"))
        row = self.book.reserve(self.registry.add("Inspect issue")["id"], OWNER, RESEARCH_CRITERION)
        with patch("aurex.capabilities.healthy", return_value=True), \
                patch("aurex.handoff_review.review_research_handoff", side_effect=core.Denied):
            for _ in range(2):
                result = operational_step(store, Experiments(self.registry), expected=_checkpoint(row))
                self.assertEqual(result["status"], "held")
        self.scan.assert_called_once()
