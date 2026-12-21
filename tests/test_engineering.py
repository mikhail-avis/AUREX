"""Offline Venture to Nexus contracts. No inference, deployment or provider calls."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from stage_fixture import StageFixture
import tempfile
import unittest
from unittest.mock import patch

from aurex.core import Denied
from aurex.controller import Registry
from aurex.experiments import Experiments
from aurex.engineering import Engineering
from aurex.inference.scheduler import Scheduler


class EngineeringTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        clock = patch("time.time", return_value=1000)
        self.clock = clock.start()
        self.addCleanup(clock.stop)
        self.reg = Registry(Path(tmp.name)/"hypotheses.sqlite")
        self.book = Experiments(self.reg)
        self.job = self.book.reserve(self.reg.add("Research issues")["id"], "worker", "Find lead")
        self.eid = self.job["id"]
        self.queue = Engineering(self.book)
        self.stages = StageFixture(self)
        self.spec = dict(capability="research.github_bounties", operation="scan",
                         requirements="Repair scanner", criteria="Offline fixture passes",
                         evidence="a"*64, priority=3)

    def file(self, **changes):
        return self.queue.submit(self.eid, "worker", **{**self.spec, **changes})

    def build(self, rid):
        for i, stage in enumerate(("scoped", "built", "measured", "verified"), 1):
            self.stages.advance(self.queue, self.eid, rid, stage)

    def test_restart_and_atomic_deduplication(self):
        with ThreadPoolExecutor(3) as pool:
            rows = list(pool.map(lambda _: self.file(), range(3)))
        self.assertEqual(rows, [rows[0]]*3)
        reopened = Engineering(Experiments(self.reg))
        self.assertEqual(reopened.pending(self.eid), [rows[0]])
        self.assertEqual(len(self.book.history(self.eid)), 2)
        self.assertEqual(self.book.recover()["state"], "engineering")
        with self.assertRaises(Denied):
            self.book.start(self.eid, "worker")
        with self.assertRaises(Denied):
            self.file(requirements="Conflict")

    def test_submission_rollback(self):
        with patch.object(self.book, "_append", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.file()
        self.assertEqual(self.book.recover()["state"], "reserved")
        self.assertEqual(self.queue.pending(self.eid), [])

    def test_strict_bounds_and_checkpoint(self):
        for change in (dict(priority=True), dict(priority=6), dict(criteria=""),
                       dict(requirements="x"*501), dict(evidence="url"), dict(capability="a b")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.file(**change)
        with self.assertRaises(Denied):
            self.queue.submit(self.eid, "other", **self.spec)
        self.book.start(self.eid, "worker")
        with self.assertRaises(Denied):
            self.file()

    def test_scheduler_uses_nexus_without_critical_escalation(self):
        rid = self.file()["id"]
        request = self.queue.advisory(self.eid, rid)
        scheduler = Scheduler()
        scheduler.put(request)
        self.assertEqual(request.swarm, "nexus")
        self.assertFalse(request.critical)
        self.assertEqual(self.queue.pending(self.eid)[0]["state"], "queued")

    def test_dependencies_priority_and_missing_references(self):
        a = self.file(priority=1)
        b = self.file(capability="adapter.second", dependencies=(a["id"],))
        c = self.file(capability="adapter.third", priority=5)
        self.assertEqual([r["id"] for r in self.queue.pending(self.eid)], [c["id"], a["id"], b["id"]])
        with self.assertRaises(Denied):
            self.stages.advance(self.queue, self.eid, b["id"], "scoped")
        with self.assertRaises(Denied):
            self.file(capability="missing", dependencies=("b"*32,))

    def test_unverified_deployment_cannot_resume(self):
        rid = self.file()["id"]
        with self.assertRaises(Denied):
            self.queue.advance(self.eid, rid, "verified", "4"*64)
        self.build(rid)
        with self.assertRaises(Denied):
            self.queue.advance(self.eid, rid, "resolved", "5"*64)
        with self.assertRaises(Denied):
            self.queue.resume(self.eid, "worker")
        self.assertIsNone(self.book.next_candidate())

    def test_fixture_verified_resume_rechecks_health(self):
        rid = self.file()["id"]
        self.build(rid)
        with patch("aurex.engineering._deployment", return_value="5"*64):
            self.queue.advance(self.eid, rid, "resolved", "5"*64)
        with self.assertRaises(Denied):
            self.queue.resume(self.eid, "worker")
        with patch("aurex.engineering._deployment", return_value="5"*64):
            with self.assertRaises(Denied):
                self.queue.resume(self.eid, "other")
            row = self.queue.resume(self.eid, "worker")
        self.assertEqual(row["state"], "reserved")
        self.assertEqual(row["deadline"], self.job["deadline"])
        self.assertEqual(row["attempt"], 0)
        self.assertFalse(row["executable"])
        self.assertEqual(self.queue.pending(self.eid), [])

    def test_expiry_and_cancellation_release_without_dispatch(self):
        rid = self.file()["id"]
        self.clock.return_value = self.job["deadline"]
        with self.assertRaises(Denied):
            self.queue.advance(self.eid, rid, "scoped", "1"*64)
        self.assertEqual(self.book.recover()["state"], "expired")
        self.assertEqual(self.queue.pending(self.eid), [])
        second = self.book.reserve(self.reg.add("Alternative")["id"], "worker", "Review")
        self.queue.submit(second["id"], "worker", **self.spec)
        self.assertEqual(self.book.cancel(second["id"], "worker")["state"], "cancelled")

    def test_retry_is_bounded_and_cannot_bypass_cooldown(self):
        rid = self.file()["id"]
        for n in range(3):
            self.stages.advance(self.queue, self.eid, rid, "scoped")
            row = self.queue.advance(self.eid, rid, "retry", str(n+4)*64)
            with self.assertRaises(Denied):
                self.stages.advance(self.queue, self.eid, rid, "scoped")
            self.clock.return_value += 60
        self.assertEqual(row["state"], "rejected")
        with self.assertRaises(Denied):
            self.queue.resume(self.eid, "worker")

    def test_rejection_and_duplicate_transition(self):
        rid = self.file()["id"]
        args = self.eid, rid, "rejected", "b"*64
        self.assertEqual(self.queue.advance(*args), self.queue.advance(*args))
        with self.assertRaises(Denied):
            self.queue.advance(self.eid, rid, "built", "c"*64)
        self.assertEqual(len(self.book.history(self.eid)), 3)
        self.assertEqual(self.book.cancel(self.eid, "worker", reject=True)["state"], "rejected")

    def test_missing_scanner_escalates_without_attempt_or_authority(self):
        from aurex.research_operation import Research, execute
        op = Research(self.eid, "worker", 1)
        with patch("aurex.core.fetch_leads", None):
            with patch("aurex.core.authorize", side_effect=Denied):
                with self.assertRaises(Denied):
                    execute(self.book, op)
            self.assertEqual(self.queue.pending(self.eid), [])
            with self.assertRaises(Denied):
                execute(self.book, op)
        req, = self.queue.pending(self.eid)
        self.assertEqual(req["operation"], "scan")
        self.assertEqual(req["attempt"], 0)
        self.assertEqual(req["capability"], self.spec["capability"])
        self.assertEqual(req["hypothesis"], self.job["hypothesis"])
        self.assertEqual(self.book.recover()["state"], "engineering")

    def test_revoked_deployment_cannot_resume(self):
        rid = self.file()["id"]
        self.build(rid)
        verified = self.queue.get(self.eid, rid)["proof"]
        with patch("aurex.engineering._deployment", return_value="5"*64):
            self.queue.advance(self.eid, rid, "resolved", "5"*64)
            self.queue.advance(self.eid, rid, "revoked", "6"*64)
            with self.assertRaises(Denied):
                self.queue.resume(self.eid, "worker")
        record = self.queue.get(self.eid, rid)
        self.assertEqual(record["receipts"]["verified"], verified)
        self.assertEqual(record["receipts"]["resolved"], "5"*64)
        self.assertEqual(record["state"], "revoked")

    def test_permission_checked_again_on_resume(self):
        rid = self.file()["id"]
        self.build(rid)
        with patch("aurex.engineering._deployment", return_value="5"*64):
            self.queue.advance(self.eid, rid, "resolved", "5"*64)
            with patch("aurex.core.authorize", return_value=False):
                with self.assertRaises(Denied):
                    self.queue.resume(self.eid, "worker")
        self.assertEqual(self.book.recover()["state"], "engineering")
