"""P1.1. Evidence for the registered scanner only. Grants no execution rights."""
import hashlib
import json
import re
import time

from . import build_identity, candidate_receipt, capabilities as caps, core
from .engineering import _encode, _sha

ROLES = {"scoped": "Architect", "built": "Engineer",
         "measured": "Optimiser", "verified": "Verifier"}
FIELDS = ("id", "experiment", "hypothesis", "attempt", "capability", "operation",
          "requirements", "criteria", "evidence", "priority", "dependencies",
          "created", "deadline", "resume_requires")
TARGET = "research_operation.py"


def require(ok):
    if not ok:
        raise core.Denied("Missing, stale or inconsistent engineering evidence")


def _spec(item):
    return caps.lookup(item["capability"], item["operation"], caps._SCAN.version)


def _source(item):
    spec = _spec(item)
    try:
        return {name: caps._source_digest(name) for name, _ in spec.sources}
    except OSError:
        raise core.Denied("Cannot read registered source") from None


def statement(item, stage, artifact):
    """Canonical independent attestation. Constructing a message never admits it."""
    spec = _spec(item)
    return dict(schema="AUREX/engineering-stage/v4", stage=stage, producer=ROLES[stage],
                request=_sha(_encode({k: item[k] for k in FIELDS})),
                cycle=item["cycles"] + int(stage == "scoped"),
                prior=item["proof"] or item["evidence"], version=spec.version,
                source=_sha(_encode(_source(item))), candidate=dict(spec.sources)[TARGET],
                toolchain=_sha(_encode(build_identity.toolchain())), artifact=artifact)


def _verify(message, signature):
    # Read-only independent verifier. Never accept a caller-supplied trust key.
    try:
        import cryptography
        from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except ImportError:
        raise core.Denied("Verifier unavailable") from None
    try:
        key = caps._machine_value("Verifier")
        require(cryptography.__version__ == caps.CRYPTO_VERSION and type(key) is bytes
                and len(key) == 32 and type(signature) is str
                and re.fullmatch("[a-f0-9]{128}", signature))
        Ed25519PublicKey.from_public_bytes(key).verify(bytes.fromhex(signature),
                                                      _encode(message).encode())
        require(caps._machine_value("Verifier") == key)
        return hashlib.sha256(key).hexdigest()
    except (OSError, ImportError, ValueError, InvalidSignature, UnsupportedAlgorithm):
        raise core.Denied("Engineering attestation unavailable or invalid") from None


def _review(item, data, candidate):
    records = item.get("attestations", {})
    require("measured" in records)
    measured = records["measured"]
    result = measured["envelope"]["artifact"]
    candidate_receipt.validate(result, candidate)
    # The existing machine verifier endorses the builder attribution and signs
    # the independent review. No identity supplied by an agent grants trust.
    if item.get("native_build"):
        require(item["native_build"] == item["receipts"]["built"])
        builder = "nexus/" + item["candidate"]["recipe"]
    else:
        require("built" in records)
        builder = records["built"]["envelope"]["artifact"].get("builder")
    require(builder and builder != measured["signer"])
    checks = dict(file_sha256=build_identity.digest(candidate),
                  criteria_sha256=_sha(item["criteria"]),
                  manifest=result["receipt"]["manifest_sha256"],
                  test_receipt=_sha(_encode(result["receipt"])),
                  permission=_spec(item).permission, rollback="discard-isolated-candidate")
    require(data == dict(builder=builder, reviewer=measured["signer"],
                         build=item["receipts"]["built"], measurement=item["receipts"]["measured"],
                         checks=checks, security="passed", decision="accepted"))


def _validate(stage, data, item, candidate):
    require(type(data) is dict and len(data) <= 8)
    if stage == "scoped":
        require(set(data) == {"file", "objective", "acceptance"}
                and data["file"] == TARGET and data["objective"] == item["requirements"]
                and data["acceptance"] == item["criteria"])
    elif stage == "built":
        require(set(data) == {"file", "size", "builder"} and data["file"] == TARGET
                and type(data["builder"]) is str and re.fullmatch("[a-f0-9]{64}", data["builder"])
                and type(data["size"]) is int and data["size"] == len(candidate))
    elif stage == "measured":
        candidate_receipt.validate(data, candidate)
    else:
        _review(item, data, candidate)


