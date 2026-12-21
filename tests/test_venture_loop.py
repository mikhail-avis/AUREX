import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
from aurex.core import Store
from aurex.controller import Registry
from aurex.experiments import Experiments
from aurex.venture_loop import run

class LoopTests(unittest.TestCase):
    def test_bounded_and_waits(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            store=Store(root/"opportunities.sqlite")
            book=Experiments(Registry(root/"hypotheses.sqlite"))
            with patch("aurex.venture_loop.time.sleep") as sleep:
                result=run(store,book,cycles=3,interval=60)
            self.assertEqual(result["cycles"],3)
            self.assertEqual(sleep.call_count,2)
            self.assertFalse(result["execution_started"])
    def test_bounds(self):
        with self.assertRaises(ValueError): run(None,None,cycles=0)
        with self.assertRaises(ValueError): run(None,None,interval=0)
    def test_recovery_holds_foreign_reservation(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            store=Store(root/"opportunities.sqlite")
            registry=Registry(root/"hypotheses.sqlite")
            book=Experiments(registry)
            row=book.reserve(registry.add("Existing task")["id"],"other","Review")
            result=run(store,book,cycles=2)
            self.assertEqual(result["cycles"],1)
            self.assertEqual(result["last"]["experiment"]["id"],row["id"])
            self.assertEqual(result["status"],"held")

    def test_operational_discovery(self):
        from aurex.venture_loop import operational_step
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            store=Store(root/"opportunities.sqlite")
            book=Experiments(Registry(root/"hypotheses.sqlite"))
            with patch("aurex.capabilities.healthy",return_value=True), patch("aurex.core.scan",return_value={"observed_leads":0}) as scan:
                self.assertEqual(operational_step(store,book)["status"],"discovered")
                scan.assert_called_once_with(store)

    def test_interrupted_discovery_holds(self):
        from aurex.venture_loop import operational_step
        import time
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            store=Store(root/"opportunities.sqlite")
            book=Experiments(Registry(root/"hypotheses.sqlite"))
            store.claim(int(time.time()))
            with patch("aurex.capabilities.healthy",return_value=True), patch("aurex.core.scan") as scan:
                self.assertEqual(operational_step(store,book)["status"],"recovery_required")
                scan.assert_not_called()

    def test_reward_advisory_does_not_block_discovery(self):
        from aurex.venture_loop import operational_step
        from aurex.venture_selection import OWNER, CRITERION
        from aurex.engineering import Engineering
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            store=Store(root/"opportunities.sqlite")
            registry=Registry(root/"hypotheses.sqlite")
            book=Experiments(registry)
            row=book.reserve(registry.add("Reward research")["id"],OWNER,CRITERION)
            with patch("aurex.capabilities.healthy",return_value=True), patch("aurex.core.scan",return_value={"observed_leads":0}) as scan:
                self.assertEqual(operational_step(store,book)["status"],"discovered")
                scan.assert_called_once_with(store)
            self.assertEqual(Engineering(book).pending(row["id"]),[])
            self.assertIsNone(book.recover())
            self.assertEqual(book.history(row["id"])[-1]["outcome"],"reward_advisory_retired")

    def test_legacy_reward_hold_does_not_block_discovery(self):
        from aurex.venture_loop import operational_step
        from aurex.venture_selection import OWNER, CRITERION
        from aurex.engineering import Engineering
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            store=Store(root/"opportunities.sqlite")
            registry=Registry(root/"hypotheses.sqlite")
            book=Experiments(registry)
            row=book.reserve(registry.add("Reward research")["id"],OWNER,CRITERION)
            request=Engineering(book).submit(row["id"],OWNER,capability="research.github_reward",operation="verify",requirements="Reward review",criteria="Review",evidence="a"*64)
            with patch("aurex.capabilities.healthy",return_value=True), patch("aurex.core.scan",return_value={"observed_leads":0}) as scan:
                self.assertEqual(operational_step(store,book)["status"],"discovered")
                scan.assert_called_once_with(store)
            self.assertEqual(Engineering(book).get(row["id"],request["id"])["state"],"queued")
            self.assertIsNone(book.recover())
            self.assertEqual(book.history(row["id"])[-1]["state"],"cancelled")
