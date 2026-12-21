"""Review, held history and reversible operation contracts for the scanner."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from aurex import core, stage_evidence
from aurex.controller import Registry
from aurex.engineering import Engineering, _encode, _sha
from aurex.experiments import Experiments
from stage_fixture import StageFixture


class ReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.registry = Registry(Path(tmp.name) / "hypotheses.sqlite")
        self.book = Experiments(self.registry)
        self.queue = Engineering(self.book)
        self.eid = self.book.reserve(self.registry.add("Review")["id"], "worker",
                                     "Check scanner")["id"]
        request = self.queue.submit(self.eid, "worker", capability="research.github_bounties",
                                    operation="scan", requirements="Restore research adapter",
                                    criteria="Use the exact registered adapter", evidence="b"*64)
        self.rid = request["id"]
        self.fixture = StageFixture(self)
        for stage in ("scoped", "built", "measured"):
            self.item = self.fixture.advance(self.queue, self.eid, self.rid, stage)

    def review(self, **changes):
        args = self.fixture.signed(self.item, "verified", **changes)
        return self.queue.advance(self.eid, self.rid, "verified", **args)

    def test_verdict_labels_alone_insufficient(self):
        artifact = dict(decision="accepted", security="passed",
                        measurement=self.item["receipts"]["measured"])
        message = _encode(stage_evidence.statement(self.item, "verified", artifact))
        envelope = dict(artifact=artifact, signature=self.fixture.key.sign(message.encode()).hex())
        with self.assertRaises(core.Denied):
            self.queue.advance(self.eid, self.rid, "verified", _sha(message),
                               evidence=_encode(envelope).encode(), candidate=self.fixture.data)

    def test_duplicate_resolution_after_revocation_is_held(self):
        self.review()
        args = self.eid, self.rid, "resolved", "a"*64
        with patch("aurex.engineering._deployment", return_value="a"*64):
            self.queue.advance(*args)
        with patch("aurex.engineering._deployment", return_value=None), self.assertRaises(core.Denied):
            self.queue.advance(*args)

    def test_unrelated_and_incomplete_checks_refused(self):
        report = self.fixture.review(self.item)
        checks = report["checks"]
        for change in (dict(builder=self.fixture.reviewer), dict(reviewer=self.fixture.builder),
                       dict(build="0"*64), dict(checks={}),
                       dict(checks={**checks, "criteria_sha256":"f"*64}),
                       dict(checks={**checks, "test_receipt":"0"*64}),
                       dict(checks={**checks, "permission":"write"}),
                       dict(checks={**checks, "rollback":"install"})):
            with self.assertRaises(core.Denied):
                self.review(**change)
        self.assertEqual(self.queue.get(self.eid, self.rid)["state"], "measured")

    def test_reviewer_cannot_match_builder_or_authorize_deployment(self):
        fixture = self.fixture
        prior = self.item["attestations"]["built"]["envelope"]["artifact"]
        self.assertNotEqual(prior["builder"], fixture.reviewer)
        with self.assertRaises(core.Denied):
            self.review(reviewer=prior["builder"])
        verified = self.review()
        self.assertEqual(verified["state"], "verified")
        with self.assertRaises(core.Denied):
            self.queue.resume(self.eid, "worker")

    def test_rejection_reopen_keeps_history_and_no_dispatch(self):
        before = self.book.history(self.eid)
        self.queue.advance(self.eid, self.rid, "rejected", "c"*64)
        reopened = Experiments(self.registry)
        self.assertEqual(reopened.history(self.eid)[:-1], before)
        self.assertEqual(Engineering(reopened).get(self.eid, self.rid)["state"], "rejected")
        with self.assertRaises(core.Denied):
            self.review()
        with self.assertRaises(core.Denied):
            reopened.start(self.eid, "worker")

    def test_old_verified_snapshot_is_readable_but_cannot_resolve(self):
        with self.book._db() as db:
            row, items = self.queue._load(db, self.eid)
            old = items[self.rid]
            old.pop("attestations")
            old.update(state="verified", verified_at=old["updated"], proof="4"*64)
            old["receipts"]["verified"] = old["proof"]
            self.queue._save(db, row, old, old["updated"])
        before = self.book.history(self.eid)
        reopened = Engineering(Experiments(self.registry))
        self.assertEqual(reopened.get(self.eid, self.rid)["state"], "verified")
        with patch("aurex.engineering._deployment", return_value="a"*64), self.assertRaises(core.Denied):
            reopened.advance(self.eid, self.rid, "resolved", "a"*64)
        self.assertEqual(self.book.history(self.eid), before)
