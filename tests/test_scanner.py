import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
import httpx
from aurex.core import Store, Denied, Deferred, SourceError, authorize, parse_leads, scan, value_opportunity

class ScannerTests(unittest.TestCase):
    def test_protected_operations(self):
        for operation in ("spend","publish","communicate","execute_code","infer","deploy","account"):
            with self.subTest(operation=operation),self.assertRaises(Denied):
                authorize(operation)

    def test_foreign_database_not_modified(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"foreign.sqlite"
            with sqlite3.connect(p) as db:
                db.execute("CREATE TABLE legacy(id int)")
            db.close()
            before=p.read_bytes()
            with self.assertRaises(Denied): Store(p)
            self.assertEqual(before,p.read_bytes())

    def test_ambiguous_amount(self):
        item={"id":1,"number":1,"html_url":"https://github.com/example/repo/issues/1",
            "title":"AUD 50 or AUD 100 bounty","state":"open","labels":[{"name":"bounty"}]}
        self.assertIsNone(parse_leads({"items":[item],"incomplete_results":False})[0]["advertised_aud_cents"])

    def test_strict_valuation(self):
        with self.assertRaises(ValueError):
            value_opportunity(reward_cents=True,fee_cents=0,upfront_cents=0,
                other_cost_cents=0,probability_bps=5000,minutes=30,capability_available=True)

    def test_duplicate_provider_identity_rejected(self):
        item={"id":1,"number":1,"html_url":"https://github.com/example/repo/issues/1",
            "title":"AUD 50 bounty","state":"open","labels":[{"name":"bounty"}]}
        with self.assertRaises(SourceError):
            parse_leads({"items":[item,item],"incomplete_results":False})
        self.assertEqual(len(parse_leads({"items":[item],"incomplete_results":False})),1)
