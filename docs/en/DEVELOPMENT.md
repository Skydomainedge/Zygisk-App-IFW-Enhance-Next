# Development, Build & Testing Guide

[简体中文](../zh/DEVELOPMENT.md) · **English** · [Back to Home](../../README_EN.md)

This guide covers toolchain configuration, host CI unit tests, full dual-ABI (`arm64-v8a` + `x86_64`) unified Fat Module builds, and documentation/hygiene checks for **IFW Enhance Next**.

---

## 1. Toolchain Environment Variables ([`zygisk-module/loader/toolchain.py`](../../zygisk-module/loader/toolchain.py))

All scripts resolve tools from standard environment variables with zero personal path hardcoding:

| Variable | Purpose | Required For |
| --- | --- | --- |
| `CLANG` / `CLANGXX` / `LLD` | LLVM/Clang compiler & LLD linker (falls back `clang-19` → `clang`) | All builds |
| `JAVA_HOME` | JDK 17/21 home directory (falls back to `javac` on `PATH`) | All builds |
| `ANDROID_SDK_ROOT` / `ANDROID_HOME` | Android SDK root (`platforms/android-36/android.jar` & `build-tools/*/lib/d8.jar`) | Full cross-build / DEX |
| `ANDROID_NDK_HOME` / `NDK_SYSROOT` | Android NDK r27+ root or direct `sysroot` path | Cross-compiling `.so` / `guard` |
| `ANDROID_ANNOTATION_JAR` | `androidx.annotation:annotation-jvm` JAR (falls back to `$GRADLE_USER_HOME` cache) | Building `classes.dex` |

---

## 2. Domain-Isolated Host Fast Test Gates (No Android SDK/NDK Required)

These commands map directly to [`docs-ci.yml`](../../.github/workflows/docs-ci.yml), [`module-ci.yml`](../../.github/workflows/module-ci.yml), and [`app-ci.yml`](../../.github/workflows/app-ci.yml) (orchestrated by [`ci-gate.yml`](../../.github/workflows/ci-gate.yml)):

```sh
# 1. Docs CI: bilingual 1:1 mirror, link check, paired co-release & frontend contract verifiers
python3 tools/verify_docs.py
python3 tools/test_paired_release.py
python3 tools/test_frontend_contract.py

# 2. Module CI: Zygisk module & Boot Guard host tests (isolated from manager-app)
sudo -E python3 zygisk-module/boot-guard/build_c.py --host-only
for s in zygisk-module/boot-chain/module/*.sh; do sh -n "$s"; done
! grep -q 'awk ' zygisk-module/boot-chain/module/service.sh
sudo -E python3 zygisk-module/boot-chain/scripts/test_mock.py
sudo -E python3 zygisk-module/loader/rebuild-loader.py --host-only
bash zygisk-module/native-policy/run-tests.sh
python3 zygisk-module/transport-redesign/run.py

# 3. App CI: Manager App core protocol (89+14 checks), StrictBackup (25 fixtures) & packager self-check
python3 manager-app/core-protocol/test-manager-protocol.py --host-only
python3 manager-app/backup-migration/build.py --host-only
python3 manager-app/packaging/build_app_release.py --host-only --out-dir /tmp/app-ci-dist
```

To test the dynamic ART resolver offline against an extracted `libart.so` binary:
```sh
clang -std=c11 -Wall -Wextra -Werror -DJNINativeInterface=JNINativeInterface_ \
  -I"$JAVA_HOME/include" -I"$JAVA_HOME/include/linux" \
  zygisk-module/loader/repaired-loader/test-art-backend.c -o /tmp/test-art-backend
/tmp/test-art-backend /path/to/libart.so 0 0
```

---

## 3. Full Dual-ABI Unified Module Build (`IFW-Enhance-Universal-SDK32-36-*.zip`)

With `ANDROID_SDK_ROOT`, `ANDROID_NDK_HOME` (or `NDK_SYSROOT`), and `ANDROID_ANNOTATION_JAR` configured:

```sh
sudo -E python3 zygisk-module/packaging/build_universal_module.py --build-all
```

