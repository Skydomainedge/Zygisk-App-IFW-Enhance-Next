#!/usr/bin/env python3
"""Build Boot Guard v1 host test binary (and optional Android arm64-v8a / x86_64 PIE binary)
and run the full 40+ host security fixture suite."""
import argparse
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import tempfile

D = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(D.parent / "production-adapter"))
import toolchain as tc


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=pathlib.Path)
    parser.add_argument("--abi", choices=["arm64-v8a", "x86_64"], default="arm64-v8a")
    parser.add_argument("--host-only", action="store_true", help="Compile and verify host fixtures only (no NDK required)")
    args = parser.parse_args()

    TC = tc.resolve_host_toolchain() if args.host_only else tc.resolve_toolchain()
    O = args.output_dir.resolve() if args.output_dir else D / ("c-evidence" if args.abi == "arm64-v8a" else "c-evidence-x86_64")
    O.mkdir(parents=True, exist_ok=True)

    commands = []

    def run(argv):
        argv = list(map(str, argv))
        r = subprocess.run(argv, cwd=D, capture_output=True, text=True)
        commands.append(dict(argv=argv, exit=r.returncode, stdout=r.stdout, stderr=r.stderr))
        if r.returncode:
            raise RuntimeError(f"Command failed ({r.returncode}): {argv}\n{r.stderr}")
        return r.stdout

    flags = ["-std=c11", "-O2", "-Wall", "-Wextra", "-Werror"]
    run([TC["clang"], *flags, "-DHOST_FIXTURE", D / "guard.c", "-o", O / "guard-host"])

    android_linked = False
    if not args.host_only:
        S = TC["ndk_sysroot"]
        if args.abi == "arm64-v8a":
            triple, target, out_bin = "aarch64-linux-android", "aarch64-linux-android26", "guard-android"
        else:
            triple, target, out_bin = "x86_64-linux-android", "x86_64-linux-android26", "guard-android-x86_64"
        L = S / "usr/lib" / triple / "26"
        run([
            TC["clang"], "--target=" + target, "--sysroot=" + str(S),
            "-isystem", S / "usr/include" / triple, "--ld-path=" + str(TC["lld"]),
            "-nostdlib", "-fPIE", "-pie", *flags,
            L / "crtbegin_dynamic.o", D / "guard.c", "-L" + str(L), "-lc", L / "crtend_android.o",
            "-Wl,--no-undefined,-z,relro,-z,now,-z,noexecstack,-z,max-page-size=16384",
            "-o", O / out_bin,
        ])
        run([TC["readelf"], "-h", "-l", "-d", O / out_bin])
        android_linked = True

    cases = []
    B = ["00000000-0000-4000-8000-%012d" % i for i in range(1, 5)]
    with tempfile.TemporaryDirectory() as td:
        p = pathlib.Path(td)
        p.chmod(0o700)

        def cli(name, cmd, expected=0, b=B[0], extra=(), path=p, check=None):
            argv = [str(O / "guard-host"), cmd, "--protocol", "1", "--state-dir", str(path), *extra]
            env = dict(os.environ, BG_FIXTURE_BOOT=b)
            r = subprocess.run(argv, env=env, capture_output=True, text=True)
            j = json.loads(r.stdout)
            ok = r.returncode == expected and (check(j) if check else True)
            cases.append(dict(name=name, argv=argv, actual_exit=r.returncode, expected_exit=expected, output=j, passed=ok))
            assert ok, (name, r.stdout, r.returncode)
            return j

        cli("missing is not initialized", "current-status", 21)
        cli("explicit init", "init", check=lambda j: j["pending_count"] == 1 and j["generation"] == 1)
        raw = (p / "state.bin").read_bytes()
        assert hashlib.sha256(raw[:-32]).digest() == raw[-32:]
        cli("refuse duplicate init", "init", 21)
        cli("same boot idempotent", "begin", check=lambda j: j["generation"] == 1)
        cli("second boot pending", "begin", b=B[1], check=lambda j: j["pending_count"] == 2)
        cli("third boot latch", "begin", b=B[2], check=lambda j: j["state"] == "READ_ONLY_SAFE" and j["pending_count"] == 3)
        cli("latched status read only valid", "current-status", b=B[2], check=lambda j: j["guard_verified"] and not j["production_writes"])
        cli("safe cannot stable unlock", "stable", 21, b=B[2], extra=["--trusted-observation-sha256", "a" * 64])
        cli("safe cannot write", "write-guard", 23, b=B[2])
        safe = (p / "state.bin").read_bytes()
        cli("reset requires operator confirmation", "reset", 21, b=B[2])
        assert (p / "state.bin").read_bytes() == safe
        cli("confirmation not valid for stable", "stable", 21, b=B[2], extra=["--confirm-operator", "--trusted-observation-sha256", "a" * 64])
        cli("reset wrong boot rejected", "reset", 21, b=B[3], extra=["--confirm-operator"])
        assert (p / "state.bin").read_bytes() == safe
        audit = p / "reset-4.json"
        audit.symlink_to("/etc/passwd")
        cli("audit symlink refuses reset", "reset", 21, b=B[2], extra=["--confirm-operator"])
        assert (p / "state.bin").read_bytes() == safe
        audit.unlink()
        os.mkfifo(audit, 0o600)
        cli("audit fifo refuses reset without blocking", "reset", 21, b=B[2], extra=["--confirm-operator"])
        assert (p / "state.bin").read_bytes() == safe
        audit.unlink()
        j = cli("operator reset preserves boot history and increments generation", "reset", b=B[2], extra=["--confirm-operator"],
                check=lambda j: j["generation"] == 4 and j["history_count"] == 3 and j["pending_count"] == 1 and j["state"] == "READ_ONLY_PRODUCTION_BLOCKED")
        ar = json.loads(audit.read_text())
        assert audit.stat().st_mode & 0o777 == 0o600
        assert ar["before_digest"] == hashlib.sha256(safe[:-32]).hexdigest() and ar["after_digest"] == j["digest"]
        cli("reset cannot silently repeat", "reset", 21, b=B[2], extra=["--confirm-operator"])
        cli("reset does not authorize production", "write-guard", 23, b=B[2])
        cli("reset still needs observation", "stable", 21, b=B[2])
        cli("real observation fixture after explicit reset", "stable", b=B[2], extra=["--trusted-observation-sha256", "c" * 64],
            check=lambda j: j["generation"] == 5 and not j["pending"])
        (p / "state.bin").write_bytes(safe)
        cli("retained audit cannot be overwritten", "reset", 21, b=B[2], extra=["--confirm-operator"])
        assert (p / "state.bin").read_bytes() == safe
        exhausted = bytearray(safe[:-32])
        exhausted[32:40] = (2**64 - 1).to_bytes(8, "little")
        exhausted = bytes(exhausted) + hashlib.sha256(exhausted).digest()
        (p / "state.bin").write_bytes(exhausted)
        cli("reset generation overflow refuses mutation", "reset", 21, b=B[2], extra=["--confirm-operator"])
        assert (p / "state.bin").read_bytes() == exhausted
        (p / "state.bin").write_bytes(safe)

        cli("replay rejected", "begin", 21, b=B[0])
        cli("invalid uuid", "begin", 21, b="INVALID")
        cli("wrong boot status", "current-status", 21, b=B[3])
        cli("no activation", "activate", 21, b=B[2])
        state = p / "state.bin"
        good = state.read_bytes()
        state.write_bytes(good[:-1] + bytes([good[-1] ^ 1]))
        cli("corrupt hash", "current-status", 21, b=B[2], check=lambda j: not j["guard_verified"])
        cli("corrupt cannot init", "init", 21, b=B[2])
        cli("reset cannot repair corrupt state", "reset", 21, b=B[2], extra=["--confirm-operator"])
        state.write_bytes(good[:20])
        cli("truncation failclosed", "current-status", 21, b=B[2])
        state.write_bytes(good)
        state.chmod(0o644)
        cli("permissions failclosed", "current-status", 21, b=B[2])
        state.chmod(0o600)
        state.unlink()
        state.symlink_to("/etc/passwd")
        cli("state symlink rejected", "current-status", 21, b=B[2])
        state.unlink()
        state.write_bytes(good)
        state.chmod(0o600)
        (p / "lock").unlink()
        (p / "lock").symlink_to("/etc/passwd")
        cli("lock symlink rejected", "current-status", 21, b=B[2])
        (p / "lock").unlink()
        link = p / "directory-link"
        link.symlink_to(p)
        cli("directory symlink rejected", "current-status", 21, b=B[2], path=link)
        link.unlink()
        state.unlink()
        os.mkfifo(state, 0o600)
        cli("fifo rejected without blocking", "current-status", 21, b=B[2])
        state.unlink()
        cli("fresh explicit fixture init", "init")
        cli("marker not stability", "stable", 21)
        cli("explicit trusted stable fixture ONLY", "stable", extra=["--trusted-observation-sha256", "b" * 64], check=lambda j: j["pending_count"] == 0)
        cli("stable same boot not repending", "begin", check=lambda j: j["pending_count"] == 0)
        cli("next boot counts one after clear", "begin", b=B[1], check=lambda j: j["pending_count"] == 1)
        assert all(not x["output"]["production_writes"] for x in cases)

    (O / "commands.json").write_text(json.dumps(commands, indent=2) + "\n", encoding="utf-8")
    (O / "host-cases.json").write_text(json.dumps(cases, indent=2) + "\n", encoding="utf-8")
    receipt = dict(
        abi=args.abi,
        host_cases=len(cases),
        all_passed=all(x["passed"] for x in cases),
        android_link=android_linked,
    )
    (O / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
