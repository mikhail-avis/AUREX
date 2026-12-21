"""Recovery must never dispatch, infer income or trust a caller-supplied result."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from aurex import core
from aurex.controller import Registry
from aurex.experiments import Experiments
from aurex.research_operation import Research, execute, reconcile


class ReconciliationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        reg = Registry(Path(tmp.name) / "hypotheses.sqlite")
        self.book = Experiments(reg)
        self.row = self.book.reserve(reg.add("Check issues")["id"], "w", "Find a lead")
        self.other = reg.add("Alternative")["id"]
        self.op = Research(self.row["id"], "w", 1)
        stub = patch.object(core, "fetch_leads", side_effect=RuntimeError)
        self.fetch = stub.start()
        self.addCleanup(stub.stop)

    def test_interrupted_read_closes_failed_on_explicit_review_only(self):
        row = execute(self.book, self.op)
        self.assertIsNone(self.book.next_candidate())
        reopened = Experiments(self.book.registry)
        result = reconcile(reopened, self.op, row["digest"])
        self.assertEqual(result["state"], "failed")
        self.assertIsNone(result["actual_profit_cents"])
        self.assertEqual(reopened.next_candidate()["id"], self.other)
        with self.assertRaises(core.Denied):
            execute(reopened, self.op)
        self.fetch.assert_called_once()

    def test_wrong_identity_or_receipt_retains_primary(self):
        row = execute(self.book, self.op)
        for worker, attempt, digest in (("other", 1, row["digest"]), ("w", 2, row["digest"]),
                                        ("w", 1, "a"*64), ("w", True, row["digest"])):
            with self.assertRaises((core.Denied, ValueError)):
                reconcile(self.book, Research(self.op.experiment, worker, attempt), digest)
        self.assertEqual(self.book.recover(), row)

    def test_untyped_receipt_cannot_impersonate_a_scan(self):
        self.book.start(self.op.experiment, "w")
        digest = "a"*64
        self.book.finish(self.op.experiment, "w", 1, "uncertain",
                         "research.github_bounties.interrupted", digest)
        with self.assertRaises(core.Denied):
            reconcile(self.book, self.op, digest)
        self.assertIsNone(self.book.next_candidate())

    def test_cancellation_during_fetch_preserves_late_receipt(self):
        def cancel(*args):
            self.book.cancel(self.op.experiment, "w")
            return []
        self.fetch.side_effect = cancel
        row = execute(self.book, self.op)
        self.assertEqual(row["state"], "quarantined")
        self.assertEqual(reconcile(self.book, self.op, row["digest"])["state"], "cancelled")
        self.assertEqual([r["state"] for r in self.book.history(self.op.experiment)],
                         ["reserved", "running", "quarantined", "quarantined", "cancelled"])

    def test_expired_scan_with_return_is_never_a_success(self):
        with patch("time.time", return_value=self.row["updated"]) as clock:
            def delayed(*args):
                clock.return_value = self.row["deadline"]
                self.book.recover()
                return []
            self.fetch.side_effect = delayed
            row = execute(self.book, self.op)
            self.assertEqual(reconcile(self.book, self.op, row["digest"])["state"], "expired")

    def test_concurrent_review_appends_once(self):
        row = execute(self.book, self.op)
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda _: reconcile(self.book, self.op, row["digest"]), range(2)))
        self.assertEqual(results[0], results[1])
        self.assertEqual(len(self.book.history(self.op.experiment)), 4)

    def test_missing_receipt_and_generic_finish_blocked(self):
        def crash(*args):
            with self.assertRaises(core.Denied):
                self.book.finish(self.op.experiment, "w", 1, "completed", "other", "a"*64)
            raise KeyboardInterrupt
        self.fetch.side_effect = crash
        with self.assertRaises(KeyboardInterrupt):
            execute(self.book, self.op)
        with patch("time.time", return_value=self.row["deadline"]):
            self.assertEqual(self.book.recover()["state"], "quarantined")
            with self.assertRaises(core.Denied):
                reconcile(self.book, self.op, "a"*64)
        self.assertIsNone(self.book.next_candidate())

    def test_receipt_mutation_is_refused(self):
        row = execute(self.book, self.op)
        with sqlite3.connect(self.book.path) as db:
            db.execute("UPDATE experiments SET digest=?", ("a"*64,))
        db.close()
        with self.assertRaises(core.Denied):
            reconcile(self.book, self.op, "a"*64)
        self.assertEqual(self.book.history(self.op.experiment)[-1]["digest"], row["digest"])
