# Architecture & Security Design

[简体中文](../zh/ARCHITECTURE.md) · **English** · [Back to Home](../../README_EN.md)

This document details the core security invariants of **IFW Enhance Next**: the zero-offset dynamic SDK 32–36 ART backend, SELinux Enforcing Root Companion IPC, scoped synchronous PMS Binder routing, and the Boot Guard v1 state machine. Formal interface contracts reside in [`contracts/`](../../contracts/).

---

## 1. Security Invariants & Design Principles

1. **Never Weaken OS Security Boundaries**: Runs strictly under **SELinux Enforcing**; never runs `setenforce 0`, never uses `chmod 777`, and never relaxes `/data/adb` permissions.
2. **Fail-Closed Over Forced Injection**: Any failure across Companion authentication, Guard verification, ELF parsing, ART gating, Binder transaction lookup, or DEX loading aborts cleanly with `published=0`, keeping `system_server` boot intact.
3. **Minimal Surface & Zero `kr328.magic` Leakage**: Never injects custom interface descriptors or `queryLocalInterface("kr328.magic")` tokens into `IPackageManager`, never intercepts `dump`, `shell`, `oneway`, or `root`/`shell` callers, and never calls `Binder.clearCallingIdentity()`.

---

## 2. Authenticated Zygisk Root Companion IPC (`guard_gate.c`)

### Why a Root Companion Is Required
During `preServerSpecialize`, even with `euid == 0`, the process still executes in SELinux domain `u:r:zygote:s0`:
- SELinux denies `zygote` `search`/`open` on `/data/adb` (`adb_data_file`);
- Passing `/data/adb` directory FDs over `SCM_RIGHTS` triggers `security_file_receive` rejection (`MSG_CTRUNC`).

### Protocol Guarantees (see [`contracts/companion-ipc-protocol.md`](../../contracts/companion-ipc-protocol.md))
- **Peer Authentication**: Server verifies `getsockopt(fd, SOL_SOCKET, SO_PEERCRED, ...)` requiring `uid == 0 && gid == 0 && pid > 1`.
- **Replay Protection & Bounded I/O**: Both peers enforce 2-second `SO_RCVTIMEO` / `SO_SNDTIMEO`; the client sends a 16-byte `/dev/urandom` nonce and current `/proc/sys/kernel/random/boot_id`, which the server validates and echoes.
- **Compile-Time Fixed Paths + `O_NOFOLLOW`**: Clients cannot supply paths or FDs; the server walks fixed state and module paths with `openat(..., O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC)`, enforcing strict ownership and modes (`0700` state dir, `0600` regular `state.bin` with `st_nlink == 1`).
- **Dual-End Streaming SHA-256**: After verifying non-`SAFE` Guard v1 state, the server streams `module.prop` and `classes.dex` with SHA-256 digests; the client verifies hashes and locks both anonymous mappings read-only via `mprotect(..., PROT_READ)`.

---

## 3. Zero-Offset Dynamic SDK 32–36 ART Gate (`art_backend.c`)

`v0.8` eliminates all hardcoded per-device `libart.so` Build IDs and static symbol/slot offsets:

1. **Fault-Safe Memory Reads**: All process/ELF inspections use `read_mem()` (`syscall(SYS_process_vm_readv, ...)` with explicit 64-bit `long` arguments to prevent `x86_64` 7th-arg stack-garbage `EINVAL`, falling back to non-blocking `pipe2` read/write on `ENOSYS`/`EPERM`/`EACCES`).
2. **Locating `libart.so`**: Matches `/apex/com.android.art{,@ver,.release,.debug}/lib64/libart.so` or `/system/lib64/libart.so` via `dl_iterate_phdr()`, with `dladdr(*env)` + `Elf64_Ehdr` fallback.
3. **`PT_DYNAMIC` Symbol Resolution**: Searches `DT_GNU_HASH` (Bloom filter + 4096-step chain bound) with `DT_HASH` fallback to resolve two stable AOSP exported symbols and cross-check both via `dladdr()`:
   - `_ZN3art9JNIEnvExt16SetTableOverrideEPK18JNINativeInterface`
   - `_ZN3art9JNIEnvExt16GetFunctionTableEb`
