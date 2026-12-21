import tempfile
import unittest
from pathlib import Path
from aurex.inference.recovery import Journal, Quarantined

class RecoveryTests(unittest.TestCase):
    def test_inflight_survives_reopen(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"journal.sqlite"
            j=Journal(p);j.begin("a","session")
            self.assertEqual(Journal(p).state()["phase"],"inflight")
            with self.assertRaises(Quarantined): Journal(p).begin("b","session")
            j.quarantine("uncertain")
            with self.assertRaises(Quarantined): j.begin("c","session")
            with self.assertRaises(Quarantined): j.recover("session",lambda:False)
            j.recover("session",lambda:True)
            j.begin("b","session");j.finish("b","session")
            self.assertEqual(j.state()["phase"],"ready")

    def test_wrong_session_cannot_clear(self):
        with tempfile.TemporaryDirectory() as tmp:
            j=Journal(Path(tmp)/"journal.sqlite");j.begin("a","owned")
            with self.assertRaises(Quarantined): j.recover("foreign",lambda:True)
            self.assertEqual(j.state()["phase"],"inflight")

    def test_replacement_requires_verified_termination_and_new_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            j=Journal(Path(tmp)/"journal.sqlite")
            j.begin("a","owned")
            j.quarantine("uncertain")
            with self.assertRaises(Quarantined): j.begin_calibration("probe","new")
            with self.assertRaises(Quarantined): j.record_termination("foreign")
            j.record_termination("owned")
            with self.assertRaises(Quarantined): j.begin("b","new")
            with self.assertRaises(Quarantined): j.begin_calibration("probe","owned")
            j.begin_calibration("probe","new")
            self.assertEqual(j.state()["phase"],"inflight")
            j.finish("probe","new")
            self.assertEqual(j.state()["phase"],"ready")
