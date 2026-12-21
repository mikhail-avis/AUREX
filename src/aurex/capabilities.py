"""Read-only capability metadata and independent machine deployment verification."""
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import re
import time
from types import MappingProxyType

from . import core, research_operation

CRYPTO_VERSION = "51.0.1"
WINDOW = 300
_MACHINE_PATH = r"SOFTWARE\AUREX\DeploymentV1"


@dataclass(frozen=True, slots=True)
class Capability:
    name: str
    operation: str
    version: str
    permission: str
    inputs: tuple
    result: str
    max_bytes: int
    cooldown: int
    max_results: int
    min_remaining: int
    max_attempts: int
    endpoint: str
    query: str
    sources: tuple


_SCAN = Capability(
    "research.github_bounties", "scan", "1.0.2", "research.github_bounties",
    ("experiment:hex32", "worker:label", "attempt:1..3"), "unverified_leads",
    2_000_000, 900, 20, 60, 3, "https://api.github.com/search/issues",
    "is:issue is:open label:bounty",
    (("core.py", "fc5bb320a2e7d02d80c3b97607342284d02feeccf597769acffa7a1c69bfa201"),
     ("scanner_owner.py", "bcdc8bf61cb88d85c6197a1c9187260bffea3dae6d1736e75a1b107660fa5edf"),
     ("research_operation.py", "1903d36984063cff1672c44d4204c58f5f2473afb87609dc1cdbc5ab7dcd7cfe")))
REGISTRY = MappingProxyType({(_SCAN.name, _SCAN.operation, _SCAN.version): _SCAN})
_FUNCTIONS = (core.authorize, core.scan, core.fetch_leads, core.parse_leads, research_operation.execute)


def lookup(name, operation, version):
    key = name, operation, version
    if any(type(part) is not str for part in key) or key not in REGISTRY:
        raise core.Denied("Unknown capability version")
    return REGISTRY[key]


def _source_digest(name):
    path = Path(__file__).with_name(name)
    core.check_state_path(path)
    with path.open("rb") as handle:
        raw = handle.read(12001)
    if len(raw) > 12000:
        raise core.Denied("Unexpected adapter size")
    return hashlib.sha256(raw).hexdigest()


def healthy(spec):
    """Local readiness only. Never contact a provider or run model inference."""
    try:
        current = (core.authorize, core.scan, core.fetch_leads, core.parse_leads,
                   research_operation.execute)
        return (spec is _SCAN
                and all(callable(a) and a is b for a, b in zip(current, _FUNCTIONS))
                and core.authorize(spec.permission) is True
                and core.ENDPOINT == spec.endpoint and core.QUERY == spec.query
                and core.MAX_BYTES == spec.max_bytes and core.INTERVAL == spec.cooldown
                and research_operation.MIN_REMAINING == spec.min_remaining
                and research_operation.PERMISSION == spec.permission
                and core.parse_leads({"items": [], "incomplete_results": False}) == []
                and all(_source_digest(name) == digest for name, digest in spec.sources))
    except (AttributeError, OSError, core.Denied, core.SourceError, ValueError, TypeError):
        return False


def _machine_value(name):
    # Only the separately provisioned 64-bit machine store. No user or environment fallback.
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _MACHINE_PATH, 0,
                        winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
        value, kind = winreg.QueryValueEx(key, name)
    return value if kind == winreg.REG_BINARY else None


def _publication(rid):
    if type(rid) is not str or not re.fullmatch("[a-f0-9]{32}", rid):
        return None
    key = _machine_value("Verifier")
    if type(key) is not bytes or len(key) != 32:
        return None
    record = _machine_value(rid)
    if type(record) is not bytes or len(record) != 72:
        return None
    return key, record


def statement(item, issued):
    """Canonical bytes for independent review. Generating bytes grants no authority."""
    spec = lookup(item["capability"], item["operation"], _SCAN.version)
    stages = ("scoped", "built", "measured", "verified")
    proofs = {stage: item["receipts"][stage] for stage in stages}
    if (item["state"] not in ("verified", "resolved")
            or any(type(v) is not str or not re.fullmatch("[a-f0-9]{64}", v)
                   for v in proofs.values())
            or type(issued) is not int or type(item["verified_at"]) is not int
            or not item["created"] <= item["verified_at"] <= issued < item["deadline"]):
        raise core.Denied("Unverified or stale request")
    fields = ("id", "experiment", "hypothesis", "attempt", "requirements", "criteria",
              "dependencies", "priority", "evidence", "created", "deadline", "cycles",
              "resume_requires", "verified_at")
    payload = dict(schema="AUREX/deployment/v1", issued=issued, ttl=WINDOW,
                   capability=asdict(spec), request={k: item[k] for k in fields},
                   receipts=proofs, decision="independently-verified-and-deployed")
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def deployment(item):
    """Return a recomputed proof only for a live, signed, exact deployment."""
    try:
        published = _publication(item["id"])
        if not published:
            return None
        key, record = published
        issued = int.from_bytes(record[:8], "big")
        message = statement(item, issued)
        if not issued <= int(time.time()) < min(item["deadline"], issued+WINDOW):
            return None
        import cryptography
        if cryptography.__version__ != CRYPTO_VERSION:
            return None
        from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        try:
            Ed25519PublicKey.from_public_bytes(key).verify(record[8:], message)
        except (InvalidSignature, UnsupportedAlgorithm):
            return None
        if (not healthy(_SCAN) or _publication(item["id"]) != published
                or not issued <= int(time.time()) < min(item["deadline"], issued+WINDOW)):
            return None
        return hashlib.sha256(message).hexdigest()
    except (ImportError, OSError, KeyError, TypeError, ValueError, OverflowError,
            AttributeError, core.Denied):
        return None