4. **Mathematical Proof of `PLAIN_ART_JNI` & `table_override_ == NULL`**:
   - Upstream ART (`art/runtime/jni/jni_env_ext.cc`) implements:
     ```cpp
     const JNINativeInterface* JNIEnvExt::GetFunctionTable(bool check_jni) {
       const JNINativeInterface* override = JNIEnvExt::table_override_;
       if (override != nullptr) return override;
       return check_jni ? GetCheckJniNativeInterface() : GetJniNativeInterface();
     }
     ```
   - Calling read-only `plain_tbl = GetFunctionTable(false)` and `check_tbl = GetFunctionTable(true)`:
     - If `plain_tbl == check_tbl`, `table_override_` is non-null → **fail-closed rejection**;
     - If `plain_tbl != check_tbl`, `table_override_ == NULL` is guaranteed, `plain_tbl` is the native table, and `check_tbl` is the CheckJNI table;
     - Verifies both tables reside in `libart.so` `PF_R` segments, `*env == plain_tbl` (rejecting CheckJNI), 16 critical JNI slots point into `libart.so` `PF_R|PF_X` segments, and 5 canary slots differ from `check_tbl`.
5. **Final Publish Gate**: `art_backend_publish()` re-verifies `guard_gate_post()` (same `boot_id`, ≤30 s freshness), `GetFunctionTable(false) == art->original`, and `GetFunctionTable(true) != art->original` before issuing `memory_order_release` and calling `set_override(&resident_table)`.

---

## 4. Scoped Sync PMS Binder Routing & Business DEX (`binder.c` + `business-dex/`)

- **Lock-Free Fast Path**: `binder.c` overrides `CallBooleanMethod{,V,A}` on `resident_table` and routes to the proxy Binder ONLY when all six predicates hold:
  1. `method == Binder.execTransact(IJJI)Z`;
  2. Non-reentrant (`_Thread_local int routing == 0`) with no pending JNI exception;
  3. Receiver `obj` matches the registered `package` (`IPackageManager`) Binder;
  4. `code` matches dynamically resolved `TRANSACTION_queryIntentActivities`, `TRANSACTION_queryIntentActivityOptions`, or `TRANSACTION_queryIntentServices`;
  5. `flags` strictly fall within `0x10 | 0x02 | 0x20` (`TF_ONE_WAY` and unknown flags rejected);
  6. `Binder.getCallingUid()` is neither `0 (root)` nor `2000 (shell)`.
- **Java Filtering Layer**:
  - `ServiceManagerProxy` hooks `addService("package", service)` and registers only `IPackageManager` via `BinderInterceptors.install`;
  - `Proxy` preserves all six `int` (SDK 32) and `long` (SDK 33–36) query overloads (verified zero `l2i` narrowing via `javap`), filters the manager handshake `ACTION_PROCESS_TEXT + text/tigerinthewall` to `[]` for Layer 3 liveness probing, delegates ordinary app queries to `AMS.mIntentFirewall.checkStartActivity` / `checkService`, and always restores original `Intent` component/package in `finally`.

---

## 5. Boot Guard v1 State Machine (`boot-guard/` + `boot-chain/`)

- **On-Disk Format** (see [`contracts/guard-protocol-v1.schema.json`](../../contracts/guard-protocol-v1.schema.json)): Fixed 4912-byte `Envelope` (4880-byte `State` + 32-byte SHA-256), guarded by `flock` and atomic `renameat + fsync`, rejecting symlinks, hardlinks, FIFOs, truncation, and loose permissions.
- **Anti-Replay & Zero-`awk` Observation**: Tracks up to 128 unique `boot_id`s to prevent rollback replay; `service.sh` extracts `system_server` PID using pure POSIX `sh` `while read`, avoiding missing-`awk` failures on Android 12–14 ROMs.

---

## 6. Manager App Frontend Architecture & Lifecycle Contract (`manager-app/`)

- Frontend architecture and lifecycle invariants are governed by [`contracts/frontend-architecture-contract.md`](../../contracts/frontend-architecture-contract.md) and the machine-readable [`contracts/frontend-lifecycle-spec.json`](../../contracts/frontend-lifecycle-spec.json); see the dedicated guide [Frontend Architecture Contract & Lifecycle Management](./FRONTEND_CONTRACT.md).
- Key invariants include delegating visual styling tokens to the external M3E template repository, the 4-tier concurrency model (R1 frame-sync draft toggles / R2 event-driven live probes / A1 cancellable async / A2 application-scoped non-cancellable atomic commits), zero-flicker refresh state machines with OEM SAF process-death survival, 5-layer downward-only decoupling (zero `zygisk-module/` imports, headless core protocol), and runtime UI stability guards.
