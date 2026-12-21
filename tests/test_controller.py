"""Hypothesis registry and speculative prioritisation: offline component contracts."""
import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

from aurex.controller import Registry, rank, WEIGHTS
from aurex.core import Denied
from aurex.__main__ import main

class ControllerTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.path=self.root/"hypotheses.sqlite"
        self.registry=Registry(self.path)

    def test_hypothesis_without_evidence_reward_or_method(self):
        row=self.registry.add("Try an untested zero-cost matching opportunity")
        self.assertEqual(row["maturity"],"L0")
        self.assertIsNone(row["method"])
        self.assertIsNone(row["upfront_cents"])
        self.assertIsNone(row["scores"]["potential_return"])
        self.assertEqual(row["commercial_evidence"],"unverified")
        self.assertIsNone(row["actual_profit_cents"])
        self.assertFalse(row["executable"])
        self.assertTrue(row["created"])

    def test_unknown_return_is_neutral_not_zero(self):
        unknown=rank({})
        pessimistic=rank({"potential_return":0})
        optimistic=rank({"potential_return":100})
        self.assertEqual(sum(WEIGHTS.values()),100)
        self.assertGreater(unknown["priority"],pessimistic["priority"])
        self.assertLess(unknown["priority"],optimistic["priority"])
        self.assertIn("potential_return",unknown["unknown"])
        self.assertNotIn("potential_return",pessimistic["unknown"])

    def test_evidence_not_an_admission_gate(self):
        low=self.registry.add("Established but slow",scores={"potential_return":10,"low_effort":0,"speed":0,"automation":0,"capability":100,"evidence":100})
        high=self.registry.add("Speculative fast attempt",scores={"potential_return":None,"low_effort":100,"speed":100,"automation":100,"capability":100})
        self.assertEqual(self.registry.ranked()[0]["id"],high["id"])
        self.assertGreater(high["priority"],low["priority"])

    def test_unknown_or_nonzero_cost_not_execution_authority(self):
        for i,cost in enumerate((None,0,1)):
            r=self.registry.add("Hypothesis "+str(i),upfront_cents=cost)
            self.assertFalse(r["executable"])
            self.assertIsNone(r["actual_profit_cents"])
            self.assertEqual(r["upfront_cents"],cost)

    def test_duplicate_normalisation_preserves_original(self):
        a=self.registry.add("Test   Free Matching",method="First method")
        b=self.registry.add("  test free matching  ",method="Changed method")
        self.assertEqual(a["id"],b["id"])
        self.assertFalse(b["created"])
        self.assertEqual(b["method"],"First method")
        self.assertEqual(len(self.registry.ranked()),1)

    def test_reopen_preserves_hypotheses_and_unknowns(self):
        row=self.registry.add("Explore unpriced task",origin="sentinel",scores={"speed":90,"potential_return":None})
        recovered=Registry(self.path).ranked()
        self.assertEqual(recovered,[{k:v for k,v in row.items() if k!="created"}])
        self.assertEqual(recovered[0]["origin"],"sentinel")

    def test_strict_inputs(self):
        for kwargs in ({"scores":{"speed":True}},{"scores":{"speed":101}},{"scores":{"speed":-1}},{"scores":{"speed":2.5}},{"scores":{"made_up":50}},{"scores":[]},{"upfront_cents":True},{"upfront_cents":-1},{"origin":"verified"},{"method":""},{"method":"x"*501}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):
                self.registry.add("Invalid",**kwargs)
        for title in (""," ","x"*241,"bad\u0000text"):
            with self.assertRaises(ValueError):self.registry.add(title)
        self.assertEqual(self.registry.ranked(),[])

    def test_concurrent_duplicate_registration(self):
        def insert(_):
            return Registry(self.path).add("Concurrent idea")
        with ThreadPoolExecutor(max_workers=4) as pool:
            result=list(pool.map(insert,range(8)))
        self.assertEqual(len({r["id"] for r in result}),1)
        self.assertEqual(sum(r["created"] for r in result),1)
        self.assertEqual(len(self.registry.ranked()),1)

    def test_foreign_database_unchanged(self):
        foreign=self.root/"foreign.sqlite"
        with sqlite3.connect(foreign) as conn:
            conn.execute("CREATE TABLE foreign_data(id INTEGER)")
        conn.close()
        before=foreign.read_bytes()
        with self.assertRaises(Denied):Registry(foreign)
        self.assertEqual(foreign.read_bytes(),before)

    def test_unowned_empty_database_refused(self):
        p=self.root/"empty.sqlite";p.touch()
        with self.assertRaises(Denied):Registry(p)
        self.assertEqual(p.read_bytes(),b"")

    def test_unexpected_schema_refused(self):
        conn=sqlite3.connect(self.path)
        try:
            conn.execute("CREATE TABLE foreign_data(id INTEGER)");conn.commit()
        finally:conn.close()
        with self.assertRaises(Denied):Registry(self.path)

    def test_tampered_hypothesis_rejected(self):
        self.registry.add("Original")
        conn=sqlite3.connect(self.path)
        try:
            conn.execute("UPDATE hypotheses SET title='Changed'");conn.commit()
        finally:conn.close()
        with self.assertRaises(Denied):self.registry.ranked()

    def test_ranked_limit_and_determinism(self):
        for title in ("A","B","C"):
            self.registry.add(title)
        rows=self.registry.ranked()
        self.assertEqual(rows,self.registry.ranked())
        self.assertEqual(self.registry.ranked(limit=1),rows[:1])
        for limit in (0,1001,True):
            with self.assertRaises(ValueError):self.registry.ranked(limit=limit)

    def invoke(self,argv):
        out=io.StringIO()
        with redirect_stdout(out):
            code=main(argv,state_root=self.root)
        return code,json.loads(out.getvalue())

    def test_cli_register_and_rank_without_network_or_model(self):
        code,row=self.invoke(["hypothesis-add","--hypothesis","Try an unknown opportunity","--method","Check a permitted marketplace"])
        self.assertEqual(code,0)
        self.assertFalse(row["executable"])
        code,rows=self.invoke(["hypotheses"])
        self.assertEqual(code,0)
        self.assertEqual(rows[0]["id"],row["id"])
        code,next_row=self.invoke(["hypothesis-next"])
        self.assertEqual(code,0)
        self.assertEqual(next_row["candidate"]["id"],row["id"])
        self.assertFalse(next_row["execution_started"])
        self.assertFalse((self.root/"workflow.sqlite").exists())
        self.assertFalse((self.root/"opportunities.sqlite").exists())

    def test_cli_invalid_scores_fail_closed(self):
        code,row=self.invoke(["hypothesis-add","--hypothesis","Idea","--scores",'{"speed":true}'])
        self.assertEqual(code,2)
        self.assertEqual(row["status"],"blocked")
        self.assertEqual(self.registry.ranked(),[])
