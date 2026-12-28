# Zygisk-App-IFW-Enhance-Next

[![CI](https://github.com/Skydomainedge/Zygisk-App-IFW-Enhance-Next/actions/workflows/ci.yml/badge.svg)](https://github.com/Skydomainedge/Zygisk-App-IFW-Enhance-Next/actions/workflows/ci.yml)

Unified **Zygisk Intent Firewall (IFW) Enhancer + Boot Guard** for **Android 12L–16 (SDK 32–36)**, plus the clean-room protocol & architecture foundation for the next-generation Manager App.

Evolved from [TigerBeanst/Riru-IFWEnhance-TIW](https://github.com/TigerBeanst/Riru-IFWEnhance-TIW) and Kr328's `Riru-IFWEnhance` / `ZygoteLoader` / `MagicLibrary`.

---

## Key Features (`v0.8` Unified Single-Package Architecture)

1. **Single Unified Fat Module (`arm64-v8a` + `x86_64`)**
   - Integrates **Boot Guard v1** (fail-closed 3-boot `READ_ONLY_SAFE` boot-loop circuit breaker) directly inside the same Zygisk module (`id=intent_startup_observer`) — **only 1 ZIP to flash**.
   - Automatically verifies embedded SHA-256 hashes for the active ABI (`arm64-v8a` or `x86_64`), prunes unused ABI binaries, preserves existing Boot Guard `state.bin` (never silently clearing a `SAFE` latch), and cleanly migrates/removes legacy standalone `intent_readonly_guard`.
2. **Zero-Offset Dynamic ART Backend (SDK 32–36)**
   - Completely removes hardcoded per-ROM `libart.so` Build IDs, symbol indices, and `table_override_` offsets.
   - At `postServerSpecialize`, parses the mapped `libart.so` `PT_DYNAMIC` (`DT_GNU_HASH` / `DT_HASH`) using fault-safe `process_vm_readv` / pipe memory reads, cross-checks via `dladdr()`, and queries read-only `art::JNIEnvExt::GetFunctionTable(bool)` to strictly enforce **`PLAIN_ART_JNI` + `table_override_ == NULL`** (CheckJNI and conflicting overrides fail closed cleanly).
3. **SELinux Enforcing Root Companion & Zero `kr328.magic` Exposure**
   - Runs cleanly under **SELinux Enforcing** via an authenticated Zygisk Root Companion (`SO_PEERCRED` `uid=0, gid=0, pid>1`, random 16-byte nonce, `boot_id` match, `O_NOFOLLOW`, streaming SHA-256).
   - Tightly scopes `Binder.execTransact` interception to verified synchronous `IPackageManager` query transactions (`TF_ACCEPT_FDS | FLAG_COLLECT_NOTED_APP_OPS | TF_CLEAR_BUF`, rejecting `TF_ONE_WAY`, `root`/`shell` bypass, zero `kr328.magic` interface descriptor or local interface leakage).
   - Supports both `int` (SDK 32) and `long` (SDK 33–36) `IPackageManager` query flags with no narrowing truncation.
4. **16KB Page-Size Ready & Zero-`awk` Boot Lifecycle**
   - Native binaries compiled with `-z max-page-size=16384`, `-z relro -z now -z noexecstack`.
   - `service.sh` uses pure POSIX `sh` PID parsing (no external `awk` dependency) for broader Android 12–16 ROM compatibility.

---

## Repository Structure

| Directory | Purpose |
| :--- | :--- |
| `production-adapter/repaired-loader/` | Native C/C++ Zygisk loader, authenticated Root Companion (`guard_gate.c`), dynamic SDK 32–36 ART backend (`art_backend.c`), scoped PMS Binder router (`binder.c`), and host C unit tests |
| `production-adapter/business-dex/` | Hardened Java `classes.dex` (`Proxy`, `Firewall`, `ServiceManagerProxy`, `ServerProxy`, `BinderInterceptors`) and contract tests |
| `boot-guard/` | Native C Boot Guard v1 CLI (`guard.c`) and 40+ host security/tamper/symlink/replay test cases |
| `boot-chain/` | Root lifecycle scripts (`common.sh`, `post-fs-data.sh`, `service.sh`) and 16 lifecycle mock tests |
| `hideapi/` | Compile-only Android framework hidden API stubs (never shipped in `classes.dex`) |
| `manager-integration/` | Clean-room Java 3-layer separated status protocol (`Protocol`, `RootClient`, `Safety`, `IfwRulesBridge`) and host unit tests |
| `backup-migration/` | Strict JSON backup validator/parser (`StrictBackup.java` + 26 host fixtures) |
| `contracts/` | Frozen interface contracts for Guard v1, Manager 3-layer status, Companion IPC, and IFW XML |
| `packaging/` | Reproducible single-package Fat Module builder (`build_universal_module.py`) |
| `NEXT-GEN-ARCHITECTURE.md` | Roadmap to v1.0 Jetpack Compose / Material 3 Manager App & unified Gradle/CMake monorepo |

---

## Building & Testing

### 1. Run Host Unit Tests (Linux / WSL, requires `clang`, `python3`, JDK 17/21)
```bash
# Boot Guard C host fixture suite (39 root-enforced cases)
sudo -E python3 boot-guard/build_c.py --host-only

# Boot-chain 16 lifecycle mock tests (zero-awk POSIX sh)
sudo -E python3 boot-chain/scripts/test_mock.py

# Native loader host tests: Binder router, dynamic ART ELF64 resolver, Companion IPC + Guard gate
sudo -E python3 production-adapter/rebuild-loader.py --host-only

# Manager 3-layer status protocol & RootClient tests
python3 manager-integration/test-manager-protocol.py --host-only

# Strict JSON backup parser tests (25 fixtures)
python3 backup-migration/build.py --host-only
```

### 2. Build Unified Flashable Module ZIP (`arm64-v8a` + `x86_64`)
Requires `clang`/`lld`, JDK 17/21, Android SDK (`ANDROID_SDK_ROOT` with API 34–36 `android.jar` & `d8.jar`), Android NDK r27+ (`ANDROID_NDK_HOME` or `NDK_SYSROOT`), and `androidx.annotation` jar (`ANDROID_ANNOTATION_JAR` or Gradle cache):
```bash
sudo -E python3 packaging/build_universal_module.py --build-all
# Output: dist/IFW-Enhance-Universal-SDK32-36-v0.8.zip + dist/SHA256SUMS + dist/manifest.json
```

---

## Verification Status & Scope Notes

- **Verified**:
  - Host ELF64 resolution against real `libart.so` binaries across API 34 (`x86_64`) and API 36 (`arm64-v8a` OnePlus PJZ110 & `x86_64` Google Guest).
  - Full host unit test suites (ART backend, Binder router, Root Companion IPC, Boot Guard 40+ cases, Boot Chain 16 mock cases, Manager Protocol, StrictBackup).
  - End-to-end single-ZIP fresh flash + reboot + LSPosed v2.2.2 coexistence + live PMS filtering + zero `kr328.magic` + legacy 2-module upgrade migration on an Android 16 (API 36) BakaSU + Zygisk Next SELinux Enforcing test VM.
- **Honest Caveat**:
  - Android 12L–15 (SDK 32–35) support is engineered against stable AOSP exported ART symbols (`SetTableOverride` / `GetFunctionTable`) and `IPackageManager` `int`/`long` overloads, and fails closed safely (with 3-boot Boot Guard protection) on heavily customized ROMs that run `CheckJNI` or hold a conflicting `table_override_`.

---

## License

Licensed under the **GNU General Public License v3.0** — see [LICENSE](./LICENSE) and [THIRD_PARTY_NOTICES.md](./THIRD_PARTY_NOTICES.md).
