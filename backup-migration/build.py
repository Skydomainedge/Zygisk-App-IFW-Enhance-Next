#!/usr/bin/env python3
"""Compile StrictBackup and run all strict JSON backup validation fixtures."""
import argparse
import json
import os
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "production-adapter"))
import toolchain as tc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host-only", action="store_true", help="Compile & run JVM host fixtures only (skip d8)")
    args = ap.parse_args()

    TC = tc.resolve_host_toolchain() if args.host_only else tc.resolve_toolchain()
    J = TC["java_home"] / "bin"

    with tempfile.TemporaryDirectory(prefix="backup-migration-") as td:
        out = pathlib.Path(td)
        (out / "classes").mkdir()
        (out / "dex").mkdir()
        subprocess.run(
            [str(J / "javac"), "--release", "17", "-encoding", "UTF-8", "-proc:none",
             "-d", str(out / "classes"),
             str(HERE / "src/migration/StrictBackup.java"),
             str(HERE / "tests/HostTest.java")],
            check=True,
        )
        env = dict(os.environ, HOST_CLASSES=str(out / "classes"), PYTHONDONTWRITEBYTECODE="1")
        env["PATH"] = str(J) + os.pathsep + env.get("PATH", "")
        res = subprocess.run([sys.executable, str(HERE / "tests/test_host.py")], env=env, capture_output=True, text=True, check=True)
        parsed = json.loads(res.stdout)

        if not args.host_only:
            subprocess.run(
                [str(J / "java"), "-cp", str(TC["d8_jar"]), "com.android.tools.r8.D8",
                 "--min-api", "32", "--lib", str(TC["android_jar"]),
                 "--output", str(out / "dex"),
                 *map(str, sorted((out / "classes/migration").glob("*.class")))],
                check=True,
            )
        print(json.dumps({"result": "PASS", "host_fixtures": parsed["fixture_count"], "dex_built": not args.host_only}, indent=2))


if __name__ == "__main__":
    main()
