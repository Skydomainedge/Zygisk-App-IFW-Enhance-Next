# User Guide & Troubleshooting

[简体中文](../zh/USER_GUIDE.md) · **English** · [Back to Home](../../README_EN.md)

This guide covers single-ZIP installation, seamless migration from the legacy 2-module layout, runtime verification, and safe recovery from Boot Guard `READ_ONLY_SAFE` latches for **IFW Enhance Next (`v0.8-universal`)**.

---

## 1. Prerequisites

- **Android Version**: Android 12L–16 (API 32–36), 64-bit `arm64-v8a` phone or `x86_64` test VM.
- **Root & Zygisk Framework**: BakaSU / KernelSU / APatch / Magisk with Zygisk enabled (Zygisk Next / ReZygisk / Magisk Zygisk).
- **Security Posture**: Designed for standard **SELinux Enforcing**; never disable SELinux or loosen `/data/adb` permissions.

---

## 2. Single-ZIP Installation & Legacy Migration

### 2.1 Fresh Install
1. **Download Matching Pairs from the Same Release**: Always download the Zygisk Module and Manager App together from the exact same GitHub Release entry (verifiable via the bundled `SHA256SUMS` and `release-manifest.json`)—**never mix Module and App builds across different releases**.
2. Flash `IFW-Enhance-Universal-SDK32-36-<version>.zip` inside BakaSU / KernelSU / Magisk Manager (Boot Guard v1 and both 64-bit Zygisk loaders are embedded inside—**do not flash a separate Boot Guard ZIP**).
2. `customize.sh` automatically:
   - Checks Android SDK API level (aborts fail-closed below API 32; warns above API 36 while relying on runtime fail-closed gates);
   - Selects the active 64-bit ABI (`arm64-v8a` or `x86_64`), verifies SHA-256 of `.so`, `guard`, and `classes.dex`, and removes unused ABI binaries;
   - Installs `/data/adb/intent-tools-boot-guard/bin/guard` (`0700`) and the `status` symlink;
   - Initializes `guard init --protocol 1` ONLY when `/data/adb/intent-tools-boot-guard/state/state.bin` does not yet exist.
3. **Reboot** and let Android settle for ~15–30 seconds so `service.sh` completes two consecutive stability checks and converges Boot Guard.

### 2.2 Upgrading from Legacy 2-Module Layout (`v0.7`)
If your device previously ran both `intent_readonly_guard` and `intent_startup_observer`:
- **Flash `IFW-Enhance-Universal-SDK32-36-v0.8.zip` directly** without manually uninstalling the old modules;
- Existing `state.bin` history and generation counters are preserved intact (**an active `SAFE` latch is never silently cleared**);
- Legacy `/data/adb/modules/intent_readonly_guard` is automatically marked `disable` + `remove` and cleanly purged on the next reboot.

---

## 3. Runtime Verification Checklist

### 3.1 Verify Boot Guard Status
```sh
su -c "/data/adb/intent-tools-boot-guard/bin/status --protocol 1"
```
Expected converged fields:
- `"guard_verified": true`
- `"state": "READ_ONLY_PRODUCTION_BLOCKED"` (not `READ_ONLY_SAFE`)
- `"pending": false` and `"pending_count": 0`

> Note: `"hook_active": false` and `"table_writes": false` describe **only the standalone `guard` CLI executable** (`"capability_scope": "THIS_EXECUTABLE_ONLY_NOT_SYSTEM_GLOBAL"`), NOT system-wide PMS filtering.

### 3.2 Verify Dynamic ART Gate & Binder Interceptor Logs
```sh
su -c "logcat -b all -d | grep -E 'IntentProduction|IFWEnhance'"
```
Expected healthy boot sequence:
1. `IntentProduction: guard_pre allowed=1 ...`
2. `IntentProduction: art_gate accepted=1 stage=OK mode=DYNAMIC_SDK32_36 build_id=<hex> ...`
3. `IntentProduction: art_publish returned=1 mode=DYNAMIC_SDK32_36 ...`
4. `IntentProduction: binder_init codes=3 ...`
5. `IFWEnhance: Binder interceptor installed`
6. On first filtered query: `IFWEnhance: IntentFirewall of ActivityManagerService: ...`

---

## 4. Recovering from `READ_ONLY_SAFE`

If three consecutive boots fail to converge via `service.sh`, Boot Guard permanently latches `READ_ONLY_SAFE`:
- **Behavior**: `guard_pre` returns `allowed=0 reason=READ_ONLY_SAFE`, skipping all ART/Binder publication so Android boots cleanly; the Manager write gate also blocks `/data/system/ifw/` edits.
- **Investigation**: Inspect recent `*-begin/` and `*-observe/` receipts under `/data/adb/modules/intent_startup_observer/runtime/` to see why boot failed to stabilize.
- **Explicit Operator Reset**:
  ```sh
  su -c "/data/adb/intent-tools-boot-guard/bin/guard reset --protocol 1 --confirm-operator"
  ```
  This writes an immutable audit record (`reset-<generation>.json`) and sets `pending=1`; reboot once normally and confirm `service.sh` converges back to `pending=false`.

---

## 5. Troubleshooting

| Symptom | Likely Cause | Action |
| --- | --- | --- |
| `art_gate accepted=0 stage=OVERRIDE_ZERO_CHECK` | Another Zygisk module set `JNIEnvExt::table_override_` earlier | Review active Zygisk modules; loader failed closed cleanly to avoid conflicts |
| `art_gate accepted=0 stage=PLAIN_ART_JNI_MATCH` | `CheckJNI` is active (typical on debug builds) | `CheckJNI` tables are intentionally rejected fail-closed |
| `guard_pre allowed=0 reason=CURRENT_BOOT_MISMATCH` | `post-fs-data.sh` did not run on this boot | Verify Root/Zygisk is not in safe mode and the module is enabled |
| `guard_pre allowed=0 reason=COMPANION_CONNECT_FAILED` | Zygisk Companion unavailable | Verify Zygisk is active and `zygisk/<abi>.so` has mode `0755` |
| `/data/system/ifw/` rules seem ignored | XML error, or testing from `root`/`shell` (bypassed by design) | Check `logcat | grep IntentFirewall` for `Read new rules` and test as an ordinary app UID |
