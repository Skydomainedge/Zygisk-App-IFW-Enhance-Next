#!/usr/bin/env python3
"""Offline native transport fixture build/test (host + optional Android cross-link)."""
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
    TC = tc.resolve_host_toolchain()
    env = dict(os.environ, LC_ALL="C.UTF-8", TZ="UTC")
    with tempfile.TemporaryDirectory(prefix="ifw-transport-") as td:
        out = pathlib.Path(td)
        subprocess.run(
            [str(TC["clangxx"]), "-std=c++17", "-Wall", "-Wextra", "-Werror", "-O2",
             str(D / "fixture.cpp"), "-o", str(out / "fixture-host")],
            cwd=D, env=env, check=True,
        )
        p = subprocess.run([str(out / "fixture-host")], cwd=D, env=env, capture_output=True, text=True, check=True)
        print(p.stdout, end="")
    print(json.dumps({"status": "PASS", "host_tests": "PASS"}))


if __name__ == "__main__":
    main()
