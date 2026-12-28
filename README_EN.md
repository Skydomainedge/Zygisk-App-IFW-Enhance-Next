<div align="center">

# IFW Enhance Next

**Unified Zygisk Intent Firewall Enhancer + Boot Guard · 意图防火墙增强（下一代重构版）**

**Filter intent query results by rule, rather than hijacking the entire system service.**

A unified single-package **Zygisk Intent Firewall (IFW) enhancer** with integrated **Boot Guard** for **Android 12L–16 (API 32–36)**: combining a zero-offset dynamic ART symbol gate with an authenticated Root Companion under strict **SELinux Enforcing**, routing only verified synchronous `IPackageManager` query transactions with zero `kr328.magic` exposure, while laying frozen contracts for the next-generation Compose / Material 3 Manager App.

[简体中文](./README.md) · **English**

[![CI Gate](https://github.com/Skydomainedge/Zygisk-App-IFW-Enhance-Next/actions/workflows/ci-gate.yml/badge.svg)](https://github.com/Skydomainedge/Zygisk-App-IFW-Enhance-Next/actions/workflows/ci-gate.yml)
[![Nightly](https://img.shields.io/github/v/release/Skydomainedge/Zygisk-App-IFW-Enhance-Next?include_prereleases&label=Nightly&color=f59e0b)](https://github.com/Skydomainedge/Zygisk-App-IFW-Enhance-Next/releases/tag/nightly)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](./LICENSE)
[![Zygisk](https://img.shields.io/badge/Zygisk-API%20v2%20%C2%B7%20Single--ZIP-6366f1.svg)](#architecture)
[![Android](https://img.shields.io/badge/Android-API%2032%E2%80%9336%20%2864--bit%29-3ddc84.svg)](#compatibility-status)
[![Security](https://img.shields.io/badge/Security-SELinux%20Enforcing%20%C2%B7%2016KB-0ea5e9.svg)](#features)
[![AI Collaboration](https://img.shields.io/badge/Vibe%20Coding-Eta%20Agent%20%E2%86%92%20Google%20Antigravity-8b5cf6.svg)](#ai-collaboration)

[Features](#features) · [Support & Status](#compatibility-status) · [Architecture](#architecture) · [Quick Start](#quick-start) · [Build & Test](#build-from-source) · [Roadmap](#roadmap) · [Docs](#documentation) · [AI Collaboration](#ai-collaboration) · [License](#attribution-license)

</div>

---

> [!NOTE]
> **Derived Modernization & License Notice (GNU GPLv3 · Forked from `TigerBeanst/Riru-IFWEnhance-TIW`)**  
> **IFW Enhance Next (`Zygisk-App-IFW-Enhance-Next`)** is a heavily modernized fork of [TigerBeanst/Riru-IFWEnhance-TIW](https://github.com/TigerBeanst/Riru-IFWEnhance-TIW) (originally built on Kr328's `Riru-IFWEnhance`, `ZygoteLoader`, and `MagicLibrary`), preserving upstream commit history under the **GNU General Public License v3.0 (GPL-3.0)** (upstream MIT notices retained in [THIRD_PARTY_NOTICES.md](./THIRD_PARTY_NOTICES.md)). Legacy Riru support, `kr328.magic` proxy leakage, and blanket Binder redirection have been replaced with a dynamic ART safety gate and unified single-package Boot Guard architecture.

> [!IMPORTANT]
> **Maintainer Note & AI Collaboration Chain (Vibe Coding)**  
> This project originated from the maintainer's **Vibe Coding engineering repair and systems-security learning practice** and is not a commercially certified system product. Initial auditing, minimal safety remediation, and protocol boundaries were assisted by the **Eta Agent platform**; subsequent virtualization test-harness engineering, authenticated Root Companion IPC fixes, physical Android 16 verification, zero-offset SDK 32–36 dynamic ART resolution, unified single-ZIP Boot Guard packaging, and CI/documentation modernization were carried out with **Google Antigravity**. AI assistance, static audits, and passing host tests never substitute for independent security review and target-device verification. **Current repository baseline is `v0.8-universal` (single-package module ready; clean-room Compose/M3 Manager App is planned for `v1.0`—always keep a Root recovery path).**

---

<a id="features"></a>
## Features

- **Single Unified Fat Module (Zygisk Loader + Built-in Boot Guard v1)**
  - **Flash just 1 ZIP**: Consolidates Boot Guard and the Zygisk loader into a single module (`id=intent_startup_observer`) carrying both `arm64-v8a` and `x86_64` binaries (`zygisk/*.so` + `bin/guard-*`), verifying active ABI SHA-256 hashes and pruning unused ABI payloads at install time;
  - **3-Boot Fail-Closed Circuit Breaker (`READ_ONLY_SAFE`)**: `post-fs-data.sh` records each kernel `boot_id`; `service.sh` uses pure POSIX `sh` (zero external `awk` dependency) to confirm `sys.boot_completed`, `Service activity: found`, and a stable `system_server` PID before writing a trusted observation digest (`pending=false`). Three consecutive unstabilized boots permanently latch `READ_ONLY_SAFE` and skip all hooks; upgrades never silently clear `state.bin` or `SAFE`;
  - **Seamless Legacy Migration**: Automatically schedules any legacy standalone `/data/adb/modules/intent_readonly_guard` for clean `disable` + `remove` on reboot.
- **Zero-Offset Dynamic SDK 32–36 ART Safety Gate**
  - **No hardcoded ROM Build IDs or static offsets**: During `postServerSpecialize`, fault-safe `read_mem()` (`process_vm_readv` + pipe fallback) parses the mapped `libart.so` `PT_DYNAMIC` (`DT_GNU_HASH` with `DT_HASH` fallback and bounded chain walk), dynamically resolving and `dladdr()` cross-verifying `_ZN3art9JNIEnvExt16SetTableOverrideEPK18JNINativeInterface` and `_ZN3art9JNIEnvExt16GetFunctionTableEb`;
  - **Mathematically equivalent safety invariants**: Calls read-only `GetFunctionTable(false)` and `GetFunctionTable(true)` to prove `plain_tbl != check_tbl` (`table_override_ == NULL`) and `env->functions == plain_tbl` (`PLAIN_ART_JNI`, rejecting `CheckJNI` and conflicting hooks), verifies 16 critical JNI slots lie inside `libart.so` executable segments (`PF_R|PF_X`), and re-checks `guard_gate_post()` at the final publish site—failing closed cleanly without boot-looping.
- **SELinux Enforcing Root Companion & Zero `kr328.magic` Exposure**
  - **Authenticated Unix-Socket Resource Relay**: Never opens `/data/adb` or passes directory FDs from `u:r:zygote:s0` during `preServerSpecialize`; instead connects to the Zygisk Root Companion which verifies `SO_PEERCRED` (`uid=0, gid=0, pid>1`), a 16-byte random nonce, kernel `boot_id`, `O_NOFOLLOW`, Guard non-`SAFE` state, and dual-end streaming SHA-256 over `module.prop` and `classes.dex`;
  - **Tightly Scoped Synchronous PMS Routing & Hygiene**: Intercepts `Binder.execTransact` strictly for dynamically resolved `IPackageManager$Stub` query transactions (`queryIntentActivities`, `queryIntentActivityOptions`, `queryIntentServices`, preserving both SDK 32 `int` and SDK 33–36 `long` flag overloads without `l2i` narrowing) under an explicit sync flags allowlist (`TF_ACCEPT_FDS | FLAG_COLLECT_NOTED_APP_OPS | TF_CLEAR_BUF`, rejecting `TF_ONE_WAY`). `root`, `shell`, and unrelated transactions pass straight through with **zero `kr328.magic` interface descriptor or local interface leakage**;
  - **16 KB Page-Size Ready**: All native binaries link with `-z max-page-size=16384 -z relro -z now -z noexecstack`, supporting both 4 KB and 16 KB kernels.
- **Frozen Contracts & Clean-Room Foundation for Next-Gen Manager App**
  - Ships pure open-source Java core layers inside the isolated `manager-app/` workspace (UI iteration deferred until the external UI modernization template repository is complete) alongside frozen `contracts/`: 3-layer separated status protocol (Boot Guard / Module Variant / Live PMS Handshake), allowlisted root execution bridge, atomic IFW XML placement rules, and a 25-fixture strict JSON backup validator (`StrictBackup`).

---

<a id="compatibility-status"></a>
## Support Scope & Verification Status

| Target Scope | Adaptation Strategy | Static / Offline Verification | Current Runtime Verification |
| --- | --- | --- | --- |
| **Android 16 (API 36, `arm64-v8a`)** | Dynamic ART resolver + `long` flags + 16 KB alignment | Verified against real OnePlus PJZ110 `libart.so` ELF64 (`SetTableOverride=0xac1338`, `GetFunctionTable=0xac0944`) | `v0.7` core pipeline verified on physical OnePlus PJZ110 (SELinux Enforcing, BakaSU + Zygisk Next + `zygisk-sui` + LSPosed + settled Duck Detector comparison + live PMS filtering); **`v0.8` single-ZIP physical upgrade regression pending** |
| **Android 16 (API 36, `x86_64` VM)** | Dynamic ART resolver + unified Boot Guard + 16 KB alignment | Verified against real Google Guest `libart.so` ELF64 (`0x686c60` / `0x685e20`) | **`v0.8` single-ZIP end-to-end verified**: fresh single-ZIP flash, cold reboot convergence, LSPosed `v2.2.2-7954` coexistence, live PMS handshake filtering, zero `kr328.magic`, `8×10` concurrency, and legacy 2-module upgrade migration |
| **Android 14 (API 34, `x86_64`)** | Dynamic ART resolver + `long` flags | Verified against real Google Play `libart.so` ELF64 (`0x5f6090` / `0x5f5320`) | Offline real ELF64 verification only; not runtime-tested |
| **Android 12L / 13 / 15 (API 32 / 33 / 35)** | Dynamic ART resolver + `int`/`long` overloads + zero-`awk` POSIX `service.sh` | API 32 native target link + freestanding API 32–36 compile + `ServerProxy` `int`/`long` host contracts passed | Engineered against stable AOSP exported symbols; **not yet individually device-tested** (see [Compatibility Matrix](./docs/en/COMPATIBILITY.md)) |
| **Android 17+ (API 37+)** | Install warning + runtime fail-closed ART gate | Unverified | Untested (not claimed supported) |

> [!WARNING]
> **Known Boundaries & Usage Notes**  
> 1. **Fail-Closed Degradation**: If a target ROM enables `CheckJNI`, another Zygisk module occupies `JNIEnvExt::table_override_` first, or an OEM heavily alters `ActivityManagerService.mIntentFirewall`, the module refuses publication (`published=0`) and lets `system_server` boot cleanly;  
> 2. **Manager App Status**: This repository publishes only clean open-source protocol/bridge/backup sources and contracts (no repackaged proprietary APK or local test keys). Compatible manager clients rely on `id=intent_startup_observer` and the `ACTION_PROCESS_TEXT + text/tigerinthewall` handshake; a clean-room Jetpack Compose / Material 3 Manager App is scheduled for `v1.0`;  
> 3. **Privacy Hygiene**: Never attach private keys, passwords, full personal app-rule backups, or device serial numbers to public issues or PRs.

---

<a id="architecture"></a>
## Architecture & Module Layering

The architecture separates **Boot Guard lifecycle scripts**, the **privileged Root Companion**, the **`system_server` dynamic ART/Binder interception plane**, and the **manager protocol/rule layer** to uphold least privilege under SELinux Enforcing:

```mermaid
flowchart TB
    subgraph BOOT["Boot Guard Lifecycle (root · post-fs-data.sh / service.sh)"]
        GUARD_CLI["Boot Guard v1 CLI (guard.c)\nstate.bin (SHA-256 + 0600 + flock)"]
        BOOT_SH["post-fs-data.sh (begin)\nservice.sh (zero-awk probe → stable)"]
        BOOT_SH --> GUARD_CLI
    end

    subgraph COMP["Zygisk Root Companion (uid=0, isolated root daemon)"]
        COMP_SRV["guard_gate.c · Companion Server\nSO_PEERCRED · 16B Nonce · boot_id · O_NOFOLLOW\nVerifies non-SAFE state & streams module.prop / classes.dex"]
        GUARD_CLI -. "read-only state.bin check" .-> COMP_SRV
    end

    subgraph SYS["system_server Process (Zygisk API v2)"]
        PRE["preServerSpecialize (u:r:zygote:s0)\nRead-only pre_table observation + Companion IPC"]
        POST["postServerSpecialize\nGuard freshness/boot_id recheck → InMemoryDexClassLoader"]
        ART["art_backend.c (Dynamic SDK 32–36 Gate)\nDT_GNU_HASH/DT_HASH → SetTableOverride & GetFunctionTable\nEnforces PLAIN_ART_JNI & table_override_ == NULL"]
        BINDER["binder.c (Scoped Sync PMS Router)\nRoutes only 3 query tx codes + sync flags allowlist\nroot/shell/oneway/other tx pass straight through"]
        DEX["business-dex (Java 17 → DEX minApi 32)\nServiceManagerProxy → ServerProxy → Proxy → AMS IntentFirewall\nZero kr328.magic exposure · int/long flags overloads"]
        PRE --> POST --> ART --> BINDER --> DEX
    end

    subgraph MGR["Manager & Contracts Layer (contracts/ · manager-integration/ · backup-migration/)"]
        PROTO["3-Layer Separated Status Model\nLayer 1 Guard · Layer 2 Module · Layer 3 PMS Handshake"]
        IFW["Atomic /data/system/ifw/*.xml placement + StrictBackup JSON"]
    end

    PRE <--> |"AF_UNIX + SHA-256"| COMP_SRV
    PROTO -. "read-only status --protocol 1" .-> GUARD_CLI
    PROTO -. "unprivileged PMS handshake" .-> DEX
    IFW -. "live IntentFirewall reload" .-> DEX
```

### Code Layering & Responsibilities

| Directory / Module | Workspace & Language | Responsibility |
| --- | --- | --- |
| [`zygisk-module/loader/`](./zygisk-module/README.md) | **Module** · C11 / C++17 & Java 17 → DEX | Zygisk hooks, dynamic ELF64 `art_backend.c`, authenticated `guard_gate.c` Companion, scoped `binder.c` PMS router, business `classes.dex`, and host tests |
| `zygisk-module/boot-guard/` & `boot-chain/` | **Module** · Pure C11 & POSIX `sh` | Standalone Boot Guard v1 CLI (39 host fixtures) and zero-`awk` lifecycle scripts (16 mock tests) |
| `zygisk-module/hideapi/` & `packaging/` | **Module** · Java 17 stubs & Python 3 | Compile-only Android hidden API stubs and deterministic single-package Fat Module builder (`build_universal_module.py`) |
| [`manager-app/core-protocol/`](./manager-app/README.md) | **App** · Pure Java 17 | 3-layer separated status parser (`Protocol`), bounded `su` runner (`RootClient`), write gate (`Safety`), IFW bridge (`IfwRulesBridge`), and decoupled Guard v1 fixtures |
| `manager-app/backup-migration/` | **App** · Pure Java 17 + Python | Strict JSON backup validator/parser (`StrictBackup`, preserving 437+ entries) with 25 host fixtures (UI slot reserved for upcoming UI template) |
| `contracts/` · `docs/` · `tools/` | **Shared** · JSON Schema / Markdown / Python | Frozen cross-domain contracts, 1:1 mirrored bilingual docs, and `verify_docs.py` docs gate |

---

<a id="quick-start"></a>
## Quick Start

### Requirements

- **Android Version**: Android 12L–16 (`API 32–36`, 64-bit `arm64-v8a` or `x86_64`).
- **Root & Zygisk**: BakaSU / KernelSU / APatch / Magisk with Zygisk enabled (Zygisk Next / ReZygisk / Magisk Zygisk).

### Synchronized Release Assets (Module + App Co-Published Together)

Every GitHub Release—both rolling `ci-build` Nightlies and manual `main` Stable Releases—**builds the Zygisk Module and Manager App from the exact same commit and version train and publishes them together in the same Release entry** (with one unified `release-manifest.json` and `SHA256SUMS`), preventing user-side version mismatches:

| Paired Artifact | Component | Platform & Notes |
| --- | --- | --- |
| `IFW-Enhance-Universal-SDK32-36-<version>.zip` | **Zygisk Module + Boot Guard** | **All-in-one**: embeds `arm64-v8a` + `x86_64` Zygisk loaders and Boot Guard v1; verifies active ABI SHA-256 and prunes unused ABI at install time |
| `IFW-Enhance-Manager-<version>.apk` *(once UI template lands)* / `IFW-Enhance-Manager-Core-<version>.zip` *(current pre-UI phase)* | **Manager App** | Version- and protocol-locked via [`contracts/release-train.json`](./contracts/release-train.json); automatically switches to installable APK in the same Release column once the UI Gradle project lands under `manager-app/` |
| `release-manifest.json` & `SHA256SUMS` | **Pairing Manifest & Checksums** | Enforces identical `git_head`, `versionCode`, `module_id`, and `Guard v1` contract across both domains |

> [!TIP]
> You no longer need to flash a separate Boot Guard ZIP. On devices migrating from the legacy 2-module layout (`intent_readonly_guard` + `intent_startup_observer`), flashing the single ZIP preserves `state.bin` and automatically schedules `intent_readonly_guard` for clean removal on reboot.

### Four-Step Enablement

1. **Flash the single ZIP**: Flash `IFW-Enhance-Universal-SDK32-36-v0.8.zip` in BakaSU / KernelSU / Magisk Manager (confirm `Selected architecture` and `Initialized / Preserved Boot Guard` in installer logs).
2. **Reboot**: Reboot and allow Android to finish booting (~15–30 s); `service.sh` observes stable boot and converges Boot Guard to `pending=false`.
3. **Verify Runtime**: Run `su -c "/data/adb/intent-tools-boot-guard/bin/status --protocol 1"` to verify `"guard_verified":true,"pending":false`, and check logcat for `art_gate accepted=1 stage=OK mode=DYNAMIC_SDK32_36` and `Binder interceptor installed`.
4. **Apply Rules via Manager**: Grant Root to a compatible Manager client, confirm all 3 status layers (Guard converged, module `0.8-universal(8)`, PMS handshake filtered), and write rules to `/data/system/ifw/`. See [User Guide & Troubleshooting](./docs/en/USER_GUIDE.md) for migration and `READ_ONLY_SAFE` recovery steps.

<details>
<summary><b>Quick Reference: Boot Guard State Machine, Sync Binder Flags & 3-Layer Status</b></summary>

#### 1. Boot Guard v1 3-Boot Circuit Breaker
- Each new kernel `boot_id` invokes `post-fs-data.sh` → `guard begin --protocol 1`, incrementing `pending_count`.
- `service.sh` requires two consecutive matching samples of `sys.boot_completed=1`, `Service activity: found`, and identical `system_server` PID before writing `evidence.json` and calling `guard stable --protocol 1 --trusted-observation-sha256 <sha256>` (`pending_count=0`).
- Three consecutive unstabilized boots permanently latch **`READ_ONLY_SAFE`**, causing Companion to return `allowed=0` and skip all hooks. Clearing `SAFE` requires explicit operator confirmation (`guard reset --protocol 1 --confirm-operator`, writing an immutable `reset-<gen>.json` audit record).

#### 2. Sync Binder Routing Allowlist (`binder.c`)
- Routes only transaction codes dynamically resolved from `android.content.pm.IPackageManager$Stub`: `TRANSACTION_queryIntentActivities` (mandatory), `TRANSACTION_queryIntentActivityOptions`, and `TRANSACTION_queryIntentServices`.
- Accepts only synchronous flags `0x10 (TF_ACCEPT_FDS) | 0x02 (FLAG_COLLECT_NOTED_APP_OPS) | 0x20 (TF_CLEAR_BUF)`, strictly rejecting `0x01 (TF_ONE_WAY)` and unknown flag bits.
- Caller UID `0 (root)` and `2000 (shell)` bypass interception directly.

#### 3. 3-Layer Separated Status Model (`contracts/manager-status-contract.md`)
| Layer | Probe Source | Write-Gate Block Condition |
| --- | --- | --- |
| **Layer 1 · Boot Guard** | `/data/adb/intent-tools-boot-guard/bin/status --protocol 1` | `SAFE_LATCHED` / `PROTOCOL_ERROR` |
| **Layer 2 · Module Variant** | Read-only check of `/data/adb/modules/intent_startup_observer` (excluding `disable`/`remove`) | `CONFLICTING` / probe error |
| **Layer 3 · Live PMS Handshake** | Unprivileged query for `ACTION_PROCESS_TEXT` + `text/tigerinthewall` (filtered to `[]` when active) | Exceptions never treated as active |

</details>

---

<a id="build-from-source"></a>
## Build & Test from Source

See [Development, Build & Testing Guide](./docs/en/DEVELOPMENT.md) for full cross-compilation details.

| Tool / Dependency | Recommended Baseline |
| --- | --- |
| C / C++ Compiler & Linker | `clang` / `clang++` / `ld.lld` (verified on LLVM 19) |
| JDK | OpenJDK / Temurin `21` (bytecode target `--release 17`) |
| Android NDK (cross-build) | NDK `r27d` (API 32 loader / API 26 guard, 16 KB page-aligned) |
| Android SDK (DEX build) | `platforms/android-36/android.jar` + `build-tools/36.0.0/lib/d8.jar` (`--min-api 32`) |
| Annotations (DEX build) | `androidx.annotation:annotation-jvm` |

```sh
# 1. Bilingual docs parity & relative link verification (Docs CI)
python3 tools/verify_docs.py

# 2. Zygisk Module domain host tests (Module CI, no Android SDK/NDK required)
sudo -E python3 zygisk-module/boot-guard/build_c.py --host-only
sudo -E python3 zygisk-module/boot-chain/scripts/test_mock.py
sudo -E python3 zygisk-module/loader/rebuild-loader.py --host-only
bash zygisk-module/native-policy/run-tests.sh
python3 zygisk-module/transport-redesign/run.py

# 3. Manager App core domain host tests (App CI, fully isolated from module)
python3 manager-app/core-protocol/test-manager-protocol.py --host-only
python3 manager-app/backup-migration/build.py --host-only

# 4. Full dual-ABI cross-build & unified Fat Module ZIP (requires ANDROID_SDK_ROOT / ANDROID_NDK_HOME / ANDROID_ANNOTATION_JAR)
sudo -E python3 zygisk-module/packaging/build_universal_module.py --build-all
# Output: zygisk-module/dist/IFW-Enhance-Universal-SDK32-36-v0.8.zip + SHA256SUMS + build-receipt.json
```

### Branch Governance, Isolated Builds & Paired Module+App Co-Release
- **Domain-Isolated CI & Builds**: [`module-ci.yml`](./.github/workflows/module-ci.yml) / [`module-build.yml`](./.github/workflows/module-build.yml) (strictly `zygisk-module/`) and [`app-ci.yml`](./.github/workflows/app-ci.yml) / [`app-build.yml`](./.github/workflows/app-build.yml) (strictly `manager-app/` + app-only signing secrets) never mix directories or credentials; [`ci-gate.yml`](./.github/workflows/ci-gate.yml) dispatches affected domains into the required **`CI Gate`** check.
- **Synchronized Module + App Co-Release**: Both [`release-nightly.yml`](./.github/workflows/release-nightly.yml) and [`release-main.yml`](./.github/workflows/release-main.yml) invoke `module-build.yml` and `app-build.yml` in parallel on the exact same commit SHA, then run [`tools/assemble_paired_release.py`](./tools/assemble_paired_release.py) against [`contracts/release-train.json`](./contracts/release-train.json) to assert identical commit, `versionCode`, pairing contract, and artifact SHA-256s before publishing **both together in one GitHub Release** (failing closed on any mismatch).
- **`ci-build` (Nightly Integration Channel)**: Pushing any short-lived branch (`feat/**`, `fix/**`, `chore/**`, `dev/**`, `ci/**`, `docs/**`) triggers [`ci-build-automerge.yml`](./.github/workflows/ci-build-automerge.yml) to open a PR targeting `ci-build`, automatically squash-merge + delete the branch once `CI Gate` passes, and dispatch [`release-nightly.yml`](./.github/workflows/release-nightly.yml) to update the rolling paired `nightly` Pre-release.
- **`main` (Protected Stable Release Branch)**: **Auto-merge is strictly prohibited** (enforced by both GitHub Ruleset and workflow assertions). Maintainers manually review and merge `ci-build → main`, then cut a manual `v*.*.*` tag (or dispatch on `main`) to trigger [`release-main.yml`](./.github/workflows/release-main.yml) for Draft-First synchronized stable releases.

---

<a id="roadmap"></a>
## Roadmap

- [x] **Security Remediation & Scoped Baseline (`v0.7-pjz110-scoped`)**:
  - Solved `u:r:zygote:s0` `/data/adb` restrictions and `MSG_CTRUNC` via authenticated Root Companion IPC;
  - Fixed `x86_64` 64-bit `syscall` ABI and Android 16 sync Binder flags (`0x12`), eliminating `kr328.magic` leakage;
  - Completed physical OnePlus PJZ110 (Android 16, SELinux Enforcing) acceptance: cold reboot, `zygisk-sui` / LSPosed coexistence, settled Duck Detector parity, and live PMS filtering.
- [x] **Single-Package Unification & Universal SDK 32–36 (`v0.8-universal`)**:
  - Replaced hardcoded ROM offsets with runtime ELF64 `DT_GNU_HASH`/`DT_HASH` + `GetFunctionTable(bool)` dynamic ART resolver, verified against real API 34 & API 36 `libart.so` binaries;
  - Unified Boot Guard v1 (zero-`awk` POSIX `service.sh`) and dual-ABI Zygisk loaders into one Fat Module ZIP, verified end-to-end on the global BakaSU + Zygisk Next + LSPosed VM (fresh flash + legacy 2-module migration);
  - Froze 4 Next-Gen interface contracts, published the clean open-source repository, and wired GitHub Actions Host CI + bilingual docs lint.
- [ ] **Next Milestones (see [`docs/en/ROADMAP.md`](./docs/en/ROADMAP.md) & [`NEXT-GEN-ARCHITECTURE.md`](./NEXT-GEN-ARCHITECTURE.md))**:
  - **P0 · Cross-SDK Physical Regression Matrix**: Execute `v0.8` single-ZIP physical upgrade on Android 16 plus multi-OEM regressions across Android 12L–15 (API 32–35);
  - **P1 · Clean-Room Manager App (Kotlin + Jetpack Compose + Material 3)**: Implement the 3-layer live status dashboard, rule search/filtering/diff preview, deterministic sorted IFW XML writer, and SAF JSON v2 backup/restore;
  - **P2 · Cooperative Multi-Zygisk Chaining & Gradle/CMake Monorepo**: Explore cooperative `table_override_` chaining policy and unify builds under Gradle 8 + CMake + cloud-signed release workflows.

---

<a id="documentation"></a>
## Documentation

> Detailed Chinese docs live in [`docs/zh/`](./docs/zh/), mirrored 1:1 in English under [`docs/en/`](./docs/en/); frozen interface contracts live in [`contracts/`](./contracts/).

| Document | Audience | Summary |
| --- | --- | --- |
| [User Guide & Troubleshooting](./docs/en/USER_GUIDE.md) | Users | Single-ZIP install, legacy 2-module migration, runtime verification, and `READ_ONLY_SAFE` recovery |
| [Architecture & Security Design](./docs/en/ARCHITECTURE.md) | Architects / Developers | Dynamic SDK 32–36 ART gate, Companion IPC, scoped Binder router, and Boot Guard state machine |
| [Frontend Contract & Lifecycle Guide](./docs/en/FRONTEND_CONTRACT.md) | App / UI Developers | R1/R2/A1/A2 real-time vs async tiers, lifecycle & process-death resilience, 5-layer decoupling, M3E delegation & UI stability |
| [Compatibility & Verification Boundaries](./docs/en/COMPATIBILITY.md) | Users / Testers | API 32–37 support matrix, real `libart.so` ELF / VM / device evidence boundaries, and untested items |
| [Development, Build & Testing Guide](./docs/en/DEVELOPMENT.md) | Contributors / Maintainers | Toolchain setup, host CI commands, dual-ABI Fat Module builds, and docs/privacy gates |
| [Roadmap](./docs/en/ROADMAP.md) | Everyone | Completed milestones and P0–P2 evolution priorities (linked with [Next-Gen Blueprint](./NEXT-GEN-ARCHITECTURE.md)) |
| [Interface Contracts](./contracts/) | Client / Protocol Developers | [Guard v1 Schema](./contracts/guard-protocol-v1.schema.json) · [Manager Status](./contracts/manager-status-contract.md) · [Frontend Contract](./contracts/frontend-architecture-contract.md) · [Companion IPC](./contracts/companion-ipc-protocol.md) · [IFW XML](./contracts/ifw-xml-contract.md) |
| [Changelog](./CHANGELOG.md) | Everyone | `v0.8-universal`, `v0.7-pjz110-scoped`, and upstream `v22TIW` history |
| [Third-Party Notices](./THIRD_PARTY_NOTICES.md) | Legal / Audit | Upstream GPL-3.0 and MIT component attributions and modifications |

---

<a id="ai-collaboration"></a>
## Development Context & AI Collaboration Statement

- **Vibe Coding Practice & Maintainer Responsibility**: This repository grew out of the maintainer's **Vibe Coding remediation and Android systems-security learning practice** to modernize Intent Firewall enhancement under SELinux Enforcing, boot-loop safety, and cross-SDK compatibility. The maintainer defines engineering goals, reviews architectural trade-offs, and retains maintenance responsibility.
- **Cross-Agent Handover Chain**:
  - **Phase A · Initial Audit & Safety Baseline**: Assisted by the **Eta Agent platform** for initial binary/source auditing, Boot Guard v1 state machine design, minimal Java business DEX hardening, and host protocol fixtures.
  - **Phase B · Virtualization Harness, Physical Verification & v0.8 Universal Single-Package Refactor**: Handed over to **Google Antigravity** for rollback-safe BakaSU + Zygisk Next + LSPosed test VM orchestration, Root Companion IPC and `x86_64`/Android 16 fixes, physical Android 16 verification, zero-offset SDK 32–36 dynamic ART resolution, unified single-ZIP Boot Guard packaging, clean open-source publication, GitHub Actions CI, and bilingual documentation.
- **Honest Quality Boundaries**: Host C/Shell/JVM suites, real multi-API `libart.so` ELF tests, BakaSU + LSPosed VM acceptance, and docs link checks provide defense in depth, but **AI assistance and automated checks never substitute for independent security review and target-device testing**.

---

<a id="contributing"></a>
## Contributing

- **Issues**: Open a ticket in [GitHub Issues](https://github.com/Skydomainedge/Zygisk-App-IFW-Enhance-Next/issues) with your Android version / API level, ROM name, Root & Zygisk implementation version, `getenforce` status, and sanitized `IntentProduction` / `IFWEnhance` logs. **Never upload private keys, passwords, full personal rule backups, or device serial numbers.**
- **Pull Requests**: Keep PRs focused (separating native ART/Binder, Boot Guard, business DEX, and documentation changes) and report host unit tests, VM tests, and physical device tests separately without conflating layers.

---

<a id="attribution-license"></a>
## Attribution & License

### Upstream Credits
- Thanks to [Kr328](https://github.com/Kr328) (`Riru-IFWEnhance`, `ZygoteLoader`, `MagicLibrary`), [TigerBeanst](https://github.com/TigerBeanst) (`Riru-IFWEnhance-TIW`, `TigerInTheWall`), and [topjohnwu](https://github.com/topjohnwu) (Zygisk API Header). See [THIRD_PARTY_NOTICES.md](./THIRD_PARTY_NOTICES.md) for full details.

### License (GNU GPLv3)

```text
Zygisk-App-IFW-Enhance-Next — Unified Zygisk Intent Firewall Enhancer + Boot Guard
Based on Riru-IFWEnhance / Riru-IFWEnhance-TIW (Kr328, TigerBeanst)
Modified and modernized by Skydomainedge (2026)

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.
```

Distributed under the **GNU General Public License v3.0 (`GPL-3.0`)** — see [LICENSE](./LICENSE). Embedded or modified MIT-licensed components retain their respective license notices.
