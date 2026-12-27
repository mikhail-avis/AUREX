"""Offline contracts for Venture's durable primary. No provider or model calls."""
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from aurex.controller import Registry
from aurex.core import Denied
from aurex.experiments import Experiments


class ExperimentTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.registry = Registry(Path(tmp.name) / "hypotheses.sqlite")
        self.a = self.registry.add("First", scores={"speed": 100})["id"]
        self.b = self.registry.add("Second")["id"]
        self.book = Experiments(self.registry)
        clock = patch("aurex.experiments.time.time", return_value=1000)
        self.clock = clock.start()
        self.addCleanup(clock.stop)

    def reserve(self, hypothesis=None, owner="worker1", **kw):
        return self.book.reserve(hypothesis or self.a, owner, "Find one matching public issue", **kw)

    def test_rank_is_advisory_and_duplicate_reserve_is_safe(self):
        self.assertEqual(self.book.next_candidate()["id"], self.a)
        row = self.reserve(self.b)
        self.assertEqual(row, self.reserve(self.b))
        self.assertIsNone(self.book.next_candidate())
        self.assertFalse(row["executable"])
        self.assertIsNone(row["actual_profit_cents"])
        with self.assertRaises(Denied):
            self.reserve(self.b, attempts=1)
        with self.assertRaises(Denied):
            self.reserve()

    def test_atomic_competing_connections(self):
        def claim(h):
            try:
                return self.reserve(h)["id"]
            except Denied:
                return None
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(bool(x) for x in pool.map(claim, [self.a, self.b])), 1)

    def test_invalid_limits_identity_and_owner(self):
        for args in ({"attempts": True}, {"attempts": 0}, {"attempts": 4},
                     {"seconds": 0}, {"seconds": 3601}, {"seconds": 1.5}):
            with self.assertRaises(ValueError):
                self.reserve(**args)
        with self.assertRaises(Denied):
            self.reserve("f"*64)
        row = self.reserve()
        with self.assertRaises(Denied):
            self.book.start(row["id"], "worker2")
        with self.assertRaises(Denied):
            self.book.finish(row["id"], "worker1", 1, "completed", "provider", "a"*64)

    def test_restart_expired_unstarted_releases(self):
        row = self.reserve(seconds=30)
        self.clock.return_value = 1030
        reopened = Experiments(self.registry)
        self.assertEqual(reopened.recover()["state"], "expired")
        self.assertIsNone(reopened.recover())
        self.assertEqual(reopened.next_candidate()["id"], self.b)
        with self.assertRaises(Denied):
            reopened.start(row["id"], "worker1")
        self.reserve(self.b)


    def test_recovery_does_not_restore_a_shifted_deadline(self):
        row = self.reserve(seconds=30)
        with closing(sqlite3.connect(self.book.path)) as db, db:
            db.execute("UPDATE experiments SET deadline=? WHERE id=?", (1090, row["id"]))
        self.clock.return_value = 1030
        reopened = Experiments(self.registry)
        with self.assertRaises(Denied):
            reopened.recover()
        with self.assertRaises(Denied):
            reopened.start(row["id"], "worker1")
        self.assertEqual([e["state"] for e in reopened.history(row["id"])], ["reserved"])
        self.assertIsNone(reopened.next_candidate())

    def test_recovery_does_not_replay_a_lagging_active_snapshot(self):
        row = self.reserve()
        eid = row["id"]
        self.book.start(eid, "worker1")
        with closing(sqlite3.connect(self.book.path)) as db, db:
            db.execute("UPDATE experiments SET state='reserved', attempt=0 WHERE id=?", (eid,))
        reopened = Experiments(self.registry)
        with self.assertRaises(Denied):
            reopened.recover()
        with self.assertRaises(Denied):
            reopened.start(eid, "worker1")
        self.assertEqual([e["state"] for e in reopened.history(eid)], ["reserved", "running"])
        self.assertIsNone(reopened.next_candidate())

    def test_completion_does_not_accept_a_shifted_deadline_after_reopen(self):
        eid = self.reserve(seconds=30)["id"]
        self.book.start(eid, "worker1")
        with closing(sqlite3.connect(self.book.path)) as db, db:
            db.execute("UPDATE experiments SET deadline=? WHERE id=?", (1090, eid))
        self.clock.return_value = 1030
        reopened = Experiments(self.registry)
        with self.assertRaises(Denied):
            reopened.finish(eid, "worker1", 1, "completed", "provider", "b"*64)
        self.assertEqual([e["state"] for e in reopened.history(eid)], ["reserved", "running"])
        self.assertIsNone(reopened.next_candidate())

    def test_inflight_expiry_quarantines_without_replay(self):
        eid = self.reserve(seconds=30)["id"]
        self.book.start(eid, "worker1")
        reopened = Experiments(self.registry)
        self.assertEqual(reopened.recover()["state"], "running")
        self.clock.return_value = 1031
        self.assertEqual(reopened.recover()["state"], "quarantined")
        self.assertEqual(reopened.recover()["state"], "quarantined")
        with self.assertRaises(Denied):
            reopened.cancel(eid, "worker1")
        with self.assertRaises(Denied):
            reopened.start(eid, "worker1")
        with self.assertRaises(Denied):
            self.reserve(self.b)

    def test_cancellation_and_rejection(self):
        eid = self.reserve()["id"]
        self.assertEqual(self.book.cancel(eid, "worker1"), self.book.cancel(eid, "worker1"))
        self.assertEqual(self.book.history(eid)[-1]["state"], "cancelled")
        second = self.reserve(self.b)["id"]
        self.book.cancel(second, "worker1", reject=True)
        self.assertIsNone(self.book.next_candidate())

    def test_inflight_cancel_never_frees_primary(self):
        eid = self.reserve()["id"]
        self.book.start(eid, "worker1")
        self.assertEqual(self.book.cancel(eid, "worker1")["state"], "quarantined")
        self.assertIsNone(self.book.next_candidate())

    def test_single_dispatch_and_exact_receipt_replay(self):
        eid = self.reserve()["id"]
        self.book.start(eid, "worker1")
        with self.assertRaises(Denied):
            self.book.start(eid, "worker1")
        args = (eid, "worker1", 1, "completed", "research.github_bounties")
        with self.assertRaises(ValueError):
            self.book.finish(*args, "invalid")
        row = self.book.finish(*args, "b"*64)
        self.assertEqual(self.book.finish(*args, "b"*64), row)
        with self.assertRaises(Denied):
            self.book.finish(*args, "c"*64)
        self.assertEqual(len(self.book.history(eid)), 3)
        self.assertIsNone(row["actual_profit_cents"])
        self.assertEqual(self.book.next_candidate()["id"], self.b)

    def test_retry_cooldown_stale_receipt_and_exhaustion(self):
        eid = self.reserve(attempts=2)["id"]
        for i in (1, 2):
            self.assertEqual(self.book.start(eid, "worker1")["attempt"], i)
            if i == 2:
                with self.assertRaises(Denied):
                    self.book.finish(eid, "worker1", 1, "completed", "provider", "b"*64)
            row = self.book.finish(eid, "worker1", i, "unavailable", "provider", "a"*64)
            self.assertEqual(row["state"], "cooldown" if i == 1 else "failed")
            with self.assertRaises(Denied):
                self.book.start(eid, "worker1")
            self.clock.return_value += 60

    def test_ambiguous_outcome_holds_slot(self):
        eid = self.reserve()["id"]
        self.book.start(eid, "worker1")
        row = self.book.finish(eid, "worker1", 1, "uncertain", "provider", "a"*64)
        self.assertEqual(row["state"], "quarantined")
        self.assertIsNone(self.book.next_candidate())

    def test_protected_history_and_schema(self):
        eid = self.reserve()["id"]
        with closing(sqlite3.connect(self.book.path)) as db:
            for sql in ("DELETE FROM events", "UPDATE events SET state='completed'"):
                with self.assertRaises(sqlite3.DatabaseError):
                    db.execute(sql)
                db.rollback()
            db.execute("CREATE TABLE foreign_data (id INTEGER)")
        with self.assertRaises(Denied):
            self.book.history(eid)
        self.assertEqual(len(self.registry.ranked()), 2)

    def test_transaction_rolls_back_on_history_failure(self):
        eid = self.reserve()["id"]
        with patch.object(self.book, "_append", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.book.start(eid, "worker1")
        self.assertEqual(self.book.recover()["state"], "reserved")
        self.assertEqual(self.book.start(eid, "worker1")["attempt"], 1)
