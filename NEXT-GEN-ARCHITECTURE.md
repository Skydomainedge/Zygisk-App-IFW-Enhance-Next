# Next-Gen Architecture Blueprint (v1.0 Roadmap)

This blueprint builds directly on the unified **v0.8 Universal SDK 32–36** single-package module and frozen interface contracts (`contracts/`) to guide the next-generation milestones: **Manager APK UI Modernization**, **Expanded Cross-ROM/Multi-Zygisk Compatibility**, and **Unified Gradle/CMake/CI Toolchain**.

---

## Pillar 1: Manager APK UI Modernization (Greenfield Kotlin + Compose + Material 3)

### Current State in v0.8
- Core Root Client, 3-layer status protocol, IFW XML bridge, and strict JSON backup parser are implemented in clean Java under `manager-integration/` and `backup-migration/`, decoupled from any specific UI shell via `contracts/manager-status-contract.md` and `contracts/ifw-xml-contract.md`.

### Target v1.0 Design
1. **Clean-Room Kotlin + Jetpack Compose + Material 3**:
   - Dynamic Color (Monet), Dark/Light adaptive theme, edge-to-edge layout, predictive back gesture (Android 16 / API 36 native).
   - Dedicated **3-Layer Live Status Dashboard** implementing [`contracts/manager-status-contract.md`](./contracts/manager-status-contract.md):
     - Card 1: Boot Guard (`generation`, `pending`, `SAFE` latch + guided operator reset flow).
     - Card 2: Native Module Variant & Companion status (with unmistakable red banner if a bypass/debug variant is active).
     - Card 3: Live PMS Handshake (`ACTION_PROCESS_TEXT` + `text/tigerinthewall`) + loaded IFW rule counts.
2. **Rule Management UX**:
   - Fast search/filter by app name, package, category (`Send / Multi / View / Text / Browser`), installed vs archived/uninstalled rules (never silently losing rules for uninstalled apps).
   - Built-in rule diff preview before applying, and **deterministic sorted XML emission** (making IFW XML SHA-256 identical across devices).
3. **Backup & Restore UX**:
   - Schema-versioned JSON (`v2`) with full backwards compatibility for legacy `TigerInTheWall` / `RnIntentClean` 437+ backups (`backup-migration/src/migration/StrictBackup.java`).
   - Native SAF `ActivityResultContracts.OpenDocument` / `CreateDocument` with clear progress & validation summary + hash-chained audit viewer.

---

## Pillar 2: Cross-Device & Cross-ROM Compatibility (Completed in v0.8, Expanding in v1.0)

### Completed in v0.8
1. **Dynamic Runtime ART Symbol & Safety Gate (`art_backend.c`)**:
   - Zero hardcoded ROM Build IDs, symbol indices, or `table_override_` offsets.
   - Parses mapped `libart.so` `PT_DYNAMIC` (`DT_GNU_HASH` / `DT_HASH`) via fault-safe `read_mem()`, cross-validates via `dladdr()`, and calls read-only `art::JNIEnvExt::GetFunctionTable(bool)` to prove `table_override_ == NULL` and `PLAIN_ART_JNI` (rejecting CheckJNI and conflicting hooks fail-closed).
2. **Unified Single-Package Fat Module (`packaging/build_universal_module.py`)**:
   - Integrates Boot Guard v1 (`arm64-v8a` + `x86_64`) and Zygisk loader (`arm64-v8a` + `x86_64`) + hardened `classes.dex` into one flashable ZIP, with seamless legacy `intent_readonly_guard` migration and zero-`awk` POSIX `service.sh`.
3. **API-Independent PMS Binder Dispatch**:
   - Dynamically resolves `TRANSACTION_queryIntentActivities`, `TRANSACTION_queryIntentActivityOptions`, and `TRANSACTION_queryIntentServices` from live `IPackageManager$Stub`, supporting both `int` (SDK 32) and `long` (SDK 33–36) flags with strict sync IPC flag allowlisting (`TF_ACCEPT_FDS | FLAG_COLLECT_NOTED_APP_OPS | TF_CLEAR_BUF`, rejecting `TF_ONE_WAY`).
   - Zero `kr328.magic` local interface or transaction exposure.

### Next Enhancements (v1.0)
- Cooperative multi-Zygisk chaining policy for environments where another verified Zygisk module installs a `table_override_` earlier in `postServerSpecialize`.
- Automated verification matrix across Android 12L, 13, 14, 15, and 16 AVD images.

---

## Pillar 3: Modern Reproducible Build & CI Toolchain

### Target v1.0 Monorepo Layout
```text
Zygisk-App-IFW-Enhance-Next/
├── app/                  # Kotlin + Compose + Material 3 Manager APK (Gradle + AGP 8.x)
├── core-protocol/        # Pure JVM module: Guard Protocol v1 + 3-layer status + IFW XML serializer + JUnit 5 tests
├── module-native/        # CMake + NDK r27d+ (arm64-v8a + x86_64): Zygisk loader, Root Companion, dynamic ART backend, Boot Guard CLI
├── module-dex/           # Android library compiled to classes.dex: Binder interceptor + PMS filter (zero kr328.magic)
├── packaging/            # Deterministic single-package Fat Module builder + SHA256SUMS
└── .github/workflows/    # Automated host C/Java CI + release pipeline
```

### Verification Pipeline
1. **Stage 1 (Host Fast Gate, GitHub Actions CI)**: C host unit tests (`test-art-backend`, `test-binder`, `test-guard`, `boot-guard` 40+ cases), `boot-chain` 16 lifecycle mock tests, JVM `ProtocolTest` / `RootClientTest`, `StrictBackup` 26 JSON fixtures, and `ServerProxy` contract tests.
2. **Stage 2 (A/B Rooted Test VM Gate)**: Portable BakaSU/KernelSU + Zygisk Next + LSPosed VM (`$BAKASU_VM_HOME`) automated fresh flash, reboot convergence, live PMS filtering, `kr328.magic` cleanliness, and legacy upgrade migration.
3. **Stage 3 (Signing & Release Gate)**: Signing credentials supplied strictly via CI secrets (never committed), 16KB page-aligned binaries (`-z max-page-size=16384`), deterministic ZIP timestamps, and automated zero-secret checks.
