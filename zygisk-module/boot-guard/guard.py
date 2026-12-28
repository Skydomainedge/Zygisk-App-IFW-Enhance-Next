#!/usr/bin/env python3
"""Root-only, offline boot bookkeeping. NEVER authorizes production writes."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import uuid

BLOCKED = 'PRODUCTION_BLOCKED'
UUID = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')

class Closed(Exception):
    pass

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()

def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def boot_id(value):
    if not isinstance(value, str) or not UUID.fullmatch(value) or str(uuid.UUID(value)) != value:
        raise Closed('INVALID_BOOT_ID')
    return value

def validate(s):
    keys = {'schema', 'boot_id', 'seen_boot_ids', 'pending', 'pending_streak', 'mode', 'reason', 'reset_records', 'last_observation'}
    if not isinstance(s, dict) or set(s) != keys or s['schema'] != 1:
        raise Closed('INVALID_STATE_SCHEMA')
    boot_id(s['boot_id'])
    seen = s['seen_boot_ids']
    if not isinstance(seen, list) or not seen or len(set(seen)) != len(seen):
        raise Closed('INVALID_BOOT_HISTORY')
    for b in seen:
        boot_id(b)
    if seen[-1] != s['boot_id'] or type(s['pending']) is not bool or type(s['pending_streak']) is not int:
        raise Closed('INVALID_PENDING_STATE')
    if s['pending_streak'] < 0 or s['pending'] != (s['pending_streak'] > 0):
        raise Closed('INVALID_PENDING_STREAK')
    if s['mode'] not in ('OBSERVE_ONLY', 'READ_ONLY_SAFE') or not isinstance(s['reason'], str) or not isinstance(s['reset_records'], list):
        raise Closed('INVALID_MODE')
    if s['pending_streak'] >= 3 and s['mode'] != 'READ_ONLY_SAFE':
        raise Closed('UNSAFE_STATE')
    return s

def initial(b):
    return dict(schema=1, boot_id=boot_id(b), seen_boot_ids=[b], pending=True,
                pending_streak=1, mode='OBSERVE_ONLY', reason='EXPLICIT_INITIALIZATION_NO_PRIOR_HISTORY',
                reset_records=[], last_observation=None)

def transition(s, b):
    validate(s)
    boot_id(b)
    if b == s['boot_id']:
        return s
    if b in s['seen_boot_ids']:
        raise Closed('BOOT_ID_ROLLBACK_OR_REPLAY')
    previous = s['pending_streak']
    s['seen_boot_ids'].append(b)
    s['boot_id'] = b
    s['pending'] = True
    s['pending_streak'] = previous + 1
    s['last_observation'] = None
    if previous >= 2:
        s['mode'] = 'READ_ONLY_SAFE'
        s['reason'] = 'TWO_PREVIOUS_BOOTS_PENDING_NOT_CLEARED'
    elif s['mode'] != 'READ_ONLY_SAFE':
        s['reason'] = 'NEW_BOOT_PENDING_TRUSTED_OBSERVATION'
    return validate(s)

def stable(s, b, observation):
    validate(s)
    if b != s['boot_id']:
        raise Closed('OBSERVATION_BOOT_MISMATCH_RUN_BEGIN_FIRST')
    if s['mode'] == 'READ_ONLY_SAFE':
        raise Closed('SAFE_LATCH_REQUIRES_AUTHORIZED_VERSIONED_MANUAL_RESET')
    # This is an explicit assertion from an authorized ROOT observer, not marker detection.
    if not isinstance(observation, dict) or observation.get('boot_id') != b or observation.get('stable') is not True or observation.get('trust') != 'AUTHORIZED_ROOT_OBSERVER':
        raise Closed('UNTRUSTED_STABILITY_INPUT')
    for field in ('observer', 'method', 'evidence'):
        if not isinstance(observation.get(field), str) or not observation[field].strip():
            raise Closed('MISSING_EXPLICIT_STABILITY_EVIDENCE')
    s.update(pending=False, pending_streak=0, last_observation=observation,
             reason='EXPLICIT_TRUSTED_OBSERVER_ASSERTION_NOT_INDEPENDENT_SYSTEM_PROOF')
    return s

def production_guard(s=None):
    return {'allowed': False, 'reason': BLOCKED, 'activation_api': False}

class Store:
    def __init__(self, directory):
        if os.geteuid() != 0:
            raise Closed('ROOT_REQUIRED')
        self.path = Path(os.path.abspath(directory))
        # Walk using pinned directory FDs: never resolve a symlink, including ancestors.
        self.fd = os.open('/', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            for part in self.path.parts[1:]:
                next_fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=self.fd)
                os.close(self.fd)
                self.fd = next_fd
            st = os.fstat(self.fd)
            if st.st_uid != 0 or stat.S_IMODE(st.st_mode) != 0o700:
                raise Closed('STATE_DIRECTORY_MUST_BE_ROOT_0700')
        except Exception:
            os.close(self.fd)
            raise
        self.lock = None

    def __enter__(self):
        self.lock = os.open('lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600, dir_fd=self.fd)
        self.check(self.lock)
        fcntl.flock(self.lock, fcntl.LOCK_EX)
        return self

    def __exit__(self, *args):
        if self.lock is not None:
            os.close(self.lock)
        os.close(self.fd)

    def check(self, fd):
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != 0 or stat.S_IMODE(st.st_mode) != 0o600 or st.st_nlink != 1:
            raise Closed('INSECURE_STATE_FILE')

    def load(self):
        try:
            fd = os.open('state.json', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=self.fd)
        except FileNotFoundError:
            raise Closed('INITIAL_STATE_MISSING_EXPLICIT_INITIALIZE_REQUIRED')
        with os.fdopen(fd, 'rb') as f:
            self.check(f.fileno())
            raw = f.read(1048577)
        if len(raw) > 1048576:
            raise Closed('STATE_TOO_LARGE')
        try:
            envelope = json.loads(raw)
            if set(envelope) != {'state', 'sha256'} or envelope['sha256'] != digest(envelope['state']):
                raise Closed('STATE_HASH_MISMATCH')
            return validate(envelope['state'])
        except (ValueError, TypeError, KeyError) as e:
            raise Closed('CORRUPT_STATE') from e

    def save(self, s):
        validate(s)
        # Check destination even though rename itself would not follow a symlink.
        try:
            fd = os.open('state.json', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=self.fd)
        except FileNotFoundError:
            pass
        else:
            try:
                self.check(fd)
            finally:
                os.close(fd)
        name = '.tmp-' + uuid.uuid4().hex
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=self.fd)
        try:
            with os.fdopen(fd, 'wb') as f:
                f.write(canonical({'state': s, 'sha256': digest(s)}) + b'\n')
                f.flush()
                os.fsync(f.fileno())
            os.rename(name, 'state.json', src_dir_fd=self.fd, dst_dir_fd=self.fd)
            os.fsync(self.fd)
        finally:
            try:
                os.unlink(name, dir_fd=self.fd)
            except FileNotFoundError:
                pass

def reset(s, b, repo, commit, record_path):
    if not re.fullmatch(r'[0-9a-f]{40}', commit) or not re.fullmatch(r'[A-Za-z0-9_./-]+', record_path) or record_path.startswith('/') or '..' in record_path.split('/'):
        raise Closed('INVALID_VERSIONED_RESET_REFERENCE')
    data = subprocess.check_output(['git', '-C', repo, 'show', commit + ':' + record_path], timeout=10)
    record = json.loads(data)
    if record.get('action') != 'MANUAL_RESET_BOOT_GUARD' or record.get('authorized') is not True or not record.get('authorized_by') or not record.get('reason') or record.get('state_sha256') != digest(s) or record.get('boot_id') != b or b != s['boot_id']:
        raise Closed('RESET_AUTHORIZATION_OR_STATE_MISMATCH')
    reference = {'commit': commit, 'path': record_path, 'record_sha256': hashlib.sha256(data).hexdigest()}
    if reference in s['reset_records']:
        raise Closed('RESET_AUTHORIZATION_REPLAY')
    s['reset_records'].append(reference)
    s.update(mode='OBSERVE_ONLY', reason='EXPLICIT_VERSIONED_AUTHORIZED_MANUAL_RESET_PRODUCTION_STILL_BLOCKED', pending=True, pending_streak=1, last_observation=None)
    return validate(s)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('command', choices=['initialize', 'begin', 'status', 'stable', 'manual-reset', 'write-guard'])
    p.add_argument('--state-dir', required=True)
    p.add_argument('--authorized-observer', action='store_true')
    p.add_argument('--repo')
    p.add_argument('--commit')
    p.add_argument('--record-path')
    a = p.parse_args()
    try:
        b = boot_id(Path('/proc/sys/kernel/random/boot_id').read_text().strip())
        with Store(a.state_dir) as store:
            if a.command == 'initialize':
                try:
                    store.load()
                except Closed as e:
                    if str(e) != 'INITIAL_STATE_MISSING_EXPLICIT_INITIALIZE_REQUIRED':
                        raise
                else:
                    raise Closed('STATE_ALREADY_INITIALIZED')
                s = initial(b)
                store.save(s)
            else:
                s = store.load()
                if a.command == 'begin':
                    before = digest(s)
                    s = transition(s, b)
                    if digest(s) != before:
                        store.save(s)
                elif a.command == 'stable':
                    if not a.authorized_observer:
                        raise Closed('EXPLICIT_ROOT_OBSERVER_AUTHORIZATION_REQUIRED')
                    s = stable(s, b, json.load(sys.stdin))
                    store.save(s)
                elif a.command == 'manual-reset':
                    if not all((a.repo, a.commit, a.record_path)):
                        raise Closed('VERSIONED_AUTHORIZATION_REQUIRED')
                    s = reset(s, b, a.repo, a.commit, a.record_path)
                    store.save(s)
            print(json.dumps({'state': s, 'state_sha256': digest(s), 'current_boot_id': b, 'boot_matches': b == s['boot_id'], 'production_guard': production_guard(s)}, sort_keys=True))
            if a.command == 'write-guard':
                return 23
            return 20 if s['mode'] == 'READ_ONLY_SAFE' else 0
    except Exception as e:
        print(json.dumps({'mode': 'READ_ONLY_SAFE', 'reason': str(e), 'production_guard': production_guard()}))
        return 21

if __name__ == '__main__':
    sys.exit(main())
