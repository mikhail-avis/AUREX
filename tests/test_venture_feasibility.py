import unittest
from aurex import core, targeted_research as research
from aurex.venture_feasibility import evaluate

ISSUE = dict(id=101, number=42, html_url="https://github.com/example/work/issues/42",
             state="open", title="Example AUD 50", labels=[{"name": "bounty"}])
TASK = "a"*32
TARGET = research.prepare(TASK, core.parse_leads({"incomplete_results": False, "items": [ISSUE]})[0])
OBS = research.observe(TARGET, ISSUE)
INPUT = dict(fee_cents=0,upfront_cents=0,other_cost_cents=100,
             probability_bps=5000,minutes=60,capability_available=True)

class FeasibilityTests(unittest.TestCase):
    def test_complete_assumptions_yield_advisory_only(self):
        row=evaluate(OBS,task_id=TASK,assumptions=INPUT)
        self.assertEqual(row["scenario"]["expected_net_cents"],2400)
        self.assertEqual(row["status"],"unverified_scenario")
        self.assertFalse(row["executable"])
        self.assertIsNone(row["actual_profit_cents"])

    def test_unknown_inputs_not_silently_zeroed(self):
        row=evaluate(OBS,task_id=TASK,assumptions=INPUT|dict(fee_cents=None))
        self.assertEqual(row["missing"],["fee_cents"])
        self.assertIsNone(row["scenario"])

    def test_unknown_reward_is_not_zero(self):
        row=evaluate(research.observe(TARGET,dict(ISSUE,title="Example")),
                     task_id=TASK,assumptions=INPUT)
        self.assertEqual(row["missing"],["advertised_reward"])
        self.assertIsNone(row["scenario"])

    def test_upfront_spend_prevents_even_scenario_eligibility(self):
        row=evaluate(OBS,task_id=TASK,assumptions=INPUT|dict(upfront_cents=1))
        self.assertFalse(row["scenario"]["eligible_for_review"])

    def test_task_mismatch_or_modified_observation_is_refused(self):
        with self.assertRaises(ValueError):
            evaluate(OBS,task_id="b"*32,assumptions=INPUT)
        with self.assertRaises(ValueError):
            evaluate(dict(OBS,advertised_aud_cents=100),task_id=TASK,assumptions=INPUT)

    def test_invalid_assumption_is_not_hidden_by_other_missing_values(self):
        for invalid in (dict(upfront_cents=True),dict(minutes=0),dict(probability_bps=10001),dict(extra=0)):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                evaluate(OBS,task_id=TASK,assumptions=invalid)
