#!/usr/bin/env python3
"""Host unit tests for `tools/assemble_paired_release.py` (happy-path + fail-closed checks)."""
import hashlib
import json
import pathlib
import sys
import tempfile

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))
import assemble_paired_release as apr  # noqa: E402


def write_fixture_pair(
    root: pathlib.Path,
    *,
    mod_sha: str = "a" * 40,
    app_sha: str = "a" * 40,
    mod_label: str = "nightly-20261228-aaaaaaa",
    app_label: str = "nightly-20261228-aaaaaaa",
    mod_vcode: int = 80261228,
    app_vcode: int = 80261228,
    contract_override: dict | None = None,
    app_mode: str = "core_sdk_bundle",
    apk_ready: bool = False,
    tamper_mod_bytes: bool = False,
    host_only: bool = False,
) -> tuple[pathlib.Path, pathlib.Path]:
    train = json.loads((REPO_ROOT / "contracts/release-train.json").read_text(encoding="utf-8"))
    pc = train["pairing_contract"]

    mod_dir = root / "mod"
    app_dir = root / "app"
    mod_dir.mkdir(parents=True, exist_ok=True)
    app_dir.mkdir(parents=True, exist_ok=True)

    mod_name = f"IFW-Enhance-Universal-SDK32-36-{mod_label}.zip"
    mod_bytes = b"fake-module-zip-payload"
    (mod_dir / mod_name).write_bytes(mod_bytes)
    mod_receipt = {
        "schema": 1,
        "domain": "zygisk-module",
        "packaging_mode": "universal_fat_zip",
        "git_head": mod_sha,
        "version_label": mod_label,
        "version_code": mod_vcode,
        "pairing_contract": pc,
        "artifact": mod_name,
        "bytes": len(mod_bytes),
        "sha256": hashlib.sha256(mod_bytes).hexdigest(),
    }
    if tamper_mod_bytes:
        (mod_dir / mod_name).write_bytes(b"TAMPERED-module-zip-pay")
    (mod_dir / "module-receipt.json").write_text(json.dumps(mod_receipt), encoding="utf-8")

    app_name = (
        f"IFW-Enhance-Manager-{app_label}.apk"
        if app_mode == "android_apk"
        else f"IFW-Enhance-Manager-Core-{app_label}.zip"
    )
    app_bytes = b"fake-app-artifact-payload"
    (app_dir / app_name).write_bytes(app_bytes)
    app_receipt = {
        "schema": 1,
        "domain": "manager-app",
        "packaging_mode": app_mode,
        "host_only": host_only,
        "apk_ready": apk_ready,
        "signed": app_mode == "android_apk",
        "git_head": app_sha,
        "version_label": app_label,
        "version_code": app_vcode,
        "pairing_contract": contract_override if contract_override is not None else pc,
        "artifact": app_name,
        "bytes": len(app_bytes),
        "sha256": hashlib.sha256(app_bytes).hexdigest(),
    }
    (app_dir / "app-receipt.json").write_text(json.dumps(app_receipt), encoding="utf-8")
    return mod_dir, app_dir