def admit(item, stage, proof, evidence, candidate):
    """Check the actual candidate bytes, prior evidence and signed stage artifact."""
    require(type(evidence) is bytes and len(evidence) <= 8192)
    try:
        envelope = json.loads(evidence.decode("utf8"))
        require(type(envelope) is dict and set(envelope) == {"artifact", "signature"}
                and _encode(envelope).encode() == evidence)
    except (ValueError, UnicodeError, RecursionError):
        raise core.Denied("Invalid stage envelope") from None
    spec = _spec(item)
    if stage == "scoped":
        require(candidate is None)
    else:
        require(type(candidate) is bytes and 0 < len(candidate) <= 12000
                and hashlib.sha256(candidate).hexdigest() == dict(spec.sources)[TARGET])
    data = envelope["artifact"]
    _validate(stage, data, item, candidate)
    message = statement(item, stage, data)
    require(_sha(_encode(message)) == proof)
    signer = _verify(message, envelope["signature"])
    if stage == "built":
        require(data["builder"] != signer)
    if stage == "verified":
        require(data["reviewer"] == signer)
    if stage == "scoped":
        for field in ("candidate", "investigation", "verified_at", "native_build"):
            item.pop(field, None)
        item["attestations"] = {}
    else:
        records = item.get("attestations", {})
        prior = records.get(item["state"])
        if prior:
            require(prior["digest"] == item["proof"] and prior["signer"] == signer
                    and prior.get("toolchain") == message["toolchain"]
                    and prior["source"] == message["source"])
        else:
            require(stage == "measured" and item.get("native_build") == item["proof"]
                    and item["candidate"].get("inputs") == build_identity.inputs(
                        spec, item["investigation"]["observed"])
                    and item["candidate"]["after"] == message["candidate"]
                    and _sha(_encode(item["candidate"])) == item["proof"]
                    and _sha(_encode(item["investigation"]["observed"])) == message["source"])
            item["attestations"] = {}
    expected = (item["investigation"]["observed"] if item.get("native_build")
                else dict(spec.sources))
    require(message["source"] == _sha(_encode(expected)) and _source(item) == expected)
    item["attestations"][stage] = dict(digest=proof, source=message["source"], toolchain=message["toolchain"],
                                      signer=signer, envelope=envelope, prior=message["prior"])
    require(int(time.time()) < item["deadline"])


def _recheck(item, stage, *, installed=False):
    record = item.get("attestations", {}).get(stage)
    require(record and record["digest"] == item["receipts"].get(stage))
    prior = dict(item, proof=record["prior"], cycles=item["cycles"] - int(stage == "scoped"))
    envelope = record["envelope"]
    message = statement(prior, stage, envelope["artifact"])
    if installed:
        # Resolution checks the prior snapshot. Deployment checks installed bytes.
        message["source"] = record["source"]
    require(_sha(_encode(message)) == record["digest"])
    require(_verify(message, envelope["signature"]) == record["signer"])
    return record


def replay(item, stage, evidence, candidate):
    record = _recheck(item, stage)
    if stage in ("measured", "verified"):
        candidate_receipt.validate(item["attestations"]["measured"]["envelope"]["artifact"], candidate)
    require(type(evidence) is bytes and evidence == _encode(record["envelope"]).encode())
    if stage == "scoped":
        require(candidate is None)
    else:
        require(type(candidate) is bytes and len(candidate) <= 12000
                and hashlib.sha256(candidate).hexdigest() == dict(_spec(item).sources)[TARGET])


def resolution_ready(item):
    require("measured" in item.get("attestations", {}))
    installed = build_identity.read_file(build_identity.PACKAGE / TARGET)
    require(build_identity.digest(installed) == dict(_spec(item).sources)[TARGET])
    require("verified" in item["attestations"])
    _review(item, item["attestations"]["verified"]["envelope"]["artifact"], installed)
    for stage, previous in (("measured", "built"), ("verified", "measured")):
        record = _recheck(item, stage, installed=True)
        require(record["prior"] == item["receipts"].get(previous))
