# Manager Status Protocol & Allowlisted Root Bridge Contract

This contract decouples any future Manager APK UI (e.g., Jetpack Compose / Material 3) from native loader internals.

## 1. Three-Layer Separated Status Model

The Manager UI MUST NEVER conflate Boot Guard CLI state, installed module variant, and live `system_server` PMS filtering into a single boolean, and MUST NEVER hardcode `true` or swallow exceptions.

| Layer | Source | Exact Meaning | Failure Semantics |
| :--- | :--- | :--- | :--- |
| **Layer 1: Boot Guard** | `/system/bin/su -c "/data/adb/intent-tools-boot-guard/bin/status --protocol 1"` | Boot-loop protection state (`STABLE`, `PENDING_OBSERVATION`, `SAFE_LATCHED`, `UNREACHABLE`, `PROTOCOL_ERROR`). Note: `hook_active=false` is scoped strictly to the CLI executable, NOT system-wide PMS! | `SAFE_LATCHED` or `PROTOCOL_ERROR` MUST block all `/data/system/ifw` writes. |
| **Layer 2: Module Variant** | Root probe of `/data/adb/modules/intent_startup_observer` & `/data/adb/modules/intent_guard_disabled_scenario_test` (checking absence of `disable` and `remove`) | `PRODUCTION_GUARD_ENFORCED`, `GUARD_DISABLED_TEST_ONLY_BYPASS` (must display explicit `bypassWarning=true`), `NONE_INSTALLED`, or `CONFLICTING` (both enabled simultaneously -> block writes). | `CONFLICTING` or probe error blocks writes. |
| **Layer 3: Live PMS Handshake** | Unprivileged `PackageManager.queryIntentActivities(Intent(ACTION_PROCESS_TEXT).setType("text/tigerinthewall"), 0)` | The Manager APK declares a dummy activity matching `ACTION_PROCESS_TEXT` + `text/tigerinthewall`. When the native PMS Binder interceptor is live, it filters this handshake to `[]` (`ACTIVE_HANDSHAKE_VERIFIED`); if returned non-empty, native filtering is `INACTIVE_NOT_FILTERED`. | Exception -> `PROBE_ERROR_EXCEPTION` (never treated as active). |

## 2. Write Gate Preconditions (`verifyWriteGate`)

Before any mutation to `/data/system/ifw/`:
1. Execute `/system/bin/su -c id` -> require `exit=0`, `stderr=""`, `stdout` matching `uid=0(root)`.
2. Probe Layer 1, Layer 2, Layer 3 and append hash-chained JSONL audit entry to `<filesDir>/root-diagnostic-<runid>.jsonl`.
3. Deny write if `GuardLayer == SAFE_LATCHED`, `ModuleVariant == CONFLICTING`, or `GuardLayer == PROTOCOL_ERROR`.

## 3. Strict Root Command Allowlist

The Manager MUST NOT execute arbitrary shell strings passed from UI/business layers. Allowed operations only:
- Read-only `module.prop` inspection for known module IDs (honoring `disable`/`remove` flags).
- Atomic IFW XML placement (`cache -> /data/system/ifw/<allowed_name>.tmp -> mv`, `chown 1000:1000`, `chmod 644`, `restorecon`) and removal of allowlisted `TigerInTheWall_Intent_*.xml` / `RnIntentClean*.xml` filenames only.
- Fixed Boot Guard status query (`status --protocol 1`).
