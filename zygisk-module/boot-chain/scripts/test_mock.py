#!/usr/bin/env python3
"""Execute boot-chain lifecycle scripts against isolated mock commands; NEVER accesses device state."""
import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
MOCK = '''#!/usr/bin/env python3
import json, pathlib, sys
p = pathlib.Path(__file__).parent / 'state.json'
s = json.loads(p.read_text())
a = sys.argv[1:]
cmd = pathlib.Path(sys.argv[0]).name
s.setdefault('calls', []).append([cmd] + a)
rc = 0
out = ''
if cmd == 'guard':
    op = a[0]
    if op == 'begin' and not s.get('begun'):
        s['begun'] = True
        s['count'] = s.get('prior', 0) + 1
        s['safe'] = s.get('prior', 0) >= 2
    if op == 'stable':
        if s.get('safe') or s.get('stable_refuse'):
            rc = 21
        else:
            s['pending'] = False
            s['digest'] = a[-1]
    out = json.dumps(dict(
        protocol=1,
        guard_verified=not s.get('invalid'),
        state='READ_ONLY_SAFE' if s.get('safe') else 'READ_ONLY_PRODUCTION_BLOCKED',
        production_writes=False,
        persisted_policy='PRODUCTION_BLOCKED',
        boot_id=s['boot'],
        pending=s.get('pending', True),
        pending_count=s.get('count', 1),
        trusted_observation_digest=s.get('digest', ''),
    ), separators=(',', ':'))
    if s.get('begin_fail') and op == 'begin':
        rc = 21
elif cmd == 'getprop':
    if a[0] == 'sys.boot_completed':
        s['sys_samples'] = s.get('sys_samples', 0) + 1
        out = '0' if s['sys_samples'] <= s.get('sys_delay', 0) else s.get('sys', '1')
    else:
        out = s.get('dev', '')
    if s.get('denied'):
        rc = 1
        out = ''
elif cmd == 'service':
    out = 'Service activity: ' + ('not found' if s.get('activity_bad') else 'found')
elif cmd == 'ps':
    s['samples'] = s.get('samples', 0) + 1
    pid = 123 + s['samples'] if s.get('flap') else 123
    out = 'PID NAME\\n%d system_server' % pid
    if s.get('ps_denied'):
        rc = 1
p.write_text(json.dumps(s))
print(out)
sys.exit(rc)
'''


def digest(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def case(name, opts, expect, stable):
    with tempfile.TemporaryDirectory(prefix="ifw-boot-chain-mock-") as td:
        t = pathlib.Path(td)
        m = t / "module"
        shutil.copytree(ROOT / "module", m)
        b = t / "bin"
        b.mkdir()
        for c in ["guard", "getprop", "service", "ps"]:
            p = b / c
            p.write_text(MOCK, encoding="utf-8")
            p.chmod(0o700)
        (b / "sleep").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        (b / "sleep").chmod(0o700)
        boot = "11111111-1111-4111-8111-111111111111"
        (t / "boot").write_text(boot + "\n", encoding="utf-8")
        cfg = dict(boot=boot, **opts)
        (b / "state.json").write_text(json.dumps(cfg), encoding="utf-8")
        p = m / "common.sh"
        text = (
            p.read_text(encoding="utf-8")
            .replace("PATH=/system/bin:/system/xbin", f"PATH={b}:/usr/bin:/bin")
            .replace("/system/bin/toybox timeout -s KILL 3", "/usr/bin/timeout -s KILL 3")
            .replace("GUARD=/data/adb/intent-tools-boot-guard/bin/guard", f"GUARD={b}/guard")
            .replace("BOOT_FILE=/proc/sys/kernel/random/boot_id", f"BOOT_FILE={t}/boot")
        )
        text = re.sub(r"EXPECTED=[0-9a-f]{64}", "EXPECTED=" + ("0" * 64 if opts.get("bad_hash") else digest(b / "guard")), text)
        p.write_text(text, encoding="utf-8")
        p = m / "service.sh"
        p.write_text(p.read_text(encoding="utf-8").replace("BOOT_WAIT_LIMIT=600", "BOOT_WAIT_LIMIT=4"), encoding="utf-8")

        begin = subprocess.run(["/bin/sh", str(m / "post-fs-data.sh")], capture_output=True, timeout=10)
        result = subprocess.run(["/bin/sh", str(m / "service.sh")], capture_output=True, timeout=30)
        state = json.loads((b / "state.json").read_text(encoding="utf-8"))
        calls = [x for x in state.get("calls", []) if x[:2] == ["guard", "stable"]]
        assert (result.returncode == 0) == expect, (name, begin.returncode, result.returncode, begin.stderr.decode() + result.stderr.decode())
        assert len(calls) == stable, (name, calls)
        assert not any(x[:2] in (["guard", "reset"], ["guard", "init"]) for x in state.get("calls", []))
        if opts.get("sys_delay") == 2:
            assert state["sys_samples"] >= 4
        # Whole-stage lock prevents a second stable attempt even after refusal.
        replay = subprocess.run(["/bin/sh", str(m / "service.sh")], capture_output=True, timeout=5)
        assert replay.returncode != 0
        assert len([x for x in json.loads((b / "state.json").read_text(encoding="utf-8")).get("calls", []) if x[:2] == ["guard", "stable"]]) == stable
        if expect and stable:
            d = m / "runtime" / f"{boot}-observe"
            ev = d / "evidence.json"
            obj = json.loads(ev.read_text(encoding="utf-8"))
            assert calls[0][-1] == digest(ev)
            assert obj["commands_sha256"] == digest(d / "pre-stable-commands.jsonl")
            for event in map(json.loads, (d / "commands.jsonl").read_text(encoding="utf-8").splitlines()):
                for ext, key in [("out", "stdout_sha256"), ("err", "stderr_sha256"), ("argv", "argv_sha256")]:
                    f = list(d.glob(str(event["event"]) + "-*." + ext))
                    assert len(f) == 1 and digest(f[0]) == event[key]
        return dict(name=name, passed=True, begin_exit=begin.returncode, service_exit=result.returncode, stable_mock_calls=len(calls))


def main():
    cases = [
        ("positive", {}, True, 1),
        ("waits-for-real-boot-completed", {"sys_delay": 2}, True, 1),
        ("boot-completed-wait-timeout", {"sys_delay": 5}, False, 0),
        ("optional-dev-one", {"dev": "1"}, True, 1),
        ("safe-two-old-pending", {"prior": 2}, False, 0),
        ("sys-zero", {"sys": "0"}, False, 0),
        ("dev-zero", {"dev": "0"}, False, 0),
        ("permission-denied", {"denied": True}, False, 0),
        ("ps-denied", {"ps_denied": True}, False, 0),
        ("activity-missing", {"activity_bad": True}, False, 0),
        ("pid-flaps", {"flap": True}, False, 0),
        ("hash-mismatch", {"bad_hash": True}, False, 0),
        ("invalid-state", {"invalid": True}, False, 0),
        ("begin-failed", {"begin_fail": True}, False, 0),
        ("already-stable", {"pending": False}, True, 0),
        ("stable-refused-once", {"stable_refuse": True}, False, 1),
    ]
    results = [case(*c) for c in cases]
    print(json.dumps(dict(all_passed=True, count=len(results), cases=results), indent=2))


if __name__ == "__main__":
    main()
