"""Read-only GitHub issue adapter candidate; not registered for execution."""
import json

import httpx

from . import core, targeted_research
from .research_operation import PERMISSION

ORIGIN = "https://api.github.com"
MAX_BYTES = 128 * 1024


def collect(target, *, transport):
    """Use an explicitly supplied test transport; no operational wiring here."""
    if type(transport) is not httpx.MockTransport:
        raise core.Denied("Only isolated fixture transport is qualified")
    if core.authorize(PERMISSION) is not True:
        raise core.Denied("Research permission unavailable")
    targeted_research.validate_target(target)
    _, _, _, owner, repo, _, _ = target.url.split("/")
    endpoint = f"{ORIGIN}/repos/{owner}/{repo}/issues/{target.issue_number}"
    try:
        with httpx.Client(transport=transport, timeout=10, trust_env=False, follow_redirects=False) as client:
            with client.stream("GET", endpoint,
                               headers={"Accept": "application/vnd.github+json", "Accept-Encoding": "identity",
                                        "User-Agent": "AUREX/0.1.0"}) as response:
                if response.status_code in (403, 429):
                    raise core.Deferred(core._retry(response.headers))
                if response.status_code != 200 or response.headers.get("content-encoding", "identity").lower() != "identity":
                    raise core.SourceError("Targeted issue response refused")
                chunks = bytearray()
                for data in response.iter_raw(chunk_size=16384):
                    if len(chunks) + len(data) > MAX_BYTES:
                        raise core.SourceError("Issue response too large")
                    chunks.extend(data)
    except httpx.HTTPError as exc:
        raise core.SourceError("Issue transport failed") from exc
    try:
        issue = json.loads(chunks)
    except (ValueError, RecursionError) as exc:
        raise core.SourceError("Malformed issue response") from exc
    return targeted_research.observe(target, issue)
