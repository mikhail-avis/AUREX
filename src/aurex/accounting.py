"""AUD experiment reporting. No payment actions or caller-supplied actuals."""
from dataclasses import dataclass
import re

from .core import Denied, value_opportunity

FIELDS = frozenset(("reward_cents", "fee_cents", "upfront_cents", "other_cost_cents",
                    "probability_bps", "minutes", "capability_available"))


@dataclass(frozen=True)
class Settlement:
    """One final, disjoint settlement. Expenditure excludes separately listed fees."""
    experiment: str
    reference: str
    currency: str
    revenue: int
    expenditure: int
    fees: int
    digest: str


def _verified_statement(experiment):
    """Only an independently accepted adapter may supply a complete statement.

    It must verify finality, authenticity, coverage of ALL expenses and fees,
    and exclusive transaction attribution across experiments. No such adapter
    is authorised yet. Never derive these rows from estimates or scan receipts.
    """
    return ()


def _settled(experiment):
    entries = _verified_statement(experiment)
    if type(entries) is not tuple or len(entries) > 1000:
        raise Denied("Invalid statement")
    if not entries:
        return None, None, None, None, ()
    refs, proofs = set(), set()
    revenue = costs = fees = 0
    for item in entries:
        if (type(item) is not Settlement or type(item.experiment) is not str
                or item.experiment != experiment or type(item.currency) is not str
                or item.currency != "AUD" or type(item.reference) is not str
                or not re.fullmatch("[a-z0-9][a-z0-9_.-]{0,95}", item.reference)
                or type(item.digest) is not str or not re.fullmatch("[a-f0-9]{64}", item.digest)
                or item.reference in refs or item.digest in proofs
                or any(type(x) is not int or not 0 <= x <= 100_000_000
                       for x in (item.revenue, item.expenditure, item.fees))):
            raise Denied("Invalid or duplicate settlement")
        refs.add(item.reference)
        proofs.add(item.digest)
        revenue += item.revenue
        costs += item.expenditure
        fees += item.fees
    evidence = tuple(sorted((s.reference, s.digest) for s in entries))
    return revenue, costs, fees, revenue-costs-fees, evidence


def report(book, experiment, *, currency, scenario=None):
    """Read-only projection for an existing experiment. All amounts are integer AUD cents."""
    if type(currency) is not str or currency != "AUD":
        raise ValueError("Explicit AUD required")
    if (type(experiment) is not str or not re.fullmatch("[0-9a-f]{32}", experiment)
            or not book.history(experiment)):
        raise Denied("Unknown experiment")
    gross = costs = net = None
    if scenario is not None:
        if type(scenario) is not dict or scenario.keys() != FIELDS:
            raise ValueError("Expected scanner assumptions only")
        inputs = scenario.copy()
        net = value_opportunity(**inputs)["expected_net_cents"]
        gross = inputs["reward_cents"] * inputs["probability_bps"] // 10000
        # Allocate fractional-cent rounding to cost so totals match the existing Valuer.
        costs = gross - net
    revenue, spent, fees, profit, evidence = _settled(experiment)
    return {"experiment": experiment, "currency": currency,
            "estimated_revenue_cents": gross, "estimated_costs_cents": costs,
            "estimated_profit_cents": net, "verified_revenue_cents": revenue,
            "actual_expenditure_cents": spent, "actual_fees_cents": fees,
            "verified_net_profit_cents": profit, "evidence": evidence}