def expect_fail(fn, substr: str):
    try:
        fn()
    except ValueError as exc:
        assert substr in str(exc), f"Expected error containing {substr!r}, got: {exc}"
        return
    raise AssertionError(f"Expected ValueError containing {substr!r}, but call succeeded")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="paired-rel-test-") as td:
        base = pathlib.Path(td)

        # 1. Nightly happy-path (Module ZIP + Manager Core Bundle)
        mod_dir, app_dir = write_fixture_pair(base / "t1")
        out1 = base / "t1/out"
        m1 = apr.assemble(
            mod_dir, app_dir, out1,
            channel="nightly", release_tag="nightly", repo_root=REPO_ROOT,
            expected_sha="a" * 40, expected_label="nightly-20261228-aaaaaaa", expected_version_code=80261228,
        )
        assert m1["paired_verified"] is True
        assert (out1 / "release-manifest.json").is_file()
        assert (out1 / "SHA256SUMS").is_file()
        assert (out1 / "release-notes.md").is_file()
        assert (out1 / "release-files.txt").is_file()
        notes1 = (out1 / "release-notes.md").read_text(encoding="utf-8")
        assert "IFW-Enhance-Universal-SDK32-36-nightly-20261228-aaaaaaa.zip" in notes1
        assert "IFW-Enhance-Manager-Core-nightly-20261228-aaaaaaa.zip" in notes1
        files1 = (out1 / "release-files.txt").read_text(encoding="utf-8").splitlines()
        assert len(files1) == 4

        # 2. Stable fails closed without APK when allow_core_only_app=False
        expect_fail(
            lambda: apr.assemble(
                mod_dir, app_dir, base / "t2/out",
                channel="stable", release_tag="v0.8.0", repo_root=REPO_ROOT,
                allow_core_only_app=False,
            ),
            "Refusing Stable Release without Manager APK",
        )

        # 3. Stable succeeds with explicit allow_core_only_app=True while UI template is pending
        m3 = apr.assemble(
            mod_dir, app_dir, base / "t3/out",
            channel="stable", release_tag="v0.8.0", repo_root=REPO_ROOT,
            allow_core_only_app=True,
        )
        assert m3["channel"] == "stable"

        # 4. Stable succeeds naturally when real Android APK is built
        mod4, app4 = write_fixture_pair(
            base / "t4", mod_label="v1.0.0", app_label="v1.0.0", mod_vcode=1000, app_vcode=1000,
            app_mode="android_apk", apk_ready=True,
        )
        m4 = apr.assemble(
            mod4, app4, base / "t4/out",
            channel="stable", release_tag="v1.0.0", repo_root=REPO_ROOT,
            allow_core_only_app=False,
        )
        assert m4["app"]["artifact"] == "IFW-Enhance-Manager-v1.0.0.apk"
        assert "Signed APK" in (base / "t4/out/release-notes.md").read_text(encoding="utf-8")

        # 5. Commit SHA mismatch fails closed
        mod5, app5 = write_fixture_pair(base / "t5", mod_sha="a" * 40, app_sha="b" * 40)
        expect_fail(
            lambda: apr.assemble(mod5, app5, base / "t5/out", channel="nightly", release_tag="nightly", repo_root=REPO_ROOT),
            "Commit SHA mismatch",
        )

        # 6. Version label mismatch fails closed
        mod6, app6 = write_fixture_pair(base / "t6", mod_label="v0.8.0", app_label="v0.8.1")
        expect_fail(
            lambda: apr.assemble(mod6, app6, base / "t6/out", channel="nightly", release_tag="nightly", repo_root=REPO_ROOT),
            "version_label mismatch",
        )

        # 7. Version code mismatch fails closed
        mod7, app7 = write_fixture_pair(base / "t7", mod_vcode=800, app_vcode=801)
        expect_fail(
            lambda: apr.assemble(mod7, app7, base / "t7/out", channel="nightly", release_tag="nightly", repo_root=REPO_ROOT),
            "version_code mismatch",
        )

        # 8. Contract mismatch fails closed
        mod8, app8 = write_fixture_pair(base / "t8", contract_override={"module_id": "wrong_module"})
        expect_fail(
            lambda: apr.assemble(mod8, app8, base / "t8/out", channel="nightly", release_tag="nightly", repo_root=REPO_ROOT),
            "pairing_contract diverges",
        )

        # 9. SHA-256 tamper fails closed
        mod9, app9 = write_fixture_pair(base / "t9", tamper_mod_bytes=True)
        expect_fail(
            lambda: apr.assemble(mod9, app9, base / "t9/out", channel="nightly", release_tag="nightly", repo_root=REPO_ROOT),
            "SHA-256 mismatch",
        )

        # 10. host_only receipt fails closed
        mod10, app10 = write_fixture_pair(base / "t10", host_only=True)
        expect_fail(
            lambda: apr.assemble(mod10, app10, base / "t10/out", channel="nightly", release_tag="nightly", repo_root=REPO_ROOT),
            "Refusing to publish host_only",
        )

        # 11. When simulated manager-app/gradlew exists, core_sdk_bundle is forbidden even with allow_core_only_app=True
        fake_repo = base / "t11_repo"
        (fake_repo / "contracts").mkdir(parents=True)
        (fake_repo / "contracts/release-train.json").write_text(
            (REPO_ROOT / "contracts/release-train.json").read_text(encoding="utf-8"), encoding="utf-8"
        )
        (fake_repo / "manager-app").mkdir()
        (fake_repo / "manager-app/gradlew").write_text("#!/bin/sh\n", encoding="utf-8")
        (fake_repo / "manager-app/settings.gradle.kts").write_text("rootProject.name = \"app\"\n", encoding="utf-8")
        expect_fail(
            lambda: apr.assemble(
                mod_dir, app_dir, base / "t11/out",
                channel="nightly", release_tag="nightly", repo_root=fake_repo,
                allow_core_only_app=True,
            ),
            "manager-app Gradle project is present; refusing non-APK",
        )

    print("PASS test_paired_release: 11/11 co-release pairing & fail-closed assertions passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
