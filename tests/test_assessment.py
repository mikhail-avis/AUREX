import unittest
from aurex.core import parse_leads
from aurex.assessment import assess, rank_opportunities

def lead(amount="AUD 100", ident=1):
    return parse_leads({"incomplete_results":False,"items":[{"id":ident,"number":ident,"state":"open","html_url":f"https://github.com/example/project/issues/{ident}","title":amount,"labels":[{"name":"bounty"}]}]})[0]

class AssessmentTests(unittest.TestCase):
    def test_unknown_reward(self):
        r=assess(lead("bounty"))
        self.assertIsNone(r["expected_net_cents"])
        self.assertFalse(r["eligible_for_review"])
    def test_advertised_not_verified(self):
        r=assess(lead(),fee_cents=0,upfront_cents=0,other_cost_cents=0,probability_bps=5000,minutes=60,capability_available=True)
        self.assertEqual(r["expected_net_cents"],5000)
        self.assertTrue(r["eligible_for_review"])
        self.assertFalse(r["executable"])
        self.assertIsNone(r["actual_profit_cents"])
        self.assertEqual(r["reward_status"],"advertised_unverified")
    def test_tampered_evidence(self):
        l=lead()
        l["advertised_aud_cents"]=999999
        with self.assertRaises(ValueError): assess(l)
    def test_unknown_cost_and_capability(self):
        self.assertFalse(assess(lead())["eligible_for_review"])
        with self.assertRaises(ValueError): assess(lead(),minutes=True)
    def test_rank_and_duplicate(self):
        args=dict(fee_cents=0,upfront_cents=0,other_cost_cents=0,probability_bps=5000,minutes=60,capability_available=True)
        rows=rank_opportunities([lead("AUD 100",2),lead("AUD 200",3),lead("bounty",1)],**args)
        self.assertEqual([r["provider_id"] for r in rows],[3,2,1])
        with self.assertRaises(ValueError): rank_opportunities([lead(),lead()],**args)

    def test_persistent_discovery_projection(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from aurex.core import Store
        from aurex.assessment import assess_store
        with TemporaryDirectory() as tmp:
            store=Store(Path(tmp)/"opportunities.sqlite")
            store.ingest([lead("AUD 100",2),lead("bounty",1)],100,token=store.claim(100))
            result=assess_store(store,now=100)
            self.assertEqual(len(result["assessments"]),2)
            self.assertEqual(result["review_candidates"],[])
            self.assertEqual(len(result["research_required"]),2)
            self.assertEqual(assess_store(store,now=100+8*86400)["assessments"],[])
            self.assertEqual(len(store.leads()),2)
