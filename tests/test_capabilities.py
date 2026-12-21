"""Offline verification using ephemeral signers. No registry changes or provider access."""
from dataclasses import FrozenInstanceError
import hashlib
from pathlib import Path
from stage_fixture import StageFixture
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from aurex import capabilities as caps, core
from aurex.controller import Registry
from aurex.engineering import Engineering
from aurex.experiments import Experiments
from aurex.research_operation import Research, execute


class CapabilityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        clock = patch("time.time", return_value=1000)
        self.clock = clock.start()
        self.addCleanup(clock.stop)
        registry = Registry(Path(tmp.name)/"hypotheses.sqlite")
        self.book = Experiments(registry)
        self.eid = self.book.reserve(registry.add("Check issues")["id"], "worker", "Observe")["id"]
        self.queue = Engineering(self.book)
        self.name = "research.github_bounties"
        req = self.queue.submit(self.eid, "worker", capability=self.name, operation="scan",
                                evidence="a"*64, requirements="Repair scanner",
                                criteria="Offline scanner contracts pass")
        self.rid = req["id"]
        stages = StageFixture(self)
        for stage in ("scoped", "built", "measured", "verified"):
            self.item = stages.advance(self.queue, self.eid, self.rid, stage)
        self.signer = Ed25519PrivateKey.generate()
        self.public = self.signer.public_key().public_bytes_raw()
        self.message = caps.statement(self.item, 1000)
        self.record = (1000).to_bytes(8, "big") + self.signer.sign(self.message)
        self.proof = hashlib.sha256(self.message).hexdigest()
        trust = patch.object(caps, "_publication", return_value=(self.public, self.record))
        self.lookup = trust.start()
        self.addCleanup(trust.stop)

    def resolve(self):
        return self.queue.advance(self.eid, self.rid, "resolved", self.proof)

    def test_registry_is_exact_immutable_and_versioned(self):
        spec = caps.lookup(self.name, "scan", "1.0.3")
        self.assertEqual(spec.permission, self.name)
        self.assertEqual(spec.max_bytes, core.MAX_BYTES)
        self.assertEqual(spec.cooldown, core.INTERVAL)
        with self.assertRaises(FrozenInstanceError):
            spec.permission = "spend"
        for name, op, version in (("spend", "scan", "1.0.0"), (self.name, "shell", "1.0.0"),
                                  (self.name, "scan", "latest"), (self.name, "scan", "1.0.0")):
            with self.assertRaises(core.Denied):
                caps.lookup(name, op, version)

    def test_valid_signature_resume_and_single_offline_dispatch(self):
        self.assertEqual(caps.deployment(self.item), self.proof)
        self.resolve()
        reopened = Experiments(self.book.registry)
        row = Engineering(reopened).resume(self.eid, "worker")
        self.assertEqual(row["state"], "reserved")
        self.assertFalse(row["executable"])
        with patch.object(core.httpx, "Client") as fetch:
            response = fetch.return_value.__enter__.return_value.stream.return_value.__enter__.return_value
            response.status_code = 200
            response.headers = {}
            response.iter_raw.return_value = [b'{"items":[],"incomplete_results":false}']
            result = execute(reopened, Research(self.eid, "worker", 1))
            self.assertEqual(result["state"], "completed")
            fetch.assert_called_once()
        self.assertIsNone(result["actual_profit_cents"])

    def test_previous_revision_signature_cannot_authorize_updated_scanner(self):
        import json
        old = json.loads(self.message)
        old["capability"]["version"] = "1.0.1"
        old["capability"]["sources"][0][1] = "9ed15b532f6e37ab5e6f758fedd8ed60a8c47721e6e11c5da38328f7624f9e6c"
        raw = json.dumps(old, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")
        self.lookup.return_value = self.public, (1000).to_bytes(8, "big") + self.signer.sign(raw)
        self.assertIsNone(caps.deployment(self.item))
        with self.assertRaises(core.Denied):
            self.resolve()

    def test_claims_bound_to_request_and_stage_receipts(self):
        for field, value in (("id", "b"*32), ("experiment", "c"*32), ("criteria", "Other"),
                             ("operation", "write"), ("capability", "spend"), ("cycles", 2),
                             ("receipts", {**self.item["receipts"], "built": "f"*64})):
            with self.subTest(field=field):
                self.assertIsNone(caps.deployment({**self.item, field: value}))

    def test_untrusted_wrong_key_and_malformed_publications(self):
        other = Ed25519PrivateKey.generate().public_key().public_bytes_raw()
        for key, record in ((other, self.record), (self.public, self.record[:-1]),
                            (self.public, self.record[:8]+bytes(64)), (b"", b"")):
            self.lookup.return_value = key, record
            with self.assertRaises(core.Denied):
                self.resolve()
        self.lookup.side_effect = FileNotFoundError
        self.assertIsNone(caps.deployment(self.item))

    def test_validity_window_is_bounded(self):
        for instant in (999, 1300, 1900):
            self.clock.return_value = instant
            self.assertIsNone(caps.deployment(self.item))

    def test_no_self_approval(self):
        self.lookup.return_value = None
        with self.assertRaises(core.Denied):
            self.queue.advance(self.eid, self.rid, "resolved", self.item["proof"])
        self.assertEqual(self.book.recover()["state"], "engineering")

    def test_wrong_proof_or_unhealthy_runtime_blocks_resolution(self):
        with self.assertRaises(core.Denied):
            self.queue.advance(self.eid, self.rid, "resolved", "f"*64)
        for attr, value in (("scan", None), ("fetch_leads", lambda: []), ("ENDPOINT", "https://invalid.example"),
                            ("MAX_BYTES", 0), ("INTERVAL", 1)):
            with patch.object(core, attr, value), self.assertRaises(core.Denied):
                self.resolve()
        with patch.object(caps, "_source_digest", return_value="0"*64):
            self.assertIsNone(caps.deployment(self.item))

    def test_revocation_and_permission_loss_before_resume(self):
        self.resolve()
        with patch.object(core, "authorize", return_value=False), self.assertRaises(core.Denied):
            self.queue.resume(self.eid, "worker")
        self.lookup.return_value = None
        with self.assertRaises(core.Denied):
            self.queue.resume(self.eid, "worker")
        self.assertEqual(self.book.recover()["state"], "engineering")

    def test_revocation_after_resume_blocks_before_attempt(self):
        self.resolve()
        self.queue.resume(self.eid, "worker")
        self.lookup.return_value = None
        with patch.object(core.httpx, "Client") as fetch:
            response = fetch.return_value.__enter__.return_value.stream.return_value.__enter__.return_value
            response.status_code = 200
            response.headers = {}
            response.iter_raw.return_value = [b'{"items":[],"incomplete_results":false}']
            with self.assertRaises(core.Denied):
                execute(self.book, Research(self.eid, "worker", 1))
            fetch.assert_not_called()
        self.assertEqual(self.book.recover()["attempt"], 0)


class PublicationReaderTests(unittest.TestCase):
    rid = "a"*32

    def test_publication_reader_rejects_non_binary_values(self):
        with patch.object(caps, "_machine_value", return_value="not binary"):
            self.assertIsNone(caps._publication(self.rid))

    def test_machine_reader_accepts_only_binary_values_in_fixed_location(self):
        import winreg
        key, record = bytes(32), bytes(72)
        with patch.object(winreg, "OpenKey") as opened, patch.object(winreg, "QueryValueEx") as query:
            query.side_effect = [(key, winreg.REG_BINARY), (record, winreg.REG_BINARY)]
            self.assertEqual(caps._publication(self.rid), (key, record))
            self.assertEqual(opened.call_count, 2)
            for call in opened.call_args_list:
                self.assertEqual(call.args, (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\AUREX\DeploymentV1",
                                             0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY))
            self.assertEqual([call.args[1] for call in query.call_args_list], ["Verifier", self.rid])
            query.side_effect = [(key, winreg.REG_BINARY), (record, winreg.REG_SZ)]
            self.assertIsNone(caps._publication(self.rid))

    def test_malformed_id_is_refused_before_lookup(self):
        with patch.object(caps, "_machine_value") as read:
            self.assertIsNone(caps._publication(".."))
            read.assert_not_called()
