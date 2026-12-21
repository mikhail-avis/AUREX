"""Durable work selection in the existing bounded operational loop."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from aurex import capabilities, core
from aurex.controller import Registry
from aurex.engineering import Engineering
from aurex.experiments import Experiments
from aurex.venture_selection import OWNER, RESEARCH_CRITERION
from aurex.venture_loop import operate


class WakeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = core.Store(self.root / "opportunities.sqlite")
        self.registry = Registry(self.root / "hypotheses.sqlite")
        self.book = Experiments(self.registry)
        clock = patch("time.time", return_value=1000)
        self.clock = clock.start()
        self.addCleanup(clock.stop)
        self.row = self.book.reserve(self.registry.add("Discovery")["id"], OWNER,
                                     RESEARCH_CRITERION, attempts=2, seconds=2100)
        self.eid = self.row["id"]

    def drift(self):
        folder = self.root / "adapters"
        folder.mkdir()
        for name, _ in capabilities._SCAN.sources:
            data = Path(capabilities.__file__).with_name(name).read_bytes()
            if name == "research_operation.py":
                data = data.replace(b"\n", b"\r\n")
            (folder / name).write_bytes(data)
        scoped = patch.object(capabilities, "__file__", str(folder / "capabilities.py"))
        scoped.start()
        self.addCleanup(scoped.stop)

    def test_local_progress_does_not_stop_after_scope(self):
        self.drift()
        with patch("time.sleep") as sleep, patch.object(core.httpx, "Client") as client:
            result = operate(self.store, self.book, cycles=5)
            self.assertEqual(Engineering(self.book).pending(self.eid)[0]["state"], "built")
            self.assertEqual(result["cycles"], 2)
            self.assertEqual(result["wake"]["reason"], "engineering_evidence")
            self.assertEqual(result["wake"]["experiment"], self.eid)
            sleep.assert_not_called()
            client.assert_not_called()

    def test_one_cycle_and_reopen_rebuild_wake(self):
        self.drift()
        first = operate(self.store, self.book, cycles=1)
        self.assertIn("wake", first)
        self.assertEqual(first["wake"]["reason"], "local_build")
        reopened = Experiments(self.registry)
        second = operate(self.store, reopened, cycles=1)
        self.assertEqual(second["wake"]["reason"], "engineering_evidence")
        before = reopened.history(self.eid)
        self.assertEqual(operate(self.store, reopened, cycles=1)["wake"], second["wake"])
        self.assertEqual(before, reopened.history(self.eid))

    def test_long_provider_cooldown_returns_without_polling(self):
        token = self.store.claim(1000)
        self.store.failed(1000, 1200, "rate_limited", token=token)
        with patch("time.sleep") as sleep, patch.object(core.httpx, "Client") as client:
            result = operate(self.store, self.book, cycles=3)
            self.assertEqual(result["cycles"], 1)
            self.assertEqual(result["wake"]["at"], 2200)
            self.assertEqual(result["wake"]["reason"], "research_due")
            sleep.assert_not_called()
            client.assert_not_called()
        self.assertEqual(self.book.recover()["attempt"], 0)

    def test_cancel_during_sleep_never_dispatches(self):
        token = self.store.claim(1000)
        self.store.failed(1000, 900, "rate_limited", token=token)
        def cancel(seconds):
            self.assertEqual(seconds, 900)
            self.clock.return_value += seconds
            self.book.cancel(self.eid, OWNER)
        with patch("time.sleep", side_effect=cancel) as sleep, patch.object(core.httpx, "Client") as client:
            result = operate(self.store, self.book, cycles=2, interval=900)
            self.assertEqual(result["last"]["status"], "held")
            sleep.assert_called_once()
            client.assert_not_called()

    def test_deferred_past_deadline_never_extends_reservation(self):
        token = self.store.claim(1000)
        self.store.failed(1000, 3000, "rate_limited", token=token)
        with patch("time.sleep") as sleep:
            result = operate(self.store, self.book, cycles=6, interval=900)
            self.assertEqual(result["wake"]["reason"], "expiry")
            self.assertEqual(result["wake"]["at"], self.row["deadline"])
            sleep.assert_not_called()
        self.assertEqual(self.book.recover()["attempt"], 0)

    def test_irreproducible_scope_cannot_busy_retry(self):
        self.drift()
        path = self.root / "adapters" / "research_operation.py"
        path.write_bytes(path.read_bytes() + b"# unknown change")
        with patch("time.sleep") as sleep:
            result = operate(self.store, self.book, cycles=60)
            self.assertEqual(result["cycles"], 2)
            self.assertEqual(result["wake"]["reason"], "engineering_evidence")
            sleep.assert_not_called()
        self.assertEqual(Engineering(self.book).pending(self.eid)[0]["state"], "scoped")
