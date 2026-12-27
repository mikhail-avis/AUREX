"""Nexus integrity work must not depend on a Venture reservation."""
import contextlib
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from aurex import capabilities, core
from aurex.__main__ import main
from aurex.controller import Registry
from aurex.experiments import Experiments
from aurex.venture_loop import operational_step


class IndependentTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = core.Store(self.root / "opportunities.sqlite")
        self.cp = self.root / "workflow.sqlite"
        self.target = self.root / "research_operation.py"
        for name, _ in capabilities._SCAN.sources:
            data = Path(capabilities.__file__).with_name(name).read_bytes()
            if name == self.target.name:
                self.good = data
                data = data.replace(b"\n", b"\r\n")
            (self.root / name).write_bytes(data)
        module = patch.object(capabilities, "__file__", str(self.root / "capabilities.py"))
        module.start()
        self.addCleanup(module.stop)

    def inspect(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
            try:
                code = main(["nexus-investigate"], state_root=self.root)
            except SystemExit:
                self.fail("Missing bounded Nexus operation")
        self.assertEqual(code, 0)
        return json.loads(output.getvalue())

    def test_independent_restart_dedup_and_recovery(self):
        original = self.target.read_bytes()
        with patch.object(core.httpx, "Client") as client:
            first = self.inspect()
            second = self.inspect()
            self.assertEqual(first["state"], "diagnosed")
            self.assertEqual(first["finding"], "exact_line_ending_drift")
            self.assertEqual(second, first)
            self.assertEqual(self.target.read_bytes(), original)
            self.assertFalse((self.root / "experiments.sqlite").exists())
            self.assertFalse((self.root / "hypotheses.sqlite").exists())
            self.target.write_bytes(self.good)
            restored = self.inspect()
            self.assertEqual(restored["state"], "source_restored")
            self.assertEqual(restored["id"], first["id"])
            self.assertFalse(restored["deployment_verified"])
            client.assert_not_called()

    def test_operational_detection_without_primary(self):
        book = Experiments(Registry(self.root / "hypotheses.sqlite"))
        self.target.write_bytes(self.good + b"# unknown change")
        result = operational_step(self.store, book)
        self.assertEqual(result["status"], "capability_hold")
        self.assertIn("nexus", result)
        self.assertEqual(result["nexus"]["finding"], "unrecognized_drift")
        self.assertIsNone(book.recover())
        self.assertEqual(self.inspect()["id"], result["nexus"]["id"])

    def test_concurrent_reopen_and_separate_scanner_thread(self):
        from concurrent.futures import ThreadPoolExecutor
        from aurex import nexus_monitor
        from aurex.checkpoints import checkpointed_graph
        with checkpointed_graph(self.cp, self.store, {}) as graph:
            self.assertFalse(graph.get_state({"configurable":{"thread_id":"aurex-opportunity-scan-v1"}}).values)
        with ThreadPoolExecutor(3) as pool:
            tasks = list(pool.map(lambda _: nexus_monitor.inspect(self.store), range(3)))
        self.assertEqual(tasks, [tasks[0]] * 3)
        with contextlib.closing(sqlite3.connect(self.cp)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM checkpoints WHERE thread_id=?",
                                        (nexus_monitor.THREAD,)).fetchone()[0], 1)
        with checkpointed_graph(self.cp, self.store, {}) as graph:
            self.assertFalse(graph.get_state({"configurable":{"thread_id":"aurex-opportunity-scan-v1"}}).values)

    def test_foreign_store_and_unstable_evidence_held(self):
        from aurex import nexus_monitor
        self.cp.write_bytes(b"foreign")
        with self.assertRaises(core.Denied):
            nexus_monitor.inspect(self.store)
        self.assertEqual(self.cp.read_bytes(), b"foreign")

    def test_changed_observation_never_closes_incident(self):
        from aurex import nexus_monitor
        old = self.inspect()
        with patch.object(nexus_monitor, "_observation",
                          side_effect=[old["evidence"], {"mismatches":[]}]), self.assertRaises(core.Denied):
            nexus_monitor.inspect(self.store)
        self.assertEqual(self.inspect(), old)

    def test_all_registered_sources_classify_line_endings_without_lifting_hold(self):
        other = self.root / "scanner_owner.py"
        registered = other.read_bytes()
        changed = registered.replace(b"\n", b"\r\n")
        self.assertNotEqual(changed, registered)
        other.write_bytes(changed)
        result = self.inspect()
        self.assertEqual(result["evidence"]["mismatches"],
                         ["scanner_owner.py", "research_operation.py"])
        self.assertEqual(result["finding"], "exact_line_ending_drift")
        self.assertFalse(result["deployment_verified"])
        self.assertFalse(capabilities.healthy(capabilities._SCAN))

    def test_mixed_line_endings_and_content_changes_remain_unrecognized(self):
        other = self.root / "scanner_owner.py"
        other.write_bytes(other.read_bytes() + b"# substantive drift\n")
        result = self.inspect()
        self.assertEqual(result["finding"], "unrecognized_drift")
        self.assertFalse(result["deployment_verified"])
        self.assertFalse(capabilities.healthy(capabilities._SCAN))

    def test_changed_member_during_diagnosis_is_denied(self):
        from aurex import nexus_monitor
        other = self.root / "scanner_owner.py"
        other.write_bytes(other.read_bytes() + b"# first change\n")
        actual = capabilities._source_digest

        def digest(name):
            value = actual(name)
            if name == other.name:
                other.write_bytes(other.read_bytes() + b"# concurrent change\n")
            return value

        with patch.object(capabilities, "_source_digest", side_effect=digest):
            with self.assertRaisesRegex(core.Denied, "Changed Nexus input"):
                nexus_monitor._observation()

    def test_substantive_drift_escalates_before_cooldown_expires(self):
        from aurex.engineering import _encode, _sha
        with patch("aurex.nexus_monitor.time.time", return_value=2000000000):
            first = self.inspect()
            self.assertEqual(first["finding"], "exact_line_ending_drift")
            other = self.root / "scanner_owner.py"
            original = other.read_bytes()
            changed = original + b"# substantive change in fixture\n"
            other.write_bytes(changed)
            escalated = self.inspect()
            self.assertEqual(escalated["state"], "diagnosed")
            self.assertEqual(escalated["finding"], "unrecognized_drift")
            self.assertEqual(escalated["previous"], _sha(_encode(first)))
            self.assertEqual(escalated["permissions"], ["inspect"])
            self.assertFalse(escalated["deployment_verified"])
            self.assertEqual(self.inspect(), escalated)
            self.assertEqual(other.read_bytes(), changed)
            other.write_bytes(original)
            self.assertEqual(self.inspect()["state"], "deferred")
            self.assertFalse((self.root / "experiments.sqlite").exists())

    def test_repeated_substantive_changes_keep_existing_cooldown(self):
        self.target.write_bytes(self.good + b"# first substantive change\n")
        with patch("aurex.nexus_monitor.time.time", return_value=2000000000):
            first = self.inspect()
            self.assertEqual(first["finding"], "unrecognized_drift")
            self.target.write_bytes(self.good + b"# second substantive change\n")
            result = self.inspect()
            self.assertEqual(result, dict(state="deferred", retry_at=2000000060,
                                          deployment_verified=False))
        with patch("aurex.nexus_monitor.time.time", return_value=2000000060):
            self.assertEqual(self.inspect()["state"], "diagnosed")
