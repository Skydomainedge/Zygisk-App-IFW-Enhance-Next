# Roadmap

[简体中文](../zh/ROADMAP.md) · **English** · [Back to Home](../../README_EN.md)

This roadmap tracks completed milestones and prioritized next steps toward **IFW Enhance Next v1.0**. For deep technical design details, see [`NEXT-GEN-ARCHITECTURE.md`](../../NEXT-GEN-ARCHITECTURE.md).

---

## Completed Milestones

- **Security Remediation & Scoped Physical Baseline (`v0.7-pjz110-scoped`)**:
  - Authenticated Zygisk Root Companion IPC (resolving `u:r:zygote:s0` `/data/adb` denials and `MSG_CTRUNC`);
  - Fixed `x86_64` 64-bit `syscall` ABI and Android 16 sync Binder flags (`0x12`);
  - Eliminated `kr328.magic` leakage; passed physical OnePlus PJZ110 (Android 16, SELinux Enforcing) cold boot, `zygisk-sui`/LSPosed coexistence, settled Duck Detector parity, and live PMS filtering.
- **Single-Package Unification & Universal SDK 32–36 (`v0.8-universal`)**:
  - Zero-offset runtime ELF64 `DT_GNU_HASH`/`DT_HASH` + `GetFunctionTable(bool)` dynamic ART safety gate;
  - Unified Boot Guard v1 (zero-`awk` POSIX `service.sh`) + dual-ABI Zygisk Fat Module + seamless legacy 2-module migration;
  - Frozen 4 Next-Gen contracts (`contracts/`), clean open-source repository, green GitHub Actions Host CI, and 1:1 bilingual documentation portal.

---

## Upcoming Priorities

### P0 · Cross-SDK Physical Regressions & Automated Releases
- [ ] Run physical `v0.8` single-ZIP upgrade regression on OnePlus PJZ110 (Android 16), validating legacy 2-module cleanup, cold boot convergence, settled Duck Detector parity, and real ShareBox filtering.
- [ ] Expand physical/OEM validation matrix across Android 12L, 13, 14, and 15 (API 32–35).
- [ ] Add a tag-driven GitHub Actions Release workflow that cross-compiles `IFW-Enhance-Universal-SDK32-36-*.zip` with `SHA256SUMS` and build receipts (Draft-First).

### P1 · Clean-Room Manager App (Kotlin + Jetpack Compose + Material 3)
- [x] Freeze the Frontend Architecture & Lifecycle Management Contract ([`contracts/frontend-architecture-contract.md`](../../contracts/frontend-architecture-contract.md), [`contracts/frontend-lifecycle-spec.json`](../../contracts/frontend-lifecycle-spec.json), and [Frontend Contract Guide](./FRONTEND_CONTRACT.md)), delegating visual tokens to the external M3E template repo while locking down the 4-tier concurrency matrix, 5-layer decoupling, process-death survival, and runtime UI stability gates.
- [ ] Replace the legacy smali-patched client once the external UI modernization template lands, building on [`contracts/manager-status-contract.md`](../../contracts/manager-status-contract.md) and `manager-app/`:
  - Dynamic Color (Monet), adaptive light/dark theme, edge-to-edge layout, and Android 16 predictive back;
  - Live 3-layer status dashboard (Boot Guard generation/SAFE latch + guided reset, module variant / bypass warning banner, live PMS handshake + rule counts);
  - Fast search & filtering by app/package/category (`Send / Multi / View / Text / Browser`) and installed vs archived/uninstalled rules (never silently losing uninstalled app rules);
  - Pre-apply rule diff preview and **deterministic sorted IFW XML emission**;
  - Backwards-compatible SAF JSON v2 backup/restore (supporting legacy 437+ `TigerInTheWall` / `RnIntentClean` backups) with hash-chained audit viewer.

### P2 · Cooperative Multi-Zygisk Chaining & Unified Gradle / CMake Monorepo
- [ ] Design safe cooperative chaining policy when another verified Zygisk module sets `table_override_` earlier in `postServerSpecialize` (strictly retaining zero `kr328.magic` and `PLAIN_ART_JNI` integrity).
- [ ] Consolidate `app/`, `core-protocol/`, `module-native/` (CMake + NDK), `module-dex/`, and `packaging/` into a unified Gradle 8.x + AGP 8.x + CMake/Ninja monorepo backed by three-stage CI (host tests → portable BakaSU/LSPosed A/B VM → cloud-signed releases).
