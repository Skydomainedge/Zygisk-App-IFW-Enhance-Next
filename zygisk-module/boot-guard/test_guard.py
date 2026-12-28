#!/usr/bin/env python3
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import guard as g

B = ['00000000-0000-4000-8000-%012d' % i for i in range(1, 5)]

def observation(b):
    return dict(boot_id=b, stable=True, trust='AUTHORIZED_ROOT_OBSERVER', observer='test-authorized-root', method='fixture-only', evidence='synthetic explicit assertion; NOT device stability')

class GuardTests(unittest.TestCase):
    def test_two_uncleared_and_write_branch_unreachable(self):
        s = g.initial(B[0])
        for n, b in enumerate(B[:3]):
            s = g.transition(s, b)
            self.assertEqual(s['pending_streak'], n + 1)
            for _ in range(3):
                self.assertEqual(g.transition(s, b), s)
            self.assertFalse(g.production_guard(s)['allowed'])
        self.assertEqual(s['mode'], 'READ_ONLY_SAFE')
        self.assertEqual(s['reason'], 'TWO_PREVIOUS_BOOTS_PENDING_NOT_CLEARED')
        with self.assertRaisesRegex(g.Closed, 'SAFE_LATCH'):
            g.stable(s, B[2], observation(B[2]))
        self.assertFalse(g.production_guard()['allowed'])

    def test_explicit_stable_and_no_same_boot_repending(self):
        s = g.stable(g.initial(B[0]), B[0], observation(B[0]))
        self.assertEqual(g.transition(s, B[0])['pending_streak'], 0)
        self.assertEqual(g.transition(s, B[1])['pending_streak'], 1)

    def test_marker_untrusted_wrong_boot_rejected(self):
        for obs in ({'stable': True}, {'marker_exists': True}, observation(B[1])):
            with self.assertRaises(g.Closed):
                g.stable(g.initial(B[0]), B[0], obs)

    def test_rollback_and_invalid_id(self):
        s = g.transition(g.initial(B[0]), B[1])
        for b in [B[0], '../../boot', B[2].upper(), '']:
            # UUIDs here are numeric; use an explicitly uppercase hex UUID instead.
            if b == B[2].upper():
                b = 'AAAAAAAA-AAAA-4AAA-8AAA-AAAAAAAAAAAA'
            with self.assertRaises(g.Closed):
                g.transition(copy.deepcopy(s), b)

    def test_store_corruption_hash_symlinks_permissions(self):
        with tempfile.TemporaryDirectory() as d:
            os.chmod(d, 0o700)
            with g.Store(d) as st:
                with self.assertRaisesRegex(g.Closed, 'INITIAL_STATE_MISSING'):
                    st.load()
                st.save(g.initial(B[0]))
                self.assertEqual(st.load()['boot_id'], B[0])
                p = Path(d) / 'state.json'
                v = json.loads(p.read_text()); v['state']['reason'] = 'tamper'
                p.write_text(json.dumps(v))
                with self.assertRaisesRegex(g.Closed, 'HASH_MISMATCH'):
                    st.load()
                p.write_text('{broken')
                with self.assertRaises(g.Closed): st.load()
                p.unlink(); p.symlink_to('/etc/passwd')
                with self.assertRaises(OSError): st.load()
                with self.assertRaises(OSError): st.save(g.initial(B[0]))
            (Path(d) / 'state.json').unlink()
            (Path(d) / 'lock').unlink()
            (Path(d) / 'lock').symlink_to('/etc/passwd')
            with self.assertRaises(OSError):
                with g.Store(d): pass
            os.chmod(d, 0o755)
            with self.assertRaises(g.Closed): g.Store(d)
        with patch('os.geteuid', return_value=12345):
            with self.assertRaisesRegex(g.Closed, 'ROOT_REQUIRED'): g.Store('/tmp')

    def test_symlink_ancestor(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, 'real').mkdir(mode=0o700)
            Path(d, 'link').symlink_to(Path(d, 'real'))
            with self.assertRaises(OSError): g.Store(str(Path(d, 'link')))

    def test_versioned_authorized_reset(self):
        with tempfile.TemporaryDirectory() as repo:
            def git(*args):
                return subprocess.check_output(['git', '-C', repo, *args], stderr=subprocess.STDOUT).decode().strip()
            git('init', '-q'); git('config', 'user.name', 'fixture'); git('config', 'user.email', 'fixture@invalid')
            s = g.transition(g.transition(g.initial(B[0]), B[1]), B[2])
            record = dict(action='MANUAL_RESET_BOOT_GUARD', authorized=True, authorized_by='fixture root operator', reason='synthetic reset test', state_sha256=g.digest(s), boot_id=B[2])
            Path(repo, 'reset.json').write_text(json.dumps(record))
            git('add', 'reset.json'); git('commit', '-qm', 'Synthetic authorization fixture')
            commit = git('rev-parse', 'HEAD')
            with self.assertRaises(g.Closed): g.reset(copy.deepcopy(s), B[1], repo, commit, 'reset.json')
            reset = g.reset(copy.deepcopy(s), B[2], repo, commit, 'reset.json')
            self.assertEqual(reset['mode'], 'OBSERVE_ONLY')
            self.assertFalse(g.production_guard(reset)['allowed'])
            with self.assertRaises(g.Closed): g.reset(reset, B[2], repo, commit, 'reset.json')

    def test_concurrent_begin_idempotence_and_real_exit_codes(self):
        cli = str(Path(g.__file__).resolve())
        with tempfile.TemporaryDirectory() as d:
            def run(command, *extra, stdin=None):
                return subprocess.run([sys.executable, cli, command, '--state-dir', d, *extra], input=stdin, text=True, capture_output=True)
            self.assertEqual(run('status').returncode, 21)
            self.assertEqual(run('initialize').returncode, 0)
            self.assertEqual(run('initialize').returncode, 21)
            children = [subprocess.Popen([sys.executable, cli, 'begin', '--state-dir', d], stdout=subprocess.PIPE) for _ in range(8)]
            for child in children:
                output = child.communicate()[0]
                self.assertEqual(child.returncode, 0)
                self.assertEqual(json.loads(output)['state']['pending_streak'], 1)
            self.assertEqual(run('write-guard').returncode, 23)
            self.assertEqual(run('stable', stdin=json.dumps(observation(B[0]))).returncode, 21)
            self.assertEqual(run('manual-reset').returncode, 21)
            with g.Store(d) as st:
                s = st.load(); s['mode'] = 'READ_ONLY_SAFE'; s['reason'] = 'SYNTHETIC_SAFE_FIXTURE'; st.save(s)
            self.assertEqual(run('status').returncode, 20)
            self.assertEqual(run('write-guard').returncode, 23)
            self.assertEqual(run('stable', '--authorized-observer', stdin='{}').returncode, 21)

if __name__ == '__main__': unittest.main(verbosity=2)
