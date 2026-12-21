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
        self.builder = hashlib.sha256(b"isolated test builder").hexdigest()
        self.reviewer = hashlib.sha256(self.key.public_key().public_bytes_raw()).hexdigest()
        self.trust = patch.object(capabilities, "_machine_value",
                                  return_value=self.key.public_key().public_bytes_raw())
        self.trust.start()
        test.addCleanup(self.trust.stop)
        self.data = Path(stage_evidence.__file__).with_name("research_operation.py").read_bytes()

    def result(self):
        from aurex.candidate_receipt import manifest
        return dict(status="passed", exit_code=0, tests_run=2, failures=[], errors=[],
                    skipped=[], expected_failures=0, unexpected_successes=0,
                    approval_consumed=True, sandboxed=False, ownership_generation="a"*32,
                    manifest_sha256=manifest(self.data))

    def review(self, item):
        measured = item["attestations"]["measured"]["envelope"]["artifact"]["receipt"]
        builder = ("nexus/" + item["candidate"]["recipe"]
                   if item.get("native_build") else self.builder)
        checks = dict(file_sha256=hashlib.sha256(self.data).hexdigest(),
                      criteria_sha256=_sha(item["criteria"]), manifest=measured["manifest_sha256"],
                      test_receipt=_sha(_encode(measured)), permission="research.github_bounties",
                      rollback="discard-isolated-candidate")
        return dict(builder=builder, reviewer=self.reviewer, build=item["receipts"]["built"],
                    measurement=item["receipts"]["measured"], checks=checks,
                    security="passed", decision="accepted")

    def signed(self, item, stage, **changes):
        artifact = {
            "scoped": dict(file="research_operation.py", objective=item["requirements"],
                           acceptance=item["criteria"]),
            "built": dict(file="research_operation.py", size=len(self.data), builder=self.builder),
            "measured": dict(receipt=self.result() if stage == "measured" else None, duration_ns=1000),
            "verified": self.review(item) if stage == "verified" else None,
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
