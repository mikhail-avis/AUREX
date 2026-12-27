"""P4.1: match a single issue observation to its Venture research task.

No source calls or effects here. The prospective source adapter supplies one
decoded issue object, not a general-search response. A matched observation is
evidence for review, not proof of eligibility, a payout, or authority to act.
"""
from dataclasses import dataclass
import re

from . import core
from .assessment import assess


@dataclass(frozen=True)
class Target:
    task_id: str
    provider_id: int
    url: str
    issue_number: int
    lead_sha256: str


def prepare(task_id, lead):
    if type(task_id) is not str or not re.fullmatch(r"[0-9a-f]{32}", task_id):
        raise ValueError("Invalid research task identity")
    row = assess(lead)
    url = row["url"]
    return Target(task_id, row["provider_id"], url, int(core.URL.fullmatch(url)[1]),
                  row["evidence_sha256"])


def validate_target(target):
    if (type(target) is not Target or type(target.task_id) is not str
            or not re.fullmatch(r"[0-9a-f]{32}", target.task_id)
            or type(target.provider_id) is not int or not 0 < target.provider_id < 2**63
            or type(target.url) is not str or not core.URL.fullmatch(target.url)
            or any(part in (".", "..") for part in target.url.split("/")[3:5])
            or type(target.issue_number) is not int
            or int(core.URL.fullmatch(target.url)[1]) != target.issue_number
            or type(target.lead_sha256) is not str or not re.fullmatch(r"[0-9a-f]{64}", target.lead_sha256)):
        raise ValueError("Invalid target")

def observe(target, issue):
    """Normalise only an exact, presently open, labelled issue response."""
    validate_target(target)
    if (type(issue) is not dict or type(issue.get("id")) is not int
            or issue["id"] != target.provider_id or type(issue.get("number")) is not int
            or issue["number"] != target.issue_number or issue.get("html_url") != target.url
            or "items" in issue or type(issue.get("labels")) is not list
            or len(issue["labels"]) > 100):
        raise core.SourceError("Response does not match the single research target")
    records = core.parse_leads({"incomplete_results": False, "items": [issue]})
    if len(records) != 1:
        raise core.SourceError("Target is no longer a qualifying discovery observation")
    row = assess(records[0])
    evidence = dict(kind="targeted_issue_observation", task_id=target.task_id,
                    provider_id=target.provider_id, url=target.url, issue_number=target.issue_number,
                    lead_sha256=target.lead_sha256, observation_sha256=row["evidence_sha256"],
                    advertised_aud_cents=row["advertised_aud_cents"], reward_status=row["reward_status"],
                    executable=False, actual_profit_cents=None)
    return dict(evidence, receipt_sha256=core._digest(evidence))
