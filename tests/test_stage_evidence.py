"""P1.1 contracts against the actual experiment journal."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aurex.controller import Registry
from aurex.core import Denied
from aurex.engineering import Engineering
from aurex.experiments import Experiments


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.registry = Registry(Path(tmp.name) / "hypotheses.sqlite")
        self.book = Experiments(self.registry)
        self.queue = Engineering(self.book)
        self.eid = self.book.reserve(self.registry.add("Scanner repair")["id"],
                                     "worker", "Validate scanner")["id"]
        self.req = self.queue.submit(self.eid, "worker", capability="research.github_bounties",
                                     operation="scan", requirements="Repair scanner",
                                     criteria="Offline fixture passes", evidence="a"*64)
        self.rid = self.req["id"]

    def test_digest_without_artifact_cannot_scope(self):
        before = self.book.history(self.eid)
        with self.assertRaises(Denied):
            self.queue.advance(self.eid, self.rid, "scoped", "1"*64)
        self.assertEqual(self.book.history(self.eid), before)

    def legacy(self, state):
        # Historical snapshots are still readable, never fresh stage evidence.
        with self.book._db() as db:
            row, items = self.queue._load(db, self.eid)
            item = items[self.rid]
            receipts = {}
            for i, stage in enumerate(("scoped", "built", "measured", "verified"), 1):
                receipts[stage] = str(i)*64
                if stage == state:
                    break
            item.update(state=state, proof=receipts[state], receipts=receipts,
                        cycles=1, verified_at=item["updated"])
            self.queue._save(db, row, item, item["updated"])

    def test_no_measurement_without_tests(self):
        self.legacy("built")
        with self.assertRaises(Denied):
            self.queue.advance(self.eid, self.rid, "measured", "3"*64)
        self.assertEqual(self.queue.get(self.eid, self.rid)["state"], "built")

    def test_no_verification_without_independent_review(self):
        self.legacy("measured")
        with self.assertRaises(Denied):
            self.queue.advance(self.eid, self.rid, "verified", "4"*64)

    def test_legacy_claim_cannot_gain_new_resolution(self):
        self.legacy("verified")
        with patch("aurex.engineering._deployment", return_value="5"*64):
            with self.assertRaises(Denied):
                self.queue.advance(self.eid, self.rid, "resolved", "5"*64)
        self.assertEqual(Engineering(Experiments(self.registry)).get(
            self.eid, self.rid)["state"], "verified")

    def fixture(self):
        from stage_fixture import StageFixture
        return StageFixture(self)

    def test_cross_request_and_cycle_replay_refused(self):
        fixture = self.fixture()
        foreign = fixture.signed(dict(self.req, id="b"*32), "scoped")
        with self.assertRaises(Denied):
            self.queue.advance(self.eid, self.rid, "scoped", **foreign)
        args = fixture.signed(self.req, "scoped")
        scoped = self.queue.advance(self.eid, self.rid, "scoped", **args)
        stale = fixture.signed(scoped, "built")
        retry = self.queue.advance(self.eid, self.rid, "retry", "9"*64)
        with patch("time.time", return_value=retry["updated"]+61):
            fixture.advance(self.queue, self.eid, self.rid, "scoped")
            with self.assertRaises(Denied):
                self.queue.advance(self.eid, self.rid, "built", **stale)

    def test_swapped_candidate_and_skipped_test(self):
        fixture = self.fixture()
        scoped = fixture.advance(self.queue, self.eid, self.rid, "scoped")
        build = fixture.signed(scoped, "built")
        with self.assertRaises(Denied):
            self.queue.advance(self.eid, self.rid, "built", **{**build, "candidate":b"# different"})
        with self.assertRaises(Denied):
            self.queue.advance(self.eid, self.rid, "built", build["proof"])
        built = self.queue.advance(self.eid, self.rid, "built", **build)
        for changes in (dict(skipped=["skip"]), dict(failures=["failed"]), dict(tests_run=True), dict(exit_code=1)):
            with self.subTest(changes=changes), self.assertRaises(Denied):
                self.queue.advance(self.eid, self.rid, "measured",
                                   **fixture.signed(built, "measured", receipt={**fixture.result(), **changes}))
        self.assertEqual(self.queue.get(self.eid, self.rid)["state"], "built")

    def test_interruption_and_duplicate_after_reopen(self):
        fixture = self.fixture()
        args = fixture.signed(self.req, "scoped")
        with patch.object(self.book, "_append", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            self.queue.advance(self.eid, self.rid, "scoped", **args)
        self.assertEqual(self.queue.pending(self.eid), [self.req])
        result = self.queue.advance(self.eid, self.rid, "scoped", **args)
        reopened = Engineering(Experiments(self.registry))
        self.assertEqual(reopened.advance(self.eid, self.rid, "scoped", **args), result)
        self.assertEqual(len(self.book.history(self.eid)), 3)

    def test_wrong_key_missing_trust_and_malformed_input(self):
        fixture = self.fixture()
        args = fixture.signed(self.req, "scoped")
        for value in (b"", b"{}","bad",args["evidence"] + b" ",b"x"*8193):
            with self.assertRaises(Denied):
                self.queue.advance(self.eid, self.rid, "scoped", args["proof"], evidence=value)
        for key in (None, bytes(32)):
            with patch("aurex.capabilities._machine_value", return_value=key), self.assertRaises(Denied):
                self.queue.advance(self.eid, self.rid, "scoped", **args)

    def test_review_must_bind_exact_measurement(self):
        fixture = self.fixture()
        for stage in ("scoped", "built", "measured"):
            item = fixture.advance(self.queue, self.eid, self.rid, stage)
        for change in (dict(measurement="c"*64), dict(security="failed"), dict(decision="rejected")):
            with self.assertRaises(Denied):
                self.queue.advance(self.eid, self.rid, "verified",
                                   **fixture.signed(item, "verified", **change))
        fixture.advance(self.queue, self.eid, self.rid, "verified")
        with patch("aurex.capabilities._machine_value", return_value=None), \
                patch("aurex.engineering._deployment", return_value="5"*64), self.assertRaises(Denied):
            self.queue.advance(self.eid, self.rid, "resolved", "5"*64)

    def test_replay_after_trust_loss_refused(self):
        fixture = self.fixture()
        args = fixture.signed(self.req, "scoped")
        self.queue.advance(self.eid, self.rid, "scoped", **args)
        with patch("aurex.capabilities._machine_value", return_value=None), self.assertRaises(Denied):
            self.queue.advance(self.eid, self.rid, "scoped", **args)
        self.assertEqual(len(self.book.history(self.eid)), 3)

    def test_concurrent_delivery_writes_one_event(self):
        from concurrent.futures import ThreadPoolExecutor
        fixture = self.fixture()
        args = fixture.signed(self.req, "scoped")
        def deliver(_):
            return self.queue.advance(self.eid, self.rid, "scoped", **args)
        with ThreadPoolExecutor(3) as pool:
            rows = list(pool.map(deliver, range(3)))
        self.assertEqual(rows, [rows[0]] * 3)
        self.assertEqual(len(self.book.history(self.eid)), 3)

    def test_valid_artifact_from_wrong_cycle_refused(self):
        fixture = self.fixture()
        scope = fixture.advance(self.queue, self.eid, self.rid, "scoped")
        args = fixture.signed(dict(scope, cycles=2), "built")
        with self.assertRaises(Denied):
            self.queue.advance(self.eid, self.rid, "built", **args)

    def test_signature_corruption_and_source_change_refused(self):
        fixture = self.fixture()
        args = fixture.signed(self.req, "scoped")
        import json
        from aurex.engineering import _encode
        obj = json.loads(args["evidence"])
        obj["signature"] = "0"*128
        bad = {**args, "evidence": _encode(obj).encode()}
        with self.assertRaises(Denied):
            self.queue.advance(self.eid, self.rid, "scoped", **bad)
        with patch("aurex.capabilities._source_digest", return_value="0"*64), self.assertRaises(Denied):
            self.queue.advance(self.eid, self.rid, "scoped", **args)
        self.assertEqual(self.queue.pending(self.eid), [self.req])

    def test_signed_summary_for_unrelated_manifest_is_refused(self):
        fixture = self.fixture()
        fixture.advance(self.queue, self.eid, self.rid, "scoped")
        built = fixture.advance(self.queue, self.eid, self.rid, "built")
        args = fixture.signed(built, "measured", receipt={**fixture.result(), "manifest_sha256":"f"*64})
        with self.assertRaises(Denied):
            self.queue.advance(self.eid, self.rid, "measured", **args)
        self.assertEqual(self.queue.get(self.eid, self.rid)["state"], "built")
