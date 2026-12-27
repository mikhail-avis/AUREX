import tempfile
import unittest
from pathlib import Path

from aurex import core, targeted_research
from aurex.controller import Registry
from aurex.experiments import Experiments
from aurex.venture_primary import select_primary, MAX_AGE

TASK="a"*32
NOW=100000
INPUT=dict(fee_cents=0,upfront_cents=0,other_cost_cents=0,
           probability_bps=5000,minutes=60,capability_available=True)

def candidate(ident, reward, *, task=TASK, observed_at=NOW, assumptions=INPUT):
    issue=dict(id=ident, number=ident, html_url=f"https://github.com/example/sample/issues/{ident}",
               state="open", title=f"Issue AUD {reward}", labels=[{"name":"bounty"}])
    lead=core.parse_leads({"incomplete_results":False,"items":[issue]})[0]
    obs=targeted_research.observe(targeted_research.prepare(task,lead),issue)
    return dict(observation=obs,assumptions=assumptions,observed_at=observed_at)

class PrimaryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"hypotheses.sqlite"
        self.book=Experiments(Registry(self.path))

    def test_selects_best_and_preserves_alternate(self):
        got=select_primary(self.book,TASK,[candidate(1,10),candidate(2,50)],now=NOW)
        self.assertEqual((got["status"],got["primary"],got["alternatives"]),("reserved",2,[1]))
        self.assertFalse(got["executable"])
        self.assertIsNone(got["actual_profit_cents"])

    def test_reopened_ledger_preserves_primary_no_duplicate(self):
        entries=[candidate(1,10),candidate(2,50)]
        one=select_primary(self.book,TASK,entries,now=NOW)
        next_book=Experiments(Registry(self.path))
        two=select_primary(next_book,TASK,list(reversed(entries)),now=NOW)
        self.assertEqual(two["experiment"]["id"],one["experiment"]["id"])
        self.assertEqual(len(next_book.history(one["experiment"]["id"])),1)

    def test_duplicate_foreign_and_future_inputs_refused(self):
        for entries in ([candidate(1,50),candidate(1,40)],
                        [candidate(1,50,task="b"*32)],
                        [candidate(1,50,observed_at=NOW+1)]):
            with self.subTest(entries=entries),self.assertRaises(ValueError):
                select_primary(self.book,TASK,entries,now=NOW)
        self.assertIsNone(self.book.recover())

    def test_stale_and_unaffordable_are_not_selected(self):
        entries=[candidate(1,50,observed_at=NOW-MAX_AGE-1),
                 candidate(2,100,assumptions=INPUT|dict(upfront_cents=1))]
        row=select_primary(self.book,TASK,entries,now=NOW)
        self.assertEqual(row["status"],"no_eligible_primary")
        self.assertIsNone(self.book.recover())

    def test_foreign_active_reservation_is_not_replaced(self):
        hypothesis=self.book.registry.add("Owner research")
        foreign=self.book.reserve(hypothesis["id"],"other-owner","Existing task")
        got=select_primary(self.book,TASK,[candidate(4,50)],now=NOW)
        self.assertEqual((got["status"],got["experiment"]),("busy",None))
        self.assertEqual(self.book.recover()["id"],foreign["id"])
