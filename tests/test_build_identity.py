"""Scanner restoration uses actual temporary drift and isolated Windows workers."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from aurex import capabilities, core, nexus_investigation as nexus
from aurex.controller import Registry
from aurex.engineering import Engineering
from aurex.experiments import Experiments
from aurex.venture_loop import operational_step
from aurex.venture_selection import OWNER, RESEARCH_CRITERION


class BuildIdentityTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = core.Store(self.root / "opportunities.sqlite")
        reg = Registry(self.root / "hypotheses.sqlite")
        self.book = Experiments(reg)
        self.eid = self.book.reserve(reg.add("Restart fixture")["id"], OWNER,
                                     RESEARCH_CRITERION, seconds=2100)["id"]
        folder = self.root / "isolated"
        folder.mkdir()
        self.source = Path(capabilities.__file__).parent
        self.path = folder / "research_operation.py"
        for name, _ in capabilities._SCAN.sources:
            data = (self.source / name).read_bytes()
            if name == self.path.name:
                self.expected = data
                data = data.replace(b"\n", b"\r\n")
            (folder / name).write_bytes(data)
        self.original = self.path.read_bytes()
        override = patch.object(capabilities, "__file__", str(folder / "capabilities.py"))
        override.start()
        self.addCleanup(override.stop)
        self.assertEqual(operational_step(self.store, self.book)["status"], "engineering_hold")
        self.queue = Engineering(self.book)
        self.rid = self.queue.pending(self.eid)[0]["id"]

    def build(self):
        operational_step(self.store, self.book)
        item = self.queue.get(self.eid, self.rid)
        self.assertEqual(item["state"], "built")
        return item

    def test_environment_drift_before_build(self):
        with patch.object(sys, "version", sys.version + " changed"):
            operational_step(self.store, self.book)
        self.assertEqual(self.queue.get(self.eid, self.rid)["state"], "scoped")

    def test_replay_rejects_environment_change(self):
        self.build()
        with patch.object(sys, "version", sys.version + " changed"), self.assertRaises(core.Denied):
            nexus.candidate(self.book, self.eid, self.rid)

    def test_restart_reproduces_exact_build(self):
        code = """import sys, json, hashlib
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from aurex import capabilities, nexus_investigation as nexus
from aurex.controller import Registry
from aurex.experiments import Experiments
from aurex.engineering import Engineering
from aurex.venture_loop import operational_step
from aurex.core import Store
root = Path(sys.argv[2])
capabilities.__file__ = str(root / 'isolated' / 'capabilities.py')
book = Experiments(Registry(root / 'hypotheses.sqlite'))
eid, rid, action = sys.argv[3:]
if action == 'build':
    operational_step(Store(root / 'opportunities.sqlite'), book)
raw = nexus.candidate(book, eid, rid)
item = Engineering(book).get(eid, rid)
print(json.dumps([item['candidate'],hashlib.sha256(raw).hexdigest()]))
"""
        def worker(action):
            proc = subprocess.run([sys.executable, "-I", "-B", "-c", code,
                                   str(self.source.parent), str(self.root), self.eid, self.rid, action],
                                  check=True, timeout=8, capture_output=True, text=True)
            return json.loads(proc.stdout)
        first = worker("build")
        self.assertEqual(first, worker("replay"))
        self.assertIn("inputs", first[0])
        self.assertEqual(first[1], hashlib.sha256(self.expected).hexdigest())
        self.assertEqual(self.path.read_bytes(), self.original)
        self.assertEqual(len(self.book.history(self.eid)), 4)

    def test_recipe_and_missing_inputs_refused(self):
        from aurex import build_identity
        self.build()
        with patch.object(build_identity, "RECIPE", "changed"), self.assertRaises(core.Denied):
            nexus.candidate(self.book, self.eid, self.rid)
        with patch.object(build_identity, "PACKAGE", self.root / "missing"), self.assertRaises(core.Denied):
            nexus.candidate(self.book, self.eid, self.rid)
        with patch.object(build_identity, "INTERPRETER", self.root / "foreign.exe"), self.assertRaises(core.Denied):
            nexus.candidate(self.book, self.eid, self.rid)

    def test_signed_scope_cannot_cross_environments(self):
        from stage_fixture import StageFixture
        fixture = StageFixture(self)
        item = self.build()
        args = fixture.signed(item, "measured")
        with patch.object(sys, "version", sys.version + " changed"):
            with self.assertRaises(core.Denied):
                self.queue.advance(self.eid, self.rid, "measured", **args)
            with self.assertRaises(core.Denied):
                fixture.advance(self.queue, self.eid, self.rid, "measured")
        self.assertEqual(self.queue.get(self.eid, self.rid)["state"], "built")

    def test_rejected_build_never_replaces_original_or_reopens(self):
        item = self.build()
        self.assertEqual(nexus.candidate(self.book, self.eid, self.rid), self.expected)
        history = self.book.history(self.eid)
        self.queue.advance(self.eid, self.rid, "rejected", "b"*64)
        reopened = Experiments(self.book.registry)
        with self.assertRaises(core.Denied):
            nexus.candidate(reopened, self.eid, self.rid)
        self.assertEqual(self.path.read_bytes(), self.original)
        self.assertEqual(reopened.history(self.eid)[:-1], history)
        self.assertEqual(Engineering(reopened).get(self.eid, self.rid)["native_build"], item["proof"])
