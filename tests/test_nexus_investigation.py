"""Offline Nexus investigation and deployment handover."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from stage_fixture import StageFixture
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import time

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from aurex import capabilities, core
from aurex.controller import Registry
from aurex.engineering import Engineering
from aurex.experiments import Experiments
from aurex.venture_selection import OWNER, RESEARCH_CRITERION
from aurex.venture_loop import operational_step


class InvestigationTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.store = core.Store(root / "opportunities.sqlite")
        self.registry = Registry(root / "hypotheses.sqlite")
        self.book = Experiments(self.registry)
        self.row = self.book.reserve(self.registry.add("Issue discovery")["id"], OWNER,
                                     RESEARCH_CRITERION, seconds=2100)
        self.eid = self.row["id"]

    def step(self):
        return operational_step(self.store, Experiments(self.registry))

    def trigger(self):
        with patch.object(capabilities, "_source_digest", return_value="f"*64):
            self.assertEqual(self.step()["status"], "engineering_hold")
        return Engineering(self.book).pending(self.eid)[0]

    def test_drift_creates_one_investigation_across_restart_and_contention(self):
        with patch.object(capabilities, "_source_digest", return_value="f"*64):
            with ThreadPoolExecutor(3) as pool:
                states = list(pool.map(lambda _: self.step()["status"], range(3)))
            self.assertEqual(set(states), {"engineering_hold"})
        pending = Engineering(self.book).pending(self.eid)
        self.assertEqual(len(pending), 1)
        request = pending[0]
        self.assertEqual(request["state"], "scoped")
        self.assertEqual(request["cycles"], 1)
        self.assertEqual(request["investigation"]["mismatches"],
                         ["core.py", "scanner_owner.py", "research_operation.py"])
        self.assertEqual(self.step()["status"], "engineering_hold")
        self.assertEqual(len(self.book.history(self.eid)), 3)

    def test_runtime_denial_without_drift_does_not_authorize_repair(self):
        with patch.object(capabilities, "healthy", return_value=False):
            self.assertEqual(self.step()["status"], "capability_hold")
        self.assertFalse(Engineering(self.book).pending(self.eid))

    def test_verified_publication_resumes_only_matching_reservation(self):
        path, pristine = self.fixture()
        self.assertEqual(self.step()["status"], "engineering_hold")
        self.assertEqual(self.step()["status"], "engineering_hold")
        queue = Engineering(self.book)
        item = queue.pending(self.eid)[0]
        self.assertEqual(item["state"], "built")
        stages = StageFixture(self)
        for stage in ("measured", "verified"):
            item = stages.advance(queue, self.eid, item["id"], stage)
        # Simulate independently installed bytes only in the temporary fixture.
        path.write_bytes(pristine)
        with patch.object(capabilities, "_publication", return_value=None):
            self.assertEqual(self.step()["status"], "engineering_hold")
        key = Ed25519PrivateKey.generate()
        issued = int(time.time())
        record = issued.to_bytes(8, "big") + key.sign(capabilities.statement(item, issued))
        publication = (key.public_key().public_bytes_raw(), record)
        with patch.object(capabilities, "_publication", return_value=publication):
            resumed = self.step()
            self.assertEqual(resumed["status"], "resumed")
            for name in ("id", "deadline", "attempt"):
                self.assertEqual(resumed["experiment"][name], self.row[name])
        with patch.object(capabilities, "_publication", return_value=None), patch.object(core.httpx, "Client") as client:
            self.assertEqual(self.step()["status"], "held")
            client.assert_not_called()

    def fixture(self, suffix=b""):
        root = self.store.path.parent / "isolated"
        root.mkdir()
        for name, _ in capabilities._SCAN.sources:
            pristine = Path(capabilities.__file__).with_name(name).read_bytes()
            if name == "research_operation.py":
                expected = pristine
                pristine = pristine.replace(b"\n", b"\r\n") + suffix
            (root / name).write_bytes(pristine)
        module = patch.object(capabilities, "__file__", str(root / "capabilities.py"))
        module.start()
        self.addCleanup(module.stop)
        return root / "research_operation.py", expected

    def test_reversible_offline_candidate_after_restart(self):
        path, expected = self.fixture()
        original = path.read_bytes()
        self.assertEqual(self.step()["status"], "engineering_hold")
        self.assertEqual(self.step()["status"], "engineering_hold")
        item = Engineering(self.book).pending(self.eid)[0]
        self.assertEqual(item["state"], "built")
        from aurex.nexus_investigation import candidate
        reopened = Experiments(self.registry)
        self.assertEqual(candidate(reopened, self.eid, item["id"]), expected)
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(self.step()["status"], "engineering_hold")
        self.assertEqual(len(self.book.history(self.eid)), 4)
        path.write_bytes(original + b"# subsequent change")
        with self.assertRaises(core.Denied):
            candidate(reopened, self.eid, item["id"])

    def test_acceptance_checker_blocks_unregistered_bytes_before_build_receipt(self):
        from aurex import nexus_investigation
        path, _ = self.fixture(b"# not the registered repair")
        original = path.read_bytes()
        self.assertEqual(self.step()["status"], "engineering_hold")
        item = Engineering(self.book).pending(self.eid)[0]
        with patch.object(nexus_investigation, "acceptance_gaps",
                          wraps=nexus_investigation.acceptance_gaps) as check:
            with self.assertRaisesRegex(core.Denied, "registered-output"):
                nexus_investigation._materialize(self.book, self.eid, item["id"], build=True)
        check.assert_called_once()
        persisted = Engineering(self.book).pending(self.eid)[0]
        self.assertEqual(persisted["state"], "scoped")
        self.assertNotIn("built", persisted["receipts"])
        self.assertEqual(path.read_bytes(), original)

    def test_acceptance_checker_allows_exact_isolated_candidate(self):
        from aurex import nexus_investigation
        path, pristine = self.fixture()
        original = path.read_bytes()
        self.assertEqual(self.step()["status"], "engineering_hold")
        item = Engineering(self.book).pending(self.eid)[0]
        with patch.object(nexus_investigation, "acceptance_gaps",
                          wraps=nexus_investigation.acceptance_gaps) as check:
            data = nexus_investigation._materialize(self.book, self.eid, item["id"], build=True)
        check.assert_called_once()
        self.assertEqual(data, pristine)
        persisted = Engineering(self.book).pending(self.eid)[0]
        self.assertEqual(persisted["candidate"]["size"], len(data))
        self.assertEqual(persisted["candidate"]["after"], nexus_investigation.build_identity.digest(data))
        self.assertEqual(persisted["receipts"]["built"], persisted["proof"])
        self.assertEqual(path.read_bytes(), original)
        # There is a candidate receipt, not a deployment receipt or live resume.
        self.assertEqual(self.step()["status"], "engineering_hold")

    def test_unknown_edit_never_builds(self):
        path, _ = self.fixture(b"# unrelated edit")
        initial = path.read_bytes()
        for _ in range(3):
            self.assertEqual(self.step()["status"], "engineering_hold")
        self.assertEqual(Engineering(self.book).pending(self.eid)[0]["state"], "scoped")
        self.assertEqual(path.read_bytes(), initial)
