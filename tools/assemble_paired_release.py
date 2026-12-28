#!/usr/bin/env python3
"""Verify & assemble a synchronized Zygisk Module + Manager App co-release.

Enforces fail-closed version, commit, contract, and SHA-256 pairing invariants before
ANY GitHub Release (Nightly or Stable) can be published, ensuring both components ship
together in the exact same Release entry under one unified manifest and SHA256SUMS.
"""
import argparse
import hashlib
import json
import pathlib
import shutil
import sys

DEFAULT_REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(path: pathlib.Path, label: str) -> dict:
    if not path.is_file():
        raise ValueError(f"Missing {label}: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def has_gradle_app_project(repo_root: pathlib.Path) -> bool:
    app_root = repo_root / "manager-app"
    has_wrapper = (app_root / "gradlew").is_file() or (app_root / "gradlew.bat").is_file()
    has_settings = (app_root / "settings.gradle.kts").is_file() or (app_root / "settings.gradle").is_file()
    return has_wrapper and has_settings


def verify_artifact(base_dir: pathlib.Path, receipt: dict, label: str) -> pathlib.Path:
    name = receipt.get("artifact")
    if not isinstance(name, str) or not name or "/" in name or "\\" in name:
        raise ValueError(f"{label}: invalid artifact name {name!r}")
    art_path = base_dir / name
    if not art_path.is_file():
        raise ValueError(f"{label}: artifact file missing: {art_path}")
    actual_size = art_path.stat().st_size
    if actual_size != receipt.get("bytes"):
        raise ValueError(f"{label}: byte size mismatch for {name} (disk={actual_size}, receipt={receipt.get('bytes')})")
    actual_sha = sha256_file(art_path)
    if actual_sha != receipt.get("sha256"):
        raise ValueError(f"{label}: SHA-256 mismatch for {name} (disk={actual_sha}, receipt={receipt.get('sha256')})")
    return art_path


def build_release_notes(
    channel: str,
    release_tag: str,
    manifest: dict,
    sha256sums_text: str,
) -> str:
    mod = manifest["module"]
    app = manifest["app"]
    pc = manifest["pairing_contract"]
    label = manifest["version_label"]
    vcode = manifest["version_code"]
    head = manifest["git_head"]
    short_sha = head[:7]

    if channel == "nightly":
        heading = f"## IFW Enhance Next — Nightly Pre-Release (`{label}`)"
        channel_banner = (
            "> [!WARNING]\n"
            f"> 自动构建自 `ci-build` 集成分支（commit `{head}`），供测试与早期体验使用；正式稳定版由 `main` 人工审核发布。\n"
            f"> Automatically built from the `ci-build` integration branch (`{short_sha}`); stable releases are manually reviewed and published from `main`."
        )
    else:
        heading = f"## IFW Enhance Next — {release_tag}"
        channel_banner = (
            "> [!NOTE]\n"
            f"> 已验证 `main` 分支稳定提交（commit `{head}`）的同步发布版本。\n"
            f"> Verified stable synchronized release built from `main` commit `{head}`."
        )

    if app["packaging_mode"] == "android_apk":
        sig_label = "Signed APK" if app.get("signed") else "Unsigned APK"
        app_status = f"Ready ({sig_label})"
        app_target = f"Android SDK {pc['min_sdk']}–{pc['target_sdk']} · Universal APK"
        app_note = ""
    else:
        app_status = "Core SDK Bundle (UI 模板待接入 / APK Pending UI Template)"
        app_target = f"Android SDK {pc['min_sdk']}–{pc['target_sdk']} · Protocol v{pc['guard_protocol_version']} + StrictBackup DEX/JAR"
        app_note = (
            "\n> [!NOTE]\n"
            "> **Manager App 当前阶段说明 / Manager App Status**: 独立 UI 现代化开发模板仓库尚未合入前，本栏目同步产出与模块版本严格锁定的 **Manager Core SDK Bundle**（内含经 `android-36` 编译与 `d8 --min-api 32` 校验的 `classes.dex`、`ifw-manager-core.jar` 与 `release-pairing.json`，并非最终可安装 UI APK）。待 UI 工程接入 `manager-app/` 后，此同一 Release 栏目将自动切换发布 `IFW-Enhance-Manager-<version>.apk`，用户侧发版路径保持一致。\n"
        )

    abis = " + ".join(f"`{a}`" for a in pc["supported_abis"])
    return (
        f"{heading}\n\n"
        f"{channel_banner}\n\n"
        "> [!IMPORTANT]\n"
        "> **模块与客户端同栏目同步发布 / Synchronized Module + App Co-Release**  \n"
        f"> 本 Release 内的 **Zygisk 模块** 与 **Manager App** 严格构建自同一提交（`{short_sha}`）、同一版本列车（`{label}` / `versionCode={vcode}`）与同一协议契约（`Guard v{pc['guard_protocol_version']}` · `id={pc['module_id']}`）。**请始终从同一 Release 栏目配对下载，切勿混用不同版本的模块与客户端。**\n\n"
        "### 同步发布清单 / Paired Artifacts\n\n"
        "| 组件 / Component | 产物文件名 / Artifact | 状态 / Status | 目标平台 / Target | SHA-256 (前 16 位) |\n"
        "| --- | --- | --- | --- | --- |\n"
        f"| **Zygisk Module + Boot Guard** | `{mod['artifact']}` | Ready (Dual-ABI Fat ZIP) | Android 12L–16 (SDK {pc['min_sdk']}–{pc['target_sdk']}) · {abis} | `{mod['sha256'][:16]}` |\n"
        f"| **Manager App** | `{app['artifact']}` | {app_status} | {app_target} | `{app['sha256'][:16]}` |\n"
        f"| **Unified Manifest** | `release-manifest.json` | Pairing Verified | Cross-domain version & protocol lock | *(see SHA256SUMS)* |\n"
        f"{app_note}\n"
        "### 版本配对锁 / Pairing Lock\n"
        f"- **Channel**: `{channel}` (`{release_tag}`)\n"
        f"- **Git Commit**: `{head}`\n"
        f"- **Version Train**: `{label}` (`versionCode: {vcode}`)\n"
        f"- **Module ID**: `{pc['module_id']}` · **Boot Guard Protocol**: `v{pc['guard_protocol_version']}` · **PMS Handshake**: `{pc['pms_handshake_action']}` (`{pc['pms_handshake_mime']}`)\n\n"
        "### SHA256SUMS\n"
        "```text\n"
        f"{sha256sums_text}"
        "```\n"
    )


def assemble(
    module_dir: pathlib.Path,
    app_dir: pathlib.Path,
    out_dir: pathlib.Path,
    channel: str,
    release_tag: str,
    repo_root: pathlib.Path,
    expected_sha: str | None = None,
    expected_label: str | None = None,
    expected_version_code: int | None = None,
    allow_core_only_app: bool = False,
) -> dict:
    train_path = repo_root / "contracts" / "release-train.json"
    train = load_json(train_path, "contracts/release-train.json")
    if train.get("schema") != 1:
        raise ValueError(f"Unsupported release-train schema: {train.get('schema')}")
    canonical_contract = train["pairing_contract"]

    mod = load_json(module_dir / "module-receipt.json", "module-receipt.json")
    app = load_json(app_dir / "app-receipt.json", "app-receipt.json")

    if mod.get("schema") != 1 or mod.get("domain") != "zygisk-module":
        raise ValueError("Invalid module-receipt.json schema/domain")
    if app.get("schema") != 1 or app.get("domain") != "manager-app":
        raise ValueError("Invalid app-receipt.json schema/domain")
    if app.get("host_only") is True:
        raise ValueError("Refusing to publish host_only Manager App receipt")

    # 1. Exact commit SHA lock
    if not mod.get("git_head") or mod["git_head"] == "UNKNOWN":
        raise ValueError(f"Invalid module git_head: {mod.get('git_head')!r}")
    if mod["git_head"] != app.get("git_head"):
        raise ValueError(f"Commit SHA mismatch: module={mod['git_head']} vs app={app.get('git_head')}")
    if expected_sha and mod["git_head"] != expected_sha:
        raise ValueError(f"Commit SHA mismatch vs expected: got {mod['git_head']}, expected {expected_sha}")

    # 2. Exact version train lock
    if mod.get("version_label") != app.get("version_label"):
        raise ValueError(f"version_label mismatch: module={mod.get('version_label')!r} vs app={app.get('version_label')!r}")
    if int(mod.get("version_code", -1)) != int(app.get("version_code", -2)):
        raise ValueError(f"version_code mismatch: module={mod.get('version_code')} vs app={app.get('version_code')}")
    if expected_label and mod["version_label"] != expected_label:
        raise ValueError(f"version_label mismatch vs expected: got {mod['version_label']!r}, expected {expected_label!r}")
    if expected_version_code is not None and int(mod["version_code"]) != int(expected_version_code):
        raise ValueError(f"version_code mismatch vs expected: got {mod['version_code']}, expected {expected_version_code}")

    # 3. Exact cross-domain pairing contract lock
    if mod.get("pairing_contract") != canonical_contract:
        raise ValueError("module pairing_contract diverges from contracts/release-train.json")
    if app.get("pairing_contract") != canonical_contract:
        raise ValueError("app pairing_contract diverges from contracts/release-train.json")

    # 4. App APK readiness policy
    gradle_present = has_gradle_app_project(repo_root)
    if gradle_present:
        if app.get("packaging_mode") != "android_apk" or app.get("apk_ready") is not True:
            raise ValueError(
                "manager-app Gradle project is present; refusing non-APK release artifact "
                f"(got packaging_mode={app.get('packaging_mode')!r}, apk_ready={app.get('apk_ready')!r})"
            )
    else:
        if channel == "stable" and not allow_core_only_app and app.get("apk_ready") is not True:
            raise ValueError(
                "Refusing Stable Release without Manager APK while UI template is pending. "
                "Integrate manager-app/gradlew first, or pass --allow-core-only-app / allow_core_only_app=true "
                "on workflow_dispatch to publish a synchronized Module + Core Bundle draft release."
            )

    # 5. Verify disk integrity of both primary artifacts
    mod_art = verify_artifact(module_dir, mod, "zygisk-module")
    app_art = verify_artifact(app_dir, app, "manager-app")
    if mod_art.name == app_art.name:
        raise ValueError(f"Artifact filename collision: {mod_art.name}")

    out_dir.mkdir(parents=True, exist_ok=True)
    dst_mod = out_dir / mod_art.name
    dst_app = out_dir / app_art.name
    shutil.copy2(mod_art, dst_mod)
    shutil.copy2(app_art, dst_app)

    manifest = {
        "schema": 1,
        "paired_verified": True,
        "channel": channel,
        "release_tag": release_tag,
        "git_head": mod["git_head"],
        "version_label": mod["version_label"],
        "version_code": int(mod["version_code"]),
        "pairing_contract": canonical_contract,
        "module": mod,
        "app": app,
    }
    manifest_path = out_dir / "release-manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    checksum_targets = sorted(
        [(dst_mod.name, sha256_file(dst_mod)), (dst_app.name, sha256_file(dst_app)), (manifest_path.name, sha256_file(manifest_path))],
        key=lambda item: item[0],
    )
    sha_text = "".join(f"{digest}  {fname}\n" for fname, digest in checksum_targets)
    sha_path = out_dir / "SHA256SUMS"
    sha_path.write_text(sha_text, encoding="utf-8")

    notes_path = out_dir / "release-notes.md"
    notes_path.write_text(build_release_notes(channel, release_tag, manifest, sha_text), encoding="utf-8")

    # Deterministic ordered list of release assets to attach via gh release create
    files_list = [dst_mod, dst_app, manifest_path, sha_path]
    (out_dir / "release-files.txt").write_text(
        "\n".join(str(p) for p in files_list) + "\n",
        encoding="utf-8",
    )
    return manifest


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", type=pathlib.Path, required=True)
    ap.add_argument("--app-dir", type=pathlib.Path, required=True)
    ap.add_argument("--out-dir", type=pathlib.Path, required=True)
    ap.add_argument("--channel", choices=("nightly", "stable"), required=True)
    ap.add_argument("--release-tag", required=True)
    ap.add_argument("--repo-root", type=pathlib.Path, default=DEFAULT_REPO_ROOT)
    ap.add_argument("--expected-sha", default=None)
    ap.add_argument("--expected-label", default=None)
    ap.add_argument("--expected-version-code", type=int, default=None)
    ap.add_argument("--allow-core-only-app", action="store_true")
    args = ap.parse_args()

    try:
        manifest = assemble(
            module_dir=args.module_dir.resolve(),
            app_dir=args.app_dir.resolve(),
            out_dir=args.out_dir.resolve(),
            channel=args.channel,
            release_tag=args.release_tag,
            repo_root=args.repo_root.resolve(),
            expected_sha=args.expected_sha,
            expected_label=args.expected_label,
            expected_version_code=args.expected_version_code,
            allow_core_only_app=args.allow_core_only_app,
        )
    except Exception as exc:
        print(f"PAIRING_VERIFICATION_FAILED: {exc}", file=sys.stderr)
        return 1

    print(
        f"PASS paired release assembled: tag={manifest['release_tag']} "
        f"version={manifest['version_label']} ({manifest['version_code']}) "
        f"module={manifest['module']['artifact']} app={manifest['app']['artifact']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