This executes end-to-end:
1. Builds & tests `zygisk-module/boot-guard` (`arm64-v8a` & `x86_64`, API 26 PIE, `-z max-page-size=16384`);
2. Builds & verifies `zygisk-module/loader` (`arm64-v8a` & `x86_64`, API 32 `.so`, `-z max-page-size=16384 -z relro -z now`) and `business-dex` (`--min-api 32`, `ServerProxy` contracts, `TestLoader`);
3. Asserts byte-for-byte `classes.dex` identity across ABI builds;
4. Writes deterministic ZIP (verified LF endings, zero `awk`, embedded SHA-256) to:
   - `zygisk-module/dist/IFW-Enhance-Universal-SDK32-36-v0.8.zip`
   - `zygisk-module/dist/build-receipt.json`
   - `zygisk-module/dist/SHA256SUMS`

---

## 4. Branch Governance & Synchronized Module + App Co-Release (`ci-build` Nightly vs `main` Stable)

- **Single Pairing Contract**: [`contracts/release-train.json`](../../contracts/release-train.json) locks the cross-domain `module_id`, `guard_protocol_version`, SDK range, and handshake constants; `zygisk-module/packaging/build_universal_module.py` and `manager-app/packaging/build_app_release.py` read only this contract with zero cross-directory imports.
- **Isolated Reusable Build Workflows**:
  - [`module-build.yml`](../../.github/workflows/module-build.yml): builds only `zygisk-module/` into the dual-ABI Fat Module ZIP + `module-receipt.json` (zero access to app source or APK signing secrets);
  - [`app-build.yml`](../../.github/workflows/app-build.yml): builds only `manager-app/` + `app-receipt.json` (currently emits the version-locked `IFW-Enhance-Manager-Core-*.zip`; automatically switches to building & verifying 16 KB-aligned signed `IFW-Enhance-Manager-*.apk` once `manager-app/gradlew` lands).
- **Mandatory Paired Co-Publishing**: Both [`release-nightly.yml`](../../.github/workflows/release-nightly.yml) and [`release-main.yml`](../../.github/workflows/release-main.yml) invoke `module-build.yml` and `app-build.yml` in parallel on the exact same commit SHA, then run [`tools/assemble_paired_release.py`](../../tools/assemble_paired_release.py) to assert matching `git_head`, `version_label`, `version_code`, `pairing_contract`, and artifact SHA-256 digests before publishing **both components together inside one GitHub Release** with a unified `release-manifest.json` and `SHA256SUMS`.
- **Short-lived Branches → `ci-build` Automation**: Pushing `feat/**`, `fix/**`, `chore/**`, `dev/**`, `ci/**`, or `docs/**` triggers [`ci-build-automerge.yml`](../../.github/workflows/ci-build-automerge.yml) to open a PR against `ci-build`, automatically squash-merge + delete the branch once `CI Gate` passes, and dispatch [`release-nightly.yml`](../../.github/workflows/release-nightly.yml) to update the rolling paired `nightly` Pre-release.
- **`main` Stable Branch (No Auto-Merge)**: Protected by GitHub Ruleset (no force push, no deletion, PR + `CI Gate` required). Maintainers manually merge `ci-build → main`, then cut a `v*.*.*` tag (or manually dispatch [`release-main.yml`](../../.github/workflows/release-main.yml) on `main`) for Draft-First synchronized stable releases (fails closed without an APK unless `allow_core_only_app=true` is explicitly selected during the pre-UI phase).

---

## 5. Pre-Commit Hygiene & Documentation Rules

- `.gitignore` blocks all build outputs (`dist/`, `build/`, `c-evidence*/`, `LATEST*.json`) and sensitive files (`*.jks`, `*.p12`, `*.keystore`, `*.key`, `*password*`, `sensitive-*/`, `TigerInTheWall_backup_*.json`).
- Keep `docs/zh/` and `docs/en/` mirrored 1:1 and verify `python3 tools/verify_docs.py` exits `0`.
- Never commit decompiled third-party smali, test keystores, or personal device serial numbers.
