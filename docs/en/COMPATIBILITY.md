# Compatibility & Verification Boundaries

[简体中文](../zh/COMPATIBILITY.md) · **English** · [Back to Home](../../README_EN.md)

This document clearly separates **offline static / ELF64 verification**, **A/B virtual machine acceptance**, and **physical device testing** without conflating one layer with another.

---

## 1. Android SDK & Architecture Matrix

| Android Version / API | ABI | Dynamic ART Symbols | PMS Flags Signature | Boot Guard Lifecycle | Verification Level |
| --- | --- | --- | --- | --- | --- |
| **Android 16 (API 36)** | `arm64-v8a` | Verified on real PJZ110 `libart.so` ELF64 | `long` | Zero-`awk` POSIX `sh` | `v0.7` core pipeline verified on physical OnePlus PJZ110; **`v0.8` single-ZIP physical upgrade pending** |
| **Android 16 (API 36)** | `x86_64` | Verified on real Google Guest `libart.so` ELF64 | `long` | Zero-`awk` POSIX `sh` | **`v0.8` single-ZIP end-to-end VM verified** (fresh flash + cold reboot + LSPosed coexistence + PMS filtering + legacy migration) |
| **Android 15 (API 35)** | `arm64-v8a` / `x86_64` | Dynamic `DT_GNU_HASH` / `DT_HASH` | `long` | Zero-`awk` POSIX `sh` | Offline compile & freestanding API 35 passed; **device testing pending** |
| **Android 14 (API 34)** | `arm64-v8a` / `x86_64` | Verified on real Google Play `x86_64` `libart.so` ELF64 | `long` | Zero-`awk` POSIX `sh` | Real ELF64 resolution passed; **device testing pending** |
| **Android 13 (API 33)** | `arm64-v8a` / `x86_64` | Dynamic `DT_GNU_HASH` / `DT_HASH` | `long` | Zero-`awk` POSIX `sh` | Offline compile & `ServerProxy` `long` contracts passed; **device testing pending** |
| **Android 12L (API 32)** | `arm64-v8a` / `x86_64` | Dynamic `DT_GNU_HASH` / `DT_HASH` | `int` | Zero-`awk` POSIX `sh` | API 32 target link, `--min-api 32` DEX & `ServerProxy` `int` contracts passed; **device testing pending** |
| **Android 12 & below (≤31)** | — | — | — | — | **Not supported** (`customize.sh` aborts fail-closed below API 32) |
| **Android 17+ (≥37)** | — | Runtime fail-closed attempt | Unverified | — | **Not claimed supported** (install-time warning) |

---

## 2. Recorded Evidence Summary

### 2.1 Real `libart.so` ELF64 Offline Resolution (Same Offset-Free `art_backend.c`)
| Source Image | ABI / API | GNU Build ID | Resolved `SetTableOverride` | Resolved `GetFunctionTable` |
| --- | --- | --- | --- | --- |
| OnePlus PJZ110 ColorOS | `arm64-v8a` / API 36 | `1e79d1cc6407955add96712f4f18fe0f` | `0xac1338` | `0xac0944` |
| Google Guest Emulator | `x86_64` / API 36 | `108a321dc93c20580e74b855c407e975` | `0x686c60` | `0x685e20` |
| Google Play Emulator | `x86_64` / API 34 | `b6dc79e02101ea00827a35a55ab6597a` | `0x5f6090` | `0x5f5320` |

### 2.2 Global A/B Test VM `v0.8` Single-ZIP End-to-End Acceptance
- **Environment**: Android 16 (`x86_64`, SELinux Enforcing) + BakaSU `v4.2.0-rc3 (35304/6)` + Zygisk Next `1.5.3 (880)` + LSPosed `v2.2.2 (7954)`.
- **Fresh Single-ZIP Install**: Flashed only `IFW-Enhance-Universal-SDK32-36-v0.8.zip` via `ksud module install` → pruned `arm64-v8a` and initialized Boot Guard → cold reboot → Guard converged (`pending=false, gen=3`) → `art_gate accepted=1 stage=OK mode=DYNAMIC_SDK32_36` → `art_publish returned=1` → `binder_init codes=3` → `Binder interceptor installed` → `LSPosedService: version 2.2.2 (7954)` coexisted cleanly → live PMS handshake filtered to `[]` (shell observed `ModuleAvailable`), `kr328.magic` threw `SecurityException`, `8×10` concurrency consistent, 0 tombstones, 0 kernel panics.
- **Legacy 2-Module Migration**: Injected simulated legacy `intent_readonly_guard`, re-flashed single ZIP → preserved `state.bin` → legacy module removed cleanly after reboot (`legacy_removed: true`), Guard converged (`gen=5, pending=false`), PMS filtering remained active.

### 2.3 Physical Device Baseline (`OnePlus PJZ110`, Android 16 `arm64-v8a`, `v0.7` Core)
- Verified cold reboot under SELinux Enforcing, `zygisk-sui` chained coexistence, `LSPosed` coexistence, real ordinary-UID PMS browser/text/share filtering, and settled (90s+) Duck Detector parity (zero new detections, zero `kr328.magic`).

---

## 3. Known OEM & Coexistence Limitations

1. **Multi-Zygisk `table_override_` Ordering**:
   - `art_backend.c` strictly requires `table_override_ == NULL` at publication. When loaded before `zygisk-sui` (verified on PJZ110), both chain cleanly; if another Zygisk module occupies `table_override_` first, this module fails closed. Cooperative chaining is tracked in the [Roadmap](./ROADMAP.md).
2. **Heavily Customized `IntentFirewall` Fields**:
   - `Firewall.java` walks class hierarchies via `getDeclaredFieldHierarchy` for `this$0` and `mIntentFirewall`; if an OEM renames or removes `mIntentFirewall`, filtering falls back safely to passthrough and logs the exception.
3. **32-Bit Only (`armeabi-v7a`) Devices**:
   - Only 64-bit `arm64-v8a` and `x86_64` are supported; `customize.sh` aborts fail-closed on 32-bit architectures.
