#!/usr/bin/env python3
"""Build & verify the Manager App release artifact strictly inside `manager-app/`.

Strictly decoupled from `zygisk-module/`: reads only `manager-app/` sources and the
shared cross-domain pairing contract in `contracts/release-train.json`.

Supported modes (auto-detected):
1. `android_apk` (automatic once the Gradle/Compose UI template lands at `manager-app/gradlew`):
   - Runs Gradle unit tests and `assembleRelease` with unified version train properties.
   - Verifies 16 KB page alignment (`zipalign -c -P 16 4`) and APK signature (`apksigner verify`)
     when signing credentials are supplied via environment variables.
   - Outputs `IFW-Enhance-Manager-<label>.apk` (or `-unsigned.apk`) + `app-receipt.json` + `SHA256SUMS`.
2. `core_sdk_bundle` (current pre-UI phase while the external UI modernization template is WIP):
   - Runs `manager-app/core-protocol/test-manager-protocol.py` and `manager-app/backup-migration/build.py`.
   - Compiles the clean-room Java core classes (`Safety`, `Protocol`, `RootClient`, `IfwRulesBridge`,
     `StrictBackup`) into a deterministic `ifw-manager-core.jar` + Android `--min-api 32` `classes.dex`
     paired with `release-pairing.json` and `README-APP-STATUS.txt`.
   - Outputs `IFW-Enhance-Manager-Core-<label>.zip` + `app-receipt.json` + `SHA256SUMS`.
"""
import argparse
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

APP_ROOT = pathlib.Path(__file__).resolve().parent.parent
REPO_ROOT = APP_ROOT.parent
TRAIN_PATH = REPO_ROOT / "contracts" / "release-train.json"
DEFAULT_DIST = APP_ROOT / "dist"


def load_release_train() -> dict:
    assert TRAIN_PATH.is_file(), f"Missing shared release contract: {TRAIN_PATH}"
    data = json.loads(TRAIN_PATH.read_text(encoding="utf-8"))
    assert data.get("schema") == 1, f"Unsupported release-train schema: {data.get('schema')}"
    return data


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: pathlib.Path) -> str:
    return sha256_bytes(p.read_bytes())


def git_head() -> str:
    try:
        return subprocess.check_output(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL
        ).strip()
    except Exception:
        return "UNKNOWN"


def find_jdk() -> pathlib.Path:
    exe = "javac.exe" if os.name == "nt" else "javac"
    for cand in (
        os.environ.get("JAVA_HOME"),
        "/usr/lib/jvm/java-21-openjdk-amd64",
        "/usr/lib/jvm/java-21-openjdk-arm64",
        "/usr/lib/jvm/temurin-21-jdk-amd64",
    ):
        if cand and (pathlib.Path(cand) / "bin" / exe).is_file():
            return pathlib.Path(cand)
    javac = shutil.which("javac")
    if javac:
        return pathlib.Path(javac).resolve().parent.parent
    raise FileNotFoundError("JDK 17/21 not found; set JAVA_HOME")


def find_sdk_root() -> pathlib.Path:
    for cand in (
        os.environ.get("ANDROID_SDK_ROOT"),
        os.environ.get("ANDROID_HOME"),
        os.path.expanduser("~/Android/Sdk"),
        "/usr/local/lib/android/sdk",
    ):
        if cand and pathlib.Path(cand).is_dir():
            return pathlib.Path(cand)
    raise FileNotFoundError("Android SDK not found; set ANDROID_SDK_ROOT")


def find_sdk_tools() -> tuple[pathlib.Path, pathlib.Path, pathlib.Path]:
    sdk_root = find_sdk_root()
    android_jar = next(
        (
            sdk_root / f"platforms/android-{api}/android.jar"
            for api in ("36", "35", "34")
            if (sdk_root / f"platforms/android-{api}/android.jar").is_file()
        ),
        None,
    )
    bt_root = sdk_root / "build-tools"
    build_tools = next(
        (
            v
            for v in sorted(bt_root.iterdir(), reverse=True)
            if v.is_dir() and (v / "lib/d8.jar").is_file()
        ),
        None,
    ) if bt_root.is_dir() else None
    if not android_jar or not build_tools:
        raise FileNotFoundError(f"android.jar or build-tools/*/lib/d8.jar missing under {sdk_root}")
    return android_jar, build_tools / "lib/d8.jar", build_tools


