"""Synthetic settlement fixtures exercise arithmetic only. No payment provider."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from aurex.accounting import Settlement, report
from aurex.controller import Registry
from aurex.core import Denied
from aurex.experiments import Experiments


class AccountingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        reg = Registry(Path(tmp.name) / "hypotheses.sqlite")
        self.book = Experiments(reg)
        self.eid = self.book.reserve(reg.add("Research")["id"], "worker", "Check")["id"]
        self.scenario = dict(reward_cents=101, fee_cents=1, upfront_cents=10,
                             other_cost_cents=5, probability_bps=5000,
                             minutes=60, capability_available=True)
        self.entry = Settlement(self.eid, "fixture-1", "AUD", 100, 120, 5, "a"*64)

    def read(self, *entries):
        with patch("aurex.accounting._verified_statement", return_value=entries):
            return report(self.book, self.eid, currency="AUD", scenario=self.scenario)

    def test_no_source_never_reports_actuals(self):
        row = report(self.book, self.eid, currency="AUD", scenario=self.scenario)
        self.assertEqual(row["estimated_revenue_cents"], 50)
        self.assertEqual(row["estimated_costs_cents"], 15)
        self.assertEqual(row["estimated_profit_cents"], 35)
        for name in ("verified_revenue_cents", "actual_expenditure_cents",
                     "actual_fees_cents", "verified_net_profit_cents"):
            self.assertIsNone(row[name])
        self.assertEqual(row["evidence"], ())

    def test_unknown_estimates_and_no_statement(self):
        row = report(self.book, self.eid, currency="AUD")
        self.assertIsNone(row["estimated_profit_cents"])
        self.assertIsNone(self.read()["verified_net_profit_cents"])

    def test_indivisible_cent_preserves_existing_valuation(self):
        self.scenario.update(reward_cents=100)
        row = self.read()
        self.assertEqual(row["estimated_costs_cents"], 16)
        self.assertEqual(row["estimated_profit_cents"], 34)

    def test_loss_and_evidence_are_distinct_from_estimate(self):
        row = self.read(self.entry)
        self.assertEqual(row["verified_revenue_cents"], 100)
        self.assertEqual(row["actual_expenditure_cents"], 120)
        self.assertEqual(row["actual_fees_cents"], 5)
        self.assertEqual(row["verified_net_profit_cents"], -25)
        self.assertEqual(row["estimated_profit_cents"], 35)
        self.assertEqual(row["evidence"], (("fixture-1", "a"*64),))

    def test_invalid_evidence_blocks_entire_statement(self):
        from dataclasses import replace
        for change in ({"experiment": "f"*32}, {"currency": "USD"}, {"revenue": True},
                       {"fees": 1.5}, {"expenditure": -1}, {"fees": None},
                       {"digest": ""}, {"reference": "bad\nvalue"}):
            with self.subTest(change=change), self.assertRaises(Denied):
                self.read(replace(self.entry, **change))

    def test_duplicate_transactions_and_reused_proof_refused(self):
        from dataclasses import replace
        for extra in (self.entry, replace(self.entry, reference="another"),
                      replace(self.entry, digest="b"*64)):
            with self.assertRaises(Denied):
                self.read(self.entry, extra)

    def test_caller_cannot_supply_actuals(self):
        self.scenario["verified_revenue_cents"] = 900000
        with self.assertRaises(ValueError):
            self.read(self.entry)
        with self.assertRaises(ValueError):
            report(self.book, self.eid, currency="USD")
        with self.assertRaises(Denied):
            report(self.book, "0"*32, currency="AUD")
