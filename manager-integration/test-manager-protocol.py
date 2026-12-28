#!/usr/bin/env python3
"""Host verification for manager-integration separated 3-layer status protocol (Guard / Module / PMS)."""
import argparse
import json
import pathlib
import subprocess
import sys
import tempfile

R = pathlib.Path(__file__).resolve().parent
P = R.parent
sys.path.insert(0, str(P / "production-adapter"))
import toolchain as tc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host-only", action="store_true", help="Skip android.jar compile check")
    ap.add_argument("--guard-cases", type=pathlib.Path, default=P / "boot-guard/c-evidence/host-cases.json")
    args = ap.parse_args()

    TC = tc.resolve_host_toolchain() if args.host_only else tc.resolve_toolchain()
    JAVAC = TC["java_home"] / "bin" / "javac"
    JAVA = TC["java_home"] / "bin" / "java"

    with tempfile.TemporaryDirectory(prefix="mgr-proto-") as td:
        W = pathlib.Path(td)
        test_cls = W / "testclasses"
        android_cls = W / "androidclasses"
        test_cls.mkdir()
        android_cls.mkdir()

        subprocess.run(
            [str(JAVAC), "--release", "17", "-proc:none", "-encoding", "UTF-8",
             "-d", str(test_cls),
             str(R / "Protocol.java"), str(R / "ProtocolTest.java"),
             str(R / "RootClient.java"), str(R / "RootClientTest.java")],
            check=True,
        )
        subprocess.run([str(JAVA), "-cp", str(test_cls), "managerintegration.RootClientTest"], check=True)

        assert args.guard_cases.is_file(), f"Missing guard host-cases.json: {args.guard_cases} (run boot-guard/build_c.py first)"
        cases = json.loads(args.guard_cases.read_text(encoding="utf-8"))
        samples = []

        def walk(x):
            if isinstance(x, dict):
                for k, v in x.items():
                    if k in ("stdout", "output") and isinstance(v, (str, dict)):
                        try:
                            obj = json.loads(v) if isinstance(v, str) else v
                            if isinstance(obj, dict) and obj.get("guard_verified") is True:
                                sp = W / f"c-host-{len(samples)}.json"
                                sp.write_text(v if isinstance(v, str) else json.dumps(v), encoding="utf-8")
                                samples.append(str(sp))
                        except (ValueError, TypeError):
                            pass
                    else:
                        walk(v)
            elif isinstance(x, list):
                for a in x:
                    walk(a)

        walk(cases)
        assert samples, "No real C host Guard output samples found"
        subprocess.run([str(JAVA), "-cp", str(test_cls), "managerintegration.ProtocolTest", *samples], check=True)

        if not args.host_only:
            subprocess.run(
                [str(JAVAC), "--release", "17", "-proc:none", "-encoding", "UTF-8",
                 "-classpath", str(TC["android_jar"]),
                 "-d", str(android_cls),
                 str(R / "Safety.java"), str(R / "Protocol.java"), str(R / "RootClient.java"), str(R / "IfwRulesBridge.java")],
                check=True,
            )
            print(f"PASS Safety+Protocol+RootClient+IfwRulesBridge compiled cleanly against android.jar (samples={len(samples)})")
        else:
            print(f"PASS host ProtocolTest + RootClientTest (samples={len(samples)})")


if __name__ == "__main__":
    main()
