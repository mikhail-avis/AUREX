"""Local qualification of the frozen read-only Venture Valuer."""
import argparse
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import tempfile

from . import specialist_valuer as adapter
from .core import check_state_path
from .inference.ownership import NativeSpec
from .live_review import TEMPLATE_SHA
from .native_recovery import require
from .native_scheduler import _owned_session
from .native_template import load_template
from .qualification import _select, inventory
from .specialist_profiles import profile


FROZEN_ADAPTER_SHA256 = 'ec5fb404014775bbb57475643d9f8eae8aa7380048e7efa149bb2d678babe22f'


def run(exe_sha, model_sha, *, approved=False):
    require(approved is True, 'Explicit local Valuer qualification approval required')
    adapter_sha = hashlib.sha256(Path(adapter.__file__).read_bytes()).hexdigest()
    require(adapter_sha == FROZEN_ADAPTER_SHA256, 'Unexpected frozen adapter identity')
    info = inventory()
    require(info['platform'] == 'win32' and not info['inspection_errors']
            and not info['competitors'] and not info['listeners']
            and not info.get('unresolved_lease') and info['dependencies'].get('pywin32')
            and info['memory']['available'] >= 3 * 1024**3, 'Native Valuer preflight blocked')
    spec = NativeSpec(_select(info['assets']['executables'], exe_sha), exe_sha,
                      _select(info['assets']['models'], model_sha), model_sha,
                      context=4096, gpu_layers=20)
    role = profile('venture.valuer', 1)
    require(not role.action_ceiling, 'Valuer must be advisory only')
    root = Path(tempfile.gettempdir()).absolute()
    check_state_path(root)
    directory = Path(tempfile.mkdtemp(prefix='aurex-valuer-qualification-', dir=root))
    check_state_path(directory)
    report = dict(schema='aurex-native-valuer-v1', status='failed', production_enabled=False,
                  assets=dict(executable_sha256=exe_sha, model_sha256=model_sha),
                  adapter_sha256=adapter_sha,
                  runner_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  profile_digest=role.digest, cleanup='not_started', reviews=[], scratch=str(directory))

    exercise_complete = False

    def exercise(broker):
        nonlocal exercise_complete
        template = load_template(broker.owner, broker.backend)
        require(template.sha256 == TEMPLATE_SHA, 'Unexpected model template')
        report['template_sha256'] = template.sha256
        initial = broker.backend.perf().generations
        for suffix in ('a', 'b'):
            evidence = (('ev-' + suffix, 'Synthetic terms need verification for case ' + suffix),)
            prepared = adapter.prepare_review(template, 'task-' + suffix, 'op-' + suffix,
                                              evidence, broker.backend.count, broker.calibration,
                                              broker.runtime_identity(), broker.backend.context())
            broker.submit(prepared.request)
            review = adapter.accept_review(prepared, broker.run_next())
            report['reviews'].append(asdict(review))
        require(broker.backend.perf().generations == initial + 2
                and broker.journal.state()['phase'] == 'ready', 'Unreconciled qualification')
        exercise_complete = True

    try:
        _owned_session(spec, directory, exercise, report, 'cleanup')
        require(exercise_complete and len(report['reviews']) == 2, 'Incomplete Valuer exercise')
        require(report['cleanup'] == 'verified', 'Unverified cleanup')
        report['status'] = 'valuer_passed'
    except Exception as exc:
        report['error_type'] = type(exc).__name__
    path = directory / 'receipt.json'
    check_state_path(path)
    with path.open('xb') as output:
        output.write(json.dumps(report, allow_nan=False, sort_keys=True, indent=2).encode())
        output.flush()
        os.fsync(output.fileno())
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe-sha', required=True)
    parser.add_argument('--model-sha', required=True)
    parser.add_argument('--approve-native-valuer', action='store_true')
    args = parser.parse_args()
    report = run(args.exe_sha, args.model_sha, approved=args.approve_native_valuer)
    print(json.dumps(report))
    return 0 if report['status'] == 'valuer_passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
