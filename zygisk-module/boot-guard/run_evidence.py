#!/usr/bin/env python3
"""Recreate host-only synthetic fixtures, negative receipts and hashes; no deployment."""
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import guard as g

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'evidence'
FIX = ROOT / 'fixtures'

def dump(path, value):
    path.write_text(json.dumps(value, sort_keys=True, indent=2) + '\n')

def main():
    if os.geteuid() != 0:
        raise SystemExit('root-only tests')
    OUT.mkdir(exist_ok=True)
    FIX.mkdir(exist_ok=True)
    ids = ['00000000-0000-4000-8000-%012d' % i for i in range(1, 4)]
    states = []
    s = g.initial(ids[0]); states.append(copy.deepcopy(s))
    for b in ids[1:]:
        s = g.transition(s, b); states.append(copy.deepcopy(s))
    for i, state in enumerate(states, 1):
        dump(FIX / ('positive-boot-%d.json' % i), {'state': state, 'sha256': g.digest(state)})
    invalid = {'state': states[2], 'sha256': '0' * 64}
    dump(FIX / 'negative-hash-mismatch.json', invalid)
    dump(FIX / 'negative-marker-observation.json', {'marker_exists': True, 'stable': True})
    bad = copy.deepcopy(states[2]); bad['mode'] = 'OBSERVE_ONLY'
    dump(FIX / 'negative-unsafe-state.json', {'state': bad, 'sha256': g.digest(bad)})
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    argv = [sys.executable, '-B', 'test_guard.py']
    tests = subprocess.run(argv, cwd=ROOT, env=env, capture_output=True, text=True)
    (OUT / 'tests.log').write_text(tests.stdout + tests.stderr)
    cases = []
    with tempfile.TemporaryDirectory(prefix='boot-guard-evidence-') as d:
        def run(label, command, expected, extra=(), stdin=None):
            args = [sys.executable, '-B', str(ROOT / 'guard.py'), command, '--state-dir', d, *extra]
            r = subprocess.run(args, input=stdin, env=env, capture_output=True, text=True)
            entry = dict(case=label, argv=args, expected_exit=expected, actual_exit=r.returncode, stdout=r.stdout, stderr=r.stderr, passed=r.returncode == expected)
            cases.append(entry)
        run('missing_initial_state_is_not_hidden', 'status', 21)
        run('explicit_initialize', 'initialize', 0)
        run('same_boot_begin', 'begin', 0)
        run('production_write_always_denied', 'write-guard', 23)
        run('marker_is_not_trusted_stability', 'stable', 21, ('--authorized-observer',), json.dumps({'marker_exists': True, 'stable': True}))
        for filename, expected in [('positive-boot-3.json', 20), ('negative-hash-mismatch.json', 21), ('negative-unsafe-state.json', 21)]:
            state_path = Path(d) / 'state.json'
            state_path.write_bytes((FIX / filename).read_bytes()); state_path.chmod(0o600)
            run(filename, 'status', expected)
        # A third boot is an in-memory transition fixture, never an actual reboot.
        with g.Store(d) as store:
            s = copy.deepcopy(states[2]); s['boot_id'] = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
            s['seen_boot_ids'].append(s['boot_id']); store.save(s)
        run('latched_safe_refuses_explicit_stable', 'stable', 21, ('--authorized-observer',), json.dumps({'boot_id': s['boot_id'], 'stable': True, 'trust': 'AUTHORIZED_ROOT_OBSERVER', 'observer': 'fixture', 'method': 'synthetic', 'evidence': 'NOT actual stability'}))
        run('latched_safe_write_denied', 'write-guard', 23)
        run('unversioned_reset_rejected', 'manual-reset', 21)
    dump(OUT / 'cli-cases.json', cases)
    receipt = dict(schema=1, baseline=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(), python=sys.version, uid=os.getuid(), euid=os.geteuid(), cwd=str(ROOT), test_argv=argv, test_exit=tests.returncode, test_count=8, cli_case_count=len(cases), all_cli_passed=all(x['passed'] for x in cases), synthetic_boot_fixtures=True, real_reboot=False, deployment=False, production_authorization=False, outcome='HOST_TESTS_ONLY_NOT_RELEASED')
    dump(OUT / 'receipt.json', receipt)
    paths = sorted(p for p in ROOT.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.name != 'SHA256SUMS')
    (OUT / 'SHA256SUMS').write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest() + '  ' + str(p.relative_to(ROOT)) + '\n' for p in paths))
    print(json.dumps(receipt, indent=2))
    return 0 if tests.returncode == 0 and receipt['all_cli_passed'] else 1

if __name__ == '__main__':
    sys.exit(main())
