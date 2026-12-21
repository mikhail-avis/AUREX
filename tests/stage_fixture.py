"""Ephemeral stage attestations. No system key, machine write or real test approval."""
import hashlib
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from aurex import capabilities, stage_evidence
from aurex.engineering import _encode, _sha


class StageFixture:
    def __init__(self, test):
        self.key = Ed25519PrivateKey.generate()
        # Patch the fixed read boundary. Never change the deployment verifier.
        self.trust = patch.object(capabilities, "_machine_value",
                                  return_value=self.key.public_key().public_bytes_raw())
        self.trust.start()
        test.addCleanup(self.trust.stop)
        self.data = Path(stage_evidence.__file__).with_name("research_operation.py").read_bytes()

    def signed(self, item, stage, **changes):
        artifact = {
            "scoped": dict(file="research_operation.py", objective=item["requirements"],
                           acceptance=item["criteria"]),
            "built": dict(file="research_operation.py", size=len(self.data)),
            "measured": dict(manifest=hashlib.sha256(b"offline test manifest").hexdigest(),
                             run=2, passed=2, skips=0, exit_code=0, duration_ns=1000),
            "verified": dict(measurement=item["receipts"].get("measured"),
                             security="passed", decision="accepted"),
        }[stage]
        artifact.update(changes)
        message = _encode(stage_evidence.statement(item, stage, artifact))
        signature = self.key.sign(message.encode()).hex()
        evidence = _encode(dict(artifact=artifact, signature=signature)).encode()
        return dict(proof=_sha(message), evidence=evidence,
                    candidate=None if stage == "scoped" else self.data)

    def advance(self, queue, eid, rid, stage):
        item = queue.get(eid, rid)
        return queue.advance(eid, rid, stage, **self.signed(item, stage))
