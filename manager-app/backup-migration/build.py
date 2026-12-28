#!/usr/bin/env python3
"""Self-contained compiler & fixture verifier for StrictBackup (`manager-app/backup-migration/`).

Strictly decoupled from `zygisk-module/`.
"""
import argparse
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent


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


def find_sdk_tools() -> tuple[pathlib.Path, pathlib.Path]:
    sdk_root = None
    for cand in (
        os.environ.get("ANDROID_SDK_ROOT"),
        os.environ.get("ANDROID_HOME"),
        os.path.expanduser("~/Android/Sdk"),
        "/usr/local/lib/android/sdk",
    ):
        if cand and pathlib.Path(cand).is_dir():
            sdk_root = pathlib.Path(cand)
            break
    if sdk_root is None:
        raise FileNotFoundError("Android SDK not found; set ANDROID_SDK_ROOT")
    android_jar = next(
        (sdk_root / f"platforms/android-{api}/android.jar" for api in ("36", "35", "34")
         if (sdk_root / f"platforms/android-{api}/android.jar").is_file()),
        None,
    )
    d8_jar = next(
        (v / "lib/d8.jar" for v in sorted((sdk_root / "build-tools").iterdir(), reverse=True)
         if (v / "lib/d8.jar").is_file()),
        None,
    ) if (sdk_root / "build-tools").is_dir() else None
    if not android_jar or not d8_jar:
        raise FileNotFoundError(f"android.jar or d8.jar missing under {sdk_root}")
    return android_jar, d8_jar


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host-only", action="store_true", help="Compile & run JVM host fixtures only (skip d8)")
    args = ap.parse_args()

    J = find_jdk() / "bin"
    JAVAC = J / ("javac.exe" if os.name == "nt" else "javac")
    JAVA = J / ("java.exe" if os.name == "nt" else "java")

    with tempfile.TemporaryDirectory(prefix="backup-migration-") as td:
        out = pathlib.Path(td)
        (out / "classes").mkdir()
        (out / "dex").mkdir()
        subprocess.run(
            [str(JAVAC), "--release", "17", "-encoding", "UTF-8", "-proc:none",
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
            android_jar, d8_jar = find_sdk_tools()
            subprocess.run(
                [str(JAVA), "-cp", str(d8_jar), "com.android.tools.r8.D8",
                 "--min-api", "32", "--lib", str(android_jar),
                 "--output", str(out / "dex"),
                 *map(str, sorted((out / "classes/migration").glob("*.class")))],
                check=True,
            )
        print(json.dumps({"result": "PASS", "host_fixtures": parsed["fixture_count"], "dex_built": not args.host_only}, indent=2))


if __name__ == "__main__":
    main()
