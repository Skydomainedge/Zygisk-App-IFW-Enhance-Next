#!/usr/bin/env python3
"""Self-contained host verification for manager-app 3-layer separated status protocol (Guard / Module / PMS).

Strictly decoupled from `zygisk-module/`: resolves JDK/Android SDK directly from environment
and loads verified Boot Guard v1 protocol fixtures from `fixtures/guard-protocol-v1-samples.json`.
"""
import argparse
import json
import os
import pathlib
import shutil
import subprocess
import tempfile

R = pathlib.Path(__file__).resolve().parent


def find_jdk() -> pathlib.Path:
    for cand in (
        os.environ.get("JAVA_HOME"),
        "/usr/lib/jvm/java-21-openjdk-amd64",
        "/usr/lib/jvm/java-21-openjdk-arm64",
        "/usr/lib/jvm/temurin-21-jdk-amd64",
    ):
        if cand and (pathlib.Path(cand) / "bin" / ("javac.exe" if os.name == "nt" else "javac")).exists():
            return pathlib.Path(cand)
    javac = shutil.which("javac")
    if javac:
        return pathlib.Path(javac).resolve().parent.parent
    raise FileNotFoundError("JDK 17/21 not found; set JAVA_HOME")


def find_android_jar() -> pathlib.Path:
    if os.environ.get("ANDROID_JAR") and pathlib.Path(os.environ["ANDROID_JAR"]).is_file():
        return pathlib.Path(os.environ["ANDROID_JAR"])
    for root in (
        os.environ.get("ANDROID_SDK_ROOT"),
        os.environ.get("ANDROID_HOME"),
        os.path.expanduser("~/Android/Sdk"),
        "/usr/local/lib/android/sdk",
    ):
        if not root:
            continue
        for api in ("36", "35", "34"):
            p = pathlib.Path(root) / f"platforms/android-{api}/android.jar"
            if p.is_file():
                return p
    raise FileNotFoundError("android.jar not found; set ANDROID_SDK_ROOT or ANDROID_JAR")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host-only", action="store_true", help="Skip android.jar compile check")
    ap.add_argument(
        "--guard-samples",
        type=pathlib.Path,
        default=R / "fixtures/guard-protocol-v1-samples.json",
    )
    args = ap.parse_args()

    J = find_jdk() / "bin"
    JAVAC = J / ("javac.exe" if os.name == "nt" else "javac")
    JAVA = J / ("java.exe" if os.name == "nt" else "java")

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

        assert args.guard_samples.is_file(), f"Missing fixture file: {args.guard_samples}"
        raw = json.loads(args.guard_samples.read_text(encoding="utf-8"))
        sample_objs = raw["samples"] if isinstance(raw, dict) and "samples" in raw else raw
        samples = []
        for idx, obj in enumerate(sample_objs):
            assert isinstance(obj, dict) and obj.get("guard_verified") is True
            sp = W / f"guard-sample-{idx}.json"
            sp.write_text(json.dumps(obj, separators=(",", ":")), encoding="utf-8")
            samples.append(str(sp))
        assert samples, "No Guard v1 protocol samples loaded"
        subprocess.run([str(JAVA), "-cp", str(test_cls), "managerintegration.ProtocolTest", *samples], check=True)

        if not args.host_only:
            android_jar = find_android_jar()
            subprocess.run(
                [str(JAVAC), "--release", "17", "-proc:none", "-encoding", "UTF-8",
                 "-classpath", str(android_jar),
                 "-d", str(android_cls),
                 str(R / "Safety.java"), str(R / "Protocol.java"),
                 str(R / "RootClient.java"), str(R / "IfwRulesBridge.java")],
                check=True,
            )
            print(f"PASS Safety+Protocol+RootClient+IfwRulesBridge compiled cleanly against {android_jar.name} (samples={len(samples)})")
        else:
            print(f"PASS host ProtocolTest + RootClientTest (samples={len(samples)})")


if __name__ == "__main__":
    main()
