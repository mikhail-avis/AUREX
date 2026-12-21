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
