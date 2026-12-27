"""Deterministic P4.3 feasibility scenario, not eligibility or authority."""
import re

from . import core

FIELDS = {"kind", "task_id", "provider_id", "url", "issue_number", "lead_sha256",
          "observation_sha256", "advertised_aud_cents", "reward_status", "executable",
          "actual_profit_cents", "receipt_sha256"}
INPUTS = ("fee_cents", "upfront_cents", "other_cost_cents", "probability_bps", "minutes",
          "capability_available")


def evaluate(observation, *, task_id, assumptions):
    if (type(observation) is not dict or set(observation) != FIELDS
            or type(task_id) is not str or not re.fullmatch(r"[0-9a-f]{32}", task_id)
            or observation["task_id"] != task_id or observation["kind"] != "targeted_issue_observation"
            or observation["executable"] is not False or observation["actual_profit_cents"] is not None):
        raise ValueError("Wrong targeted research observation")
    receipt = observation["receipt_sha256"]
    if receipt != core._digest({k: v for k, v in observation.items() if k != "receipt_sha256"}):
        raise ValueError("Changed observation")
    reward = observation["advertised_aud_cents"]
    if (reward is None and observation["reward_status"] != "unknown" or reward is not None
            and (type(reward) is not int or not 0 < reward <= 100_000_000
                 or observation["reward_status"] != "advertised_unverified")):
        raise ValueError("Invalid advertised reward")
    if type(assumptions) is not dict or not set(assumptions) <= set(INPUTS):
        raise ValueError("Unexpected feasibility assumptions")
    for key, value in assumptions.items():
        if value is None:
            continue
        if key == "capability_available":
            if type(value) is not bool:
                raise ValueError("Invalid capability assumption")
        elif (type(value) is not int or not (1 if key == "minutes" else 0) <= value
              <= (10000 if key == "probability_bps" else 100_000_000)):
            raise ValueError("Invalid numeric assumption")
    missing = [key for key in INPUTS if assumptions.get(key) is None]
    if reward is None:
        missing.insert(0, "advertised_reward")
    scenario = None if missing else core.value_opportunity(reward_cents=reward, **assumptions)
    return {"status": "needs_evidence" if missing else "unverified_scenario", "missing": missing,
            "scenario": scenario, "observation_sha256": receipt,
            "executable": False, "actual_profit_cents": None}
