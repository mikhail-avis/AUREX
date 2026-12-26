import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from aurex import native_scheduler
from aurex.inference.admission import Calibration
from test_inference_broker import BackendFixture, OwnerFixture


class NativeSchedulerTests(unittest.TestCase):
    def test_native_launch_requires_local_approval_before_inventory(self):
        with patch.object(native_scheduler, "inventory") as inventory:
            with self.assertRaisesRegex(RuntimeError, "Explicit local"):
                native_scheduler.run("a" * 64, "b" * 64)
        inventory.assert_not_called()

    def test_separate_windows_processes_reopen_the_same_qualification_queue(self):
        source = Path(__file__).resolve().parents[1] / "src"
        test_dir = Path(__file__).resolve().parent
        child = r"""
import json, sys
sys.path[:0] = [sys.argv[1], sys.argv[2]]
from pathlib import Path
from aurex import native_scheduler as q
from aurex.inference.admission import Calibration
from test_inference_broker import BackendFixture, OwnerFixture
root, phase = Path(sys.argv[3]), sys.argv[4]
journal = root / "checkpoint.json"
owner = OwnerFixture()
owner.session = "fixture-" + phase
backend = BackendFixture()
broker = q.qualification_broker(owner, backend, root)
broker.set_calibration(Calibration(broker.runtime_identity(), 4096, 1))
if phase == "seed":
    metrics = q.first_session(broker)
    journal.write_text(json.dumps(metrics), encoding="utf-8")
else:
    metrics = q.second_session(broker, json.loads(journal.read_text(encoding="utf-8")))
print(json.dumps({"calls": backend.calls, "metrics": metrics}))
"""
        with tempfile.TemporaryDirectory() as directory:
            def run(phase):
                result = subprocess.run(
                    [sys.executable, "-I", "-B", "-c", child,
                     str(source), str(test_dir), directory, phase],
                    capture_output=True, text=True, timeout=25,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                return json.loads(result.stdout)
            first = run("seed")
            second = run("resume")
        self.assertEqual((first["calls"], second["calls"]), (1, 1))
        self.assertEqual(first["metrics"]["venture"]["queued"], 1)
        self.assertEqual(first["metrics"]["nexus"], second["metrics"]["nexus"])
        self.assertEqual(second["metrics"]["venture"]["completed"], 1)

    def test_second_session_cannot_dispatch_through_journal_hold(self):
        with tempfile.TemporaryDirectory() as directory:
            owner, backend = OwnerFixture(), BackendFixture()
            seeded = native_scheduler.qualification_broker(owner, backend, directory)
            seeded.set_calibration(Calibration(seeded.runtime_identity(), 4096, 1))
            checkpoint = native_scheduler.first_session(seeded)
            seeded.journal.begin("uncertain", owner.session)
            fresh_backend = BackendFixture()
            reopened = native_scheduler.qualification_broker(owner, fresh_backend, directory)
            with self.assertRaisesRegex(RuntimeError, "Existing journal hold"):
                native_scheduler.second_session(reopened, checkpoint)
            self.assertEqual(fresh_backend.calls, 0)
            self.assertEqual(reopened.scheduler.metrics(), checkpoint)