def write_deterministic_zip(dst: pathlib.Path, entries: list[tuple[str, bytes, int]]):
    dst.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dst, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for arcname, data, mode in sorted(entries, key=lambda x: x[0]):
            zi = zipfile.ZipInfo(arcname, date_time=(2026, 12, 6, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = (mode & 0xFFFF) << 16
            z.writestr(zi, data)


def has_gradle_app_project() -> bool:
    gradlew = APP_ROOT / ("gradlew.bat" if os.name == "nt" else "gradlew")
    has_settings = (APP_ROOT / "settings.gradle.kts").is_file() or (APP_ROOT / "settings.gradle").is_file()
    return gradlew.is_file() and has_settings


def build_gradle_apk(
    train: dict, safe_label: str, version_code: int, channel: str, out_dir: pathlib.Path, host_only: bool
) -> dict:
    pairing = train["pairing_contract"]
    apk_prefix = train["artifacts"]["app_apk_prefix"]
    gradlew = APP_ROOT / ("gradlew.bat" if os.name == "nt" else "gradlew")
    gradle_props = [
        f"-PIFW_VERSION_NAME={safe_label}",
        f"-PIFW_VERSION_CODE={version_code}",
        f"-PIFW_RELEASE_CHANNEL={channel}",
        f"-PIFW_MODULE_ID={pairing['module_id']}",
        f"-PIFW_GUARD_PROTOCOL={pairing['guard_protocol_version']}",
    ]

    subprocess.run([str(gradlew), "testDebugUnitTest", "--no-daemon", *gradle_props], cwd=str(APP_ROOT), check=True)
    if host_only:
        return {
            "schema": 1,
            "domain": "manager-app",
            "packaging_mode": "android_apk",
            "host_only": True,
            "apk_ready": True,
            "ui_status": "GRADLE_PROJECT_PRESENT",
            "git_head": git_head(),
            "version_label": safe_label,
            "version_code": version_code,
            "pairing_contract": pairing,
        }

    subprocess.run([str(gradlew), "assembleRelease", "--no-daemon", *gradle_props], cwd=str(APP_ROOT), check=True)
    candidates = sorted(
        p for p in APP_ROOT.rglob("*.apk")
        if "outputs" in p.parts and "release" in p.parts and not p.name.endswith("-androidTest.apk")
    )
    assert candidates, f"Gradle assembleRelease produced no release APK under {APP_ROOT}"
    built_apk = candidates[0]

    _, _, build_tools = find_sdk_tools()
    zipalign = build_tools / ("zipalign.exe" if os.name == "nt" else "zipalign")
    apksigner = build_tools / ("apksigner.bat" if os.name == "nt" else "apksigner")

    if zipalign.is_file():
        subprocess.run([str(zipalign), "-c", "-P", "16", "-v", "4", str(built_apk)], check=True, stdout=subprocess.DEVNULL)

    signed = False
    cert_sha256 = None
    expected_cert = os.environ.get("SIGNING_CERT_SHA256", "").strip().lower().replace(":", "")
    if apksigner.is_file():
        ver = subprocess.run(
            [str(apksigner), "verify", "--print-certs", str(built_apk)],
            capture_output=True, text=True,
        )
        if ver.returncode == 0:
            signed = True
            m = re.search(r"Signer #1 certificate SHA-256 digest:\s*([0-9a-fA-F]{64})", ver.stdout)
            if m:
                cert_sha256 = m.group(1).lower()
        elif expected_cert:
            raise RuntimeError(f"APK signature verification failed while SIGNING_CERT_SHA256 is set:\n{ver.stderr}")

    if expected_cert:
        assert signed and cert_sha256 == expected_cert, (
            f"APK signing cert mismatch: got {cert_sha256!r}, expected {expected_cert!r}"
        )

    suffix = "" if signed else "-unsigned"
    dst_apk = out_dir / f"{apk_prefix}-{safe_label}{suffix}.apk"
    shutil.copy2(built_apk, dst_apk)

    return {
        "schema": 1,
        "domain": "manager-app",
        "packaging_mode": "android_apk",
        "apk_ready": True,
        "ui_status": "READY",
        "signed": signed,
        "cert_sha256": cert_sha256,
        "git_head": git_head(),
        "version_label": safe_label,
        "version_code": version_code,
        "pairing_contract": pairing,
        "artifact": dst_apk.name,
        "bytes": dst_apk.stat().st_size,
        "sha256": sha256_file(dst_apk),
    }


def build_core_sdk_bundle(
    train: dict, safe_label: str, version_code: int, channel: str, out_dir: pathlib.Path, host_only: bool
) -> dict:
    pairing = train["pairing_contract"]
    core_prefix = train["artifacts"]["app_core_prefix"]
    head_sha = git_head()

    # 1. Run domain-isolated Manager App test suites first.
    proto_cmd = [sys.executable, str(APP_ROOT / "core-protocol/test-manager-protocol.py")]
    backup_cmd = [sys.executable, str(APP_ROOT / "backup-migration/build.py")]
    if host_only:
        proto_cmd.append("--host-only")
        backup_cmd.append("--host-only")
    subprocess.run(proto_cmd, check=True)
    subprocess.run(backup_cmd, check=True)

    jdk_bin = find_jdk() / "bin"
    javac = jdk_bin / ("javac.exe" if os.name == "nt" else "javac")
    java = jdk_bin / ("java.exe" if os.name == "nt" else "java")

    pairing_payload = {
        "schema": 1,
        "domain": "manager-app",
        "packaging_mode": "core_sdk_bundle",
        "apk_ready": False,
        "ui_status": "PENDING_UI_TEMPLATE",
        "channel": channel,
        "git_head": head_sha,
        "version_label": safe_label,
        "version_code": version_code,
        "pairing_contract": pairing,
    }
    pairing_bytes = (json.dumps(pairing_payload, indent=2, sort_keys=True) + "\n").encode("utf-8")

    status_note = (
        "IFW Enhance Next — Manager App Core SDK Bundle\n"
        "==============================================\n\n"
        f"Version Train : {safe_label} (versionCode={version_code})\n"
        f"Git Commit    : {head_sha}\n"
        f"Module ID     : {pairing['module_id']}\n"
        f"Guard Protocol: v{pairing['guard_protocol_version']}\n"
        f"Target SDK    : API {pairing['min_sdk']}-{pairing['target_sdk']}\n"
        f"UI App Status : PENDING_UI_TEMPLATE (UI modernization template repo in progress)\n\n"
        "This archive is NOT an installable Android APK yet.\n"
        "It packages the verified, version-locked Manager App core protocol, RootClient,\n"
        "IFW XML bridge, and StrictBackup layers (compiled to JVM JAR + Android DEX)\n"
        "alongside the matching Zygisk Module in the same GitHub Release so both domains\n"
        "stay synchronized on a single version train.\n\n"
        "Once the Gradle/Compose UI project lands in `manager-app/`, this exact release\n"
        "column will automatically publish `IFW-Enhance-Manager-<version>.apk`.\n"
    ).encode("utf-8")

    with tempfile.TemporaryDirectory(prefix="ifw-app-pack-") as td:
        work = pathlib.Path(td)
        cls_dir = work / "classes"
        dex_dir = work / "dex"
        cls_dir.mkdir()
        dex_dir.mkdir()

        core_sources = [
            APP_ROOT / "core-protocol/Protocol.java",
            APP_ROOT / "core-protocol/RootClient.java",
            APP_ROOT / "backup-migration/src/migration/StrictBackup.java",
        ]
        javac_cmd = [str(javac), "--release", "17", "-proc:none", "-encoding", "UTF-8", "-d", str(cls_dir)]
        android_jar = None
        d8_jar = None
        if not host_only:
            android_jar, d8_jar, _ = find_sdk_tools()
            core_sources.extend([
                APP_ROOT / "core-protocol/Safety.java",
                APP_ROOT / "core-protocol/IfwRulesBridge.java",
            ])
            javac_cmd.extend(["-classpath", str(android_jar)])

        javac_cmd.extend(str(p) for p in core_sources)
        subprocess.run(javac_cmd, check=True)

        # Build deterministic JAR containing compiled classes + manifest
        manifest_text = (
            "Manifest-Version: 1.0\n"
            "Implementation-Title: IFW-Enhance-Manager-Core\n"
            f"Implementation-Version: {safe_label}\n"
            f"IFW-Version-Code: {version_code}\n"
            f"IFW-Git-Head: {head_sha}\n"
            f"IFW-Module-Id: {pairing['module_id']}\n"
            f"IFW-Guard-Protocol: {pairing['guard_protocol_version']}\n"
        ).encode("utf-8")
        jar_entries: list[tuple[str, bytes, int]] = [
            ("META-INF/MANIFEST.MF", manifest_text, 0o100644),
        ]
        class_files = sorted(cls_dir.rglob("*.class"))
        assert class_files, "No compiled .class files produced for manager-app core"
        for cf in class_files:
            rel = cf.relative_to(cls_dir).as_posix()
            jar_entries.append((rel, cf.read_bytes(), 0o100644))

        jar_path = work / "ifw-manager-core.jar"
        write_deterministic_zip(jar_path, jar_entries)
        jar_bytes = jar_path.read_bytes()

        bundle_entries: list[tuple[str, bytes, int]] = [
            ("ifw-manager-core.jar", jar_bytes, 0o100644),
            ("release-pairing.json", pairing_bytes, 0o100644),
            ("README-APP-STATUS.txt", status_note, 0o100644),
        ]
        embedded_sha = {
            "ifw-manager-core.jar": sha256_bytes(jar_bytes),
            "release-pairing.json": sha256_bytes(pairing_bytes),
            "README-APP-STATUS.txt": sha256_bytes(status_note),
        }

        if not host_only:
            assert android_jar and d8_jar
            subprocess.run(
                [
                    str(java), "-cp", str(d8_jar), "com.android.tools.r8.D8",
                    "--min-api", str(pairing["min_sdk"]),
                    "--lib", str(android_jar),
                    "--output", str(dex_dir),
                    *(str(cf) for cf in class_files),
                ],
                check=True,
            )
            dex_bytes = (dex_dir / "classes.dex").read_bytes()
            bundle_entries.append(("classes.dex", dex_bytes, 0o100644))
            embedded_sha["classes.dex"] = sha256_bytes(dex_bytes)

        bundle_zip = out_dir / f"{core_prefix}-{safe_label}.zip"
        write_deterministic_zip(bundle_zip, bundle_entries)
        with zipfile.ZipFile(bundle_zip) as z:
            assert z.testzip() is None
            for n in z.namelist():
                if n.endswith((".json", ".txt")):
                    assert b"\r" not in z.read(n), f"CRLF detected in {n}"

    return {
        "schema": 1,
        "domain": "manager-app",
        "packaging_mode": "core_sdk_bundle",
        "host_only": host_only,
        "apk_ready": False,
        "ui_status": "PENDING_UI_TEMPLATE",
        "signed": False,
        "git_head": head_sha,
        "version_label": safe_label,
        "version_code": version_code,
        "pairing_contract": pairing,
        "artifact": bundle_zip.name,
        "bytes": bundle_zip.stat().st_size,
        "sha256": sha256_file(bundle_zip),
        "embedded_sha256": embedded_sha,
    }


def main():
    train = load_release_train()
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=pathlib.Path, default=DEFAULT_DIST)
    ap.add_argument("--version-label", default=f"v{train['train']['base_version']}")
    ap.add_argument("--version-code", type=int, default=int(train["train"]["base_version_code"]))
    ap.add_argument("--channel", choices=("nightly", "stable", "local"), default="local")
    ap.add_argument("--host-only", action="store_true", help="Verify packaging logic on JVM without Android SDK/d8")
    args = ap.parse_args()

    safe_label = re.sub(r"[^0-9A-Za-z._-]", "-", args.version_label.strip())
    assert safe_label, "version-label must not be empty"
    assert args.version_code >= 1, "version-code must be positive"

    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    if has_gradle_app_project():
        receipt = build_gradle_apk(train, safe_label, args.version_code, args.channel, out_dir, args.host_only)
    else:
        receipt = build_core_sdk_bundle(train, safe_label, args.version_code, args.channel, out_dir, args.host_only)

    receipt_text = json.dumps(receipt, indent=2) + "\n"
    (out_dir / "app-receipt.json").write_text(receipt_text, encoding="utf-8")
    if "artifact" in receipt:
        (out_dir / "SHA256SUMS").write_text(
            f"{receipt['sha256']}  {receipt['artifact']}\n"
            f"{sha256_file(out_dir / 'app-receipt.json')}  app-receipt.json\n",
            encoding="utf-8",
        )
    print(receipt_text)


if __name__ == "__main__":
    main()
