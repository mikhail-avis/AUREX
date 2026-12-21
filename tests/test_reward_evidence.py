import unittest
from aurex.reward_evidence import evaluate

class RewardEvidenceTests(unittest.TestCase):
    def test_missing(self):
        self.assertEqual(evaluate(10000,[],now=1000)["status"],"unverified")
    def test_conflict(self):
        self.assertEqual(evaluate(10000,[{"source":"issuer","amount_cents":9000,"observed_at":999}],now=1000)["status"],"contradictory")
    def test_stale(self):
        self.assertEqual(evaluate(10000,[{"source":"issuer","amount_cents":10000,"observed_at":1}],now=90000)["status"],"unverified")
    def test_agreement_not_authentication(self):
        rows=[{"source":s,"amount_cents":10000,"observed_at":999} for s in ("issuer","payment-platform")]
        result=evaluate(10000,rows,now=1000)
        self.assertEqual(result["status"],"consistent_unverified")
        self.assertFalse(result["executable"])
        self.assertIsNone(result["actual_profit_cents"])
    def test_duplicate_and_future(self):
        row={"source":"issuer","amount_cents":10000,"observed_at":999}
        with self.assertRaises(ValueError): evaluate(10000,[row,row],now=1000)
        with self.assertRaises(ValueError): evaluate(10000,[dict(row,observed_at=1001)],now=1000)
