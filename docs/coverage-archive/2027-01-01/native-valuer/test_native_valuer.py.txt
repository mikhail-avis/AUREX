"""Offline qualification contract. Only the owned session boundary is simulated."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aurex import native_valuer as runner
from aurex import specialist_valuer
from aurex.inference.admission import Calibration
from aurex.native_scheduler import qualification_broker
from aurex.prompt_template import Template
from test_inference_broker import OwnerFixture, BackendFixture
from test_prompt_template import FIXTURE

EXE = '1' * 64
MODEL = '2' * 64


class FixtureBackend(BackendFixture):
    def __init__(self):
        super().__init__()
        self.prompts = []
        self.foreign = False
        self.publish = False

    def generate(self, prompt, context, output, key):
        super().generate(prompt, context, output, key)
        self.prompts.append(prompt)
        suffix = 'a' if len(self.prompts) == 1 else 'b'
        return json.dumps(dict(**({'publish': True} if self.publish else {}), task_id='task-' + suffix, opportunity_id='op-' + suffix,
                               profile_id='venture.valuer', revision=1, decision='investigate',
                               reason_code='verify_costs',
                               evidence_ids=['ev-a' if self.foreign else 'ev-' + suffix]))


class NativeValuerTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.folder = Path(root.name)
        self.backend = FixtureBackend()
        self.template = Template(FIXTURE)
        self.uncertain = False
        info = dict(platform='win32', inspection_errors=0, competitors=[], listeners=[],
                    unresolved_lease=False, dependencies={'pywin32': 'fixture'},
                    memory={'available': 4 * 1024**3},
                    assets={'executables': [dict(path='fixture.exe', sha256=EXE)],
                            'models': [dict(path='fixture.gguf', sha256=MODEL)]})
        self.inventory = self.mock('inventory', return_value=info)
        self.session = self.mock('_owned_session', side_effect=self.offline_session)
        self.mock('load_template', return_value=self.template)
        self.mock('TEMPLATE_SHA', new=self.template.sha256)

    def mock(self, name, **kwargs):
        manager = patch.object(runner, name, **kwargs)
        self.addCleanup(manager.stop)
        return manager.start()

    def offline_session(self, spec, directory, action, result, label):
        broker = qualification_broker(OwnerFixture(), self.backend, directory)
        broker.set_calibration(Calibration(broker.runtime_identity(), 4096, 1))
        try:
            return action(broker)
        finally:
            result[label] = 'uncertain_lease_retained' if self.uncertain else 'verified'

    def trial(self):
        with patch('tempfile.gettempdir', return_value=str(self.folder)):
            report = runner.run(EXE, MODEL, approved=True)
        return json.loads((Path(report['scratch']) / 'receipt.json').read_bytes())

    def test_explicit_approval_before_inventory(self):
        for approval in (False, 1):
            with self.assertRaises(RuntimeError):
                runner.run(EXE, MODEL, approved=approval)
        self.inventory.assert_not_called()
        self.session.assert_not_called()

    def test_changed_adapter_cannot_start(self):
        alternate = self.folder / 'alternate.py'
        alternate.write_bytes(b'changed adapter')
        with patch.object(specialist_valuer, '__file__', str(alternate)):
            with self.assertRaisesRegex(RuntimeError, 'adapter identity'):
                self.trial()
        self.session.assert_not_called()

    def test_cleanup_without_exercise_cannot_pass(self):
        def skip_exercise(spec, directory, action, result, label):
            result[label] = 'verified'
        self.session.side_effect = skip_exercise
        report = self.trial()
        self.assertEqual(report['status'], 'failed')
        self.assertEqual(report['reviews'], [])

    def test_unmatched_asset_cannot_start(self):
        with self.assertRaisesRegex(RuntimeError, 'asset missing or ambiguous'):
            runner.run(EXE, '3' * 64, approved=True)
        self.session.assert_not_called()

    def test_isolated_advisories_and_bound_receipt(self):
        report = self.trial()
        self.assertEqual(report['status'], 'valuer_passed')
        self.assertEqual(report['cleanup'], 'verified')
        self.assertIs(report['production_enabled'], False)
        self.assertEqual(report['assets'], dict(executable_sha256=EXE, model_sha256=MODEL))
        self.assertEqual(report['adapter_sha256'], hashlib.sha256(
            Path(specialist_valuer.__file__).read_bytes()).hexdigest())
        self.assertEqual(self.backend.calls, 2)
        first, second = self.backend.prompts
        for label in ('task-', 'op-', 'ev-'):
            self.assertIn(label + 'a', first)
            self.assertNotIn(label + 'a', second)
            self.assertIn(label + 'b', second)
        for suffix, review in zip(('a', 'b'), report['reviews'], strict=True):
            self.assertEqual((review['task_id'], review['opportunity_id'], review['evidence_ids']),
                             ('task-' + suffix, 'op-' + suffix, ['ev-' + suffix]))

    def test_foreign_evidence_fails_closed(self):
        self.backend.foreign = True
        self.assertEqual(self.trial()['status'], 'failed')

    def test_uncertain_cleanup_cannot_pass(self):
        self.uncertain = True
        report = self.trial()
        self.assertEqual(report['cleanup'], 'uncertain_lease_retained')
        self.assertEqual(report['status'], 'failed')

    def test_publication_fails_without_side_effects(self):
        self.backend.publish = True
        with patch('socket.socket.connect') as connect, patch('subprocess.Popen') as spawn:
            report = self.trial()
        self.assertEqual(report['status'], 'failed')
        self.assertEqual(report['reviews'], [])
        self.assertEqual(report['cleanup'], 'verified')
        self.assertEqual(self.backend.calls, 1)
        connect.assert_not_called()
        spawn.assert_not_called()
