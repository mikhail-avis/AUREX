"""Fixed Windows receipt matching, isolated synthetic attestations only."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from aurex import candidate_receipt as receipts, core, build_identity
from stage_fixture import StageFixture


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.fixture = StageFixture(self)
        self.result = self.fixture.result()

    def test_matches_independent_v2_encoding(self):
        root = Path(__file__).parents[1]
        entries = []
        for prefix in ("src/aurex", "tests"):
            for path in (root / prefix).rglob("*.py"):
                if "__pycache__" in path.parts:
                    continue
                raw = path.read_bytes()
                entries.append(dict(path=path.relative_to(root).as_posix(), bytes=len(raw),
                                    sha256=hashlib.sha256(raw).hexdigest()))
        exe = Path(r"C:\AI\AUREX\.venv\Scripts\python.exe")
        cfg = exe.parents[1] / "pyvenv.cfg"
        snapshot = dict(schema="aurex-test-snapshot-v2", interpreter=str(exe),
                        interpreter_sha256=hashlib.sha256(exe.read_bytes()).hexdigest(),
                        venv_config_sha256=hashlib.sha256(cfg.read_bytes()).hexdigest(),
                        files=sorted(entries, key=lambda r: r["path"]))
        expected = hashlib.sha256(json.dumps(snapshot, sort_keys=True,
                                            separators=(",", ":")).encode()).hexdigest()
        self.assertEqual(self.result["manifest_sha256"], expected)

    def test_rejects_incomplete_or_unsuccessful_receipts(self):
        for key, value in dict(status="quarantined", tests_run=True, errors=["error"],
                               failures=["failure"], skipped=["skip"], expected_failures=1,
                               unexpected_successes=1, exit_code=False, sandboxed=True,
                               approval_consumed=False, ownership_generation="", extra=True).items():
            changed = {**self.result, key: value}
            with self.subTest(field=key), self.assertRaises(core.Denied):
                receipts.validate(dict(receipt=changed, duration_ns=1), self.fixture.data)
        self.result.pop("approval_consumed")
        with self.assertRaises(core.Denied):
            receipts.validate(dict(receipt=self.result, duration_ns=1), self.fixture.data)

    def test_only_target_is_substituted(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(receipts, "ROOT", Path(tmp)):
            target = Path(tmp) / receipts.TARGET
            target.parent.mkdir(parents=True)
            target.with_name("__init__.py").write_bytes(b"# package")
            target.write_bytes(b"# drift")
            test = Path(tmp) / "tests" / "test_first.py"
            test.parent.mkdir()
            test.write_bytes(b"# one")
            original = receipts.manifest(self.fixture.data)
            self.assertNotEqual(original, receipts.manifest(b"# swapped"))
            self.assertEqual(target.read_bytes(), b"# drift")
            test.write_bytes(b"# two")
            self.assertNotEqual(original, receipts.manifest(self.fixture.data))
            test.write_bytes(b"# one")
            with patch.object(build_identity, "environment", return_value={"interpreter":"other"}):
                self.assertNotEqual(receipts.manifest(self.fixture.data), original)

    def test_snapshot_file_bound_matches_gateway(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(receipts, "ROOT", Path(tmp)):
            target = Path(tmp) / receipts.TARGET
            target.parent.mkdir(parents=True)
            target.with_name("__init__.py").write_bytes(b"# package")
            target.write_bytes(b"# original")
            test = Path(tmp) / "tests" / "test_large.py"
            test.parent.mkdir()
            test.write_bytes(b"#" * 12001)
            first = receipts.manifest(self.fixture.data)
            test.write_bytes(b"#" * 262144)
            self.assertNotEqual(first, receipts.manifest(self.fixture.data))
            test.write_bytes(b"#" * 262145)
            with self.assertRaises(core.Denied):
                receipts.manifest(self.fixture.data)
