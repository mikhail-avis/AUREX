"""Offline integration of the primary ledger, scanner gate and operation receipts."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from aurex import core
from aurex.controller import Registry
from aurex.experiments import Experiments
from aurex.research_operation import Research, execute


class ResearchTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        reg = Registry(Path(tmp.name) / "hypotheses.sqlite")
        self.book = Experiments(reg)
        self.job = self.book.reserve(reg.add("Review open bounties")["id"],
                                     "worker1", "Observe at least one lead", seconds=3600)
        self.op = Research(self.job["id"], "worker1", 1)
        fake = patch.object(core, "fetch_leads", return_value=[])
        self.fetch = fake.start()
        self.addCleanup(fake.stop)

    def test_completed_observation_is_not_revenue_or_replayable(self):
        result = execute(self.book, self.op)
        self.assertEqual(result["state"], "completed")
        self.assertIn("observed-0", result["source"])
        self.assertIsNone(result["actual_profit_cents"])
        self.assertEqual(self.book.history(self.job["id"])[-1]["digest"], result["digest"])
        with self.assertRaises(core.Denied):
            execute(self.book, self.op)
        self.fetch.assert_called_once()

    def test_invalid_or_unowned_never_dispatches(self):
        for invalid in ({"operation": "spend"}, Research("bad", "worker1", 1),
                        Research(self.job["id"], "worker1", True)):
            with self.assertRaises(ValueError):
                execute(self.book, invalid)
        for owner, attempt in (("other", 1), ("worker1", 2)):
            with self.assertRaises(core.Denied):
                execute(self.book, Research(self.job["id"], owner, attempt))
        self.fetch.assert_not_called()
        self.assertEqual(self.book.recover()["attempt"], 0)

    def test_permission_denial_suspends_before_start(self):
        with patch.object(core, "authorize", side_effect=core.Denied):
            with self.assertRaises(core.Denied):
                execute(self.book, self.op)
        self.assertEqual(self.book.recover()["state"], "reserved")
        self.fetch.assert_not_called()

    def test_dependency_failure_respects_provider_window(self):
        self.fetch.side_effect = core.Deferred(950)
        result = execute(self.book, self.op)
        self.assertEqual(result["state"], "cooldown")
        with patch("time.time", return_value=result["updated"]+90):
            with self.assertRaises(core.Deferred):
                execute(self.book, Research(self.job["id"], "worker1", 2))
        self.assertEqual(self.book.recover()["attempt"], 1)
        self.fetch.assert_called_once()

    def test_unexpected_error_quarantines_without_logging_payload(self):
        self.fetch.side_effect = RuntimeError("private payload")
        row = execute(self.book, self.op)
        self.assertEqual(row["state"], "quarantined")
        self.assertNotIn("private payload", repr(self.book.history(self.job["id"])))
        with self.assertRaises(core.Denied):
            execute(self.book, self.op)
        self.fetch.assert_called_once()

    def test_insufficient_time_does_not_consume_attempt(self):
        with patch("time.time", return_value=self.job["deadline"]-1):
            with self.assertRaises(core.Denied):
                execute(self.book, self.op)
        self.fetch.assert_not_called()
        self.assertEqual(self.book.recover()["attempt"], 0)
