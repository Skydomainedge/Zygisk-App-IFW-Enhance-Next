# Frontend Architecture & Lifecycle Management Contract

This normative contract defines the mandatory architecture, concurrency boundaries, lifecycle guarantees, strict decoupling rules, safety UX invariants, and UI runtime stability budgets for the **IFW Enhance Next Manager App** (`manager-app/`, targeting **Android 12L–16 / SDK 32–36**, Kotlin + Jetpack Compose + Material 3 Expressive).

> **Boundary on Visual Styling**: Visual craft—including color schemes, Monet dynamic theming, shape/corner radii, spacing grids, typography scales, surface hierarchy, and M3E motion physics—is **owned by the dedicated external M3E (Material 3 Expressive) template repository**. This contract intentionally avoids prescribing visual style tokens and instead freezes the **behavioral, concurrency, lifecycle, decoupling, and stability boundaries** that guarantee smooth, flicker-free, fail-closed UI execution on top of that M3E foundation.

Machine-readable budgets, timeouts, state enums, and forbidden import boundaries are frozen in [`contracts/frontend-lifecycle-spec.json`](./frontend-lifecycle-spec.json).

---

## 1. Execution & Concurrency Boundary Matrix (Real-Time vs Asynchronous)

Root system managers fail when UI interaction responsiveness, live system-truth verification, and blocking privileged I/O share the same thread or lifecycle. All frontend work MUST be assigned to exactly one of the four tiers below.

| Tier | Execution Context | Latency / Timeout Budget | What Belongs Here | Hard Prohibitions |
| :--- | :--- | :--- | :--- | :--- |
| **R1 · Frame-Sync Real-Time** | `Main.immediate` | `< 4 ms` per event (`8.33 ms` @ 120 Hz / `16.67 ms` @ 60 Hz frame budget) | Touch/motion dispatch, text cursor echo, **in-memory draft rule toggles (`PendingRuleDiff`)**, single-flight submit lock, local filter chip toggle | **Zero** disk I/O, zero `SharedPreferences.commit()`, zero `ProcessBuilder` / `su`, zero bulk `PackageManager` queries, zero `Drawable`→`Bitmap` decoding, zero `StrictBackup` parsing |
| **R2 · Event-Driven Reactive Live** | `Dispatchers.IO` / `Default`, collected only while `STARTED` | Layer 3 PMS handshake `≤ 1.5 s`; Layer 1/2 Root probe `≤ 4 s`; coalesce window `500 ms` | Three-layer status observation (Guard / Module / PMS), foreground-only `ACTION_PACKAGE_*` incremental refresh (`500 ms` debounce), `derivedStateOf` / `Flow.combine` pending Diff counter | **No background polling loops** (`background_polling_allowed: false`); **never cache** `verifyWriteGate` (`write_gate_cache_ttl_ms = 0`); never collapse 3 status layers into 1 boolean |
| **A1 · Cancellable Async** | `Dispatchers.IO` / `Default` (`viewModelScope`, structured concurrency) | App/Intent scan `≤ 15 s`; SAF decode `≤ 10 s`; audit page `≤ 5 s` | 5-category Intent component scan (`SEND`, `SEND_MULTIPLE`, `VIEW`, `PROCESS_TEXT`, `BROWSABLE`), LRU bounded icon decoding (`limitedParallelism(4)`), `140 ms` debounced `collectLatest` search/filter over 437–20,000 rules, SAF `InputStream` read + `StrictBackup.decode()` preview, paginated JSONL audit reader | Never mutate `/data/system/ifw/` during preview; never rely on OEM-specific SAF file paths (`_DATA`); never drop uninstalled app rules during scans or restore |
| **A2 · Atomic Serialized Transaction** | Application-scoped `AppTransactionScope` + single `Mutex` | Single `su` cmd `≤ 5 s`; full 5+1 XML transaction `≤ 15 s` | `applyAllIfw`, `removeIfw`, `toggleDirectShare`, `restoreAndApply`, `operatorResetGuard` | **Never bind write commits to a Composable or Activity scope**; never cancel Phase 2 mid-write on screen rotation, back press, or backgrounding |

### 1.1 Exact Freshness Rules for "Real-Time" System State (Tier R2)
1. **Layer 3 (Unprivileged PMS Handshake `ACTION_PROCESS_TEXT` + `text/tigerinthewall`)**:
   - Requires no root; MUST refresh asynchronously on cold start (`STARTED`), resume after background, post-apply verification, and manual refresh.
2. **Layer 1 (Boot Guard `status --protocol 1`) & Layer 2 (Module Variant + `/data/system/ifw/*.xml` Count)**:
   - Invokes `/system/bin/su`; MUST NEVER run on a blind timer loop (avoids root manager toast/log spam and battery drain).
   - MUST refresh on: (a) cold start, (b) foreground resume when elapsed time `> 15 s` or `/proc/sys/kernel/random/boot_id` changed, (c) explicit user refresh, and (d) **mandatory zero-cache pre-check before EVERY write transaction** + **immediate post-check after commit**.
3. **Draft-First Rule Editing (Why Toggles Are R1, Not Immediate `su` Writes)**:
   - Toggling a rule switch updates `PendingRuleDiff` in memory within 1 frame (`R1`), allowing M3E switch animations to run uninterrupted at 120 Hz while surfacing a pending-apply affordance.
   - Only explicit user confirmation triggers the `A2` atomic XML commit, keeping `/data/system/ifw/` atomic and avoiding `IntentFirewall` `FileObserver` churn.

### 1.2 Two-Phase Atomic Write Protocol (Tier A2)
- **Phase 1 (Cancellable Preflight)**: Acquire transaction `Mutex` → run live zero-cache `verifyWriteGate` (Root `id`, Guard v1 non-`SAFE`, Module non-`CONFLICTING`, pairing protocol match) → compute lexicographically sorted IFW XML per [`contracts/ifw-xml-contract.md`](./ifw-xml-contract.md) → stage UTF-8 LF files into private cache with `fsync()`. Cancellation here leaves zero system side effects.
- **Phase 2 (`withContext(NonCancellable)` Atomic Commit)**: Execute `cp -> .tmp -> mv -f -> chown 1000:1000 -> chmod 644 -> restorecon`, append hash-chained audit record, re-verify Layer 3 PMS + XML count, clear committed diff, and emit terminal `ApplyState` to the surviving `StateFlow`.

---

## 2. Frontend Lifecycle Management Contract

### 2.1 Scope Ownership Matrix

| Scope | Owner | Survives Config Change? | Survives Background? | Survives Process Death? | Owned Responsibilities |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **Process / App Scope** | `Application` graph | Yes | Yes | Rebuilt cleanly | `AppTransactionCoordinator` (serialized `Mutex` + `StateFlow<ApplyState>`), `CoreBridgeAdapter`, `RuleStore`, `InstalledAppsCache` (responds to `onTrimMemory`) |
| **Screen / Feature Scope** | `ViewModel` + `SavedStateHandle` | Yes | Yes | Restored via `SavedStateHandle` + private draft file | UDF `StateFlow<ScreenUiState>`, bounded `Channel<UiEffect>(BUFFERED)`, `A1` cancellable jobs, pending draft persistence |
| **Active UI Scope** | `Lifecycle.State.STARTED` | Re-subscribed | **Paused** | N/A | `collectAsStateWithLifecycle()`, foreground `ACTION_PACKAGE_*` `BroadcastReceiver`, active UI collectors |
| **Composition Scope** | Composable (`remember`) | Only via `rememberSaveable` | No | Only via `rememberSaveable` | Transient scroll/focus/expanded states, `PredictiveBackHandler` bindings; **zero business I/O** |

### 2.2 Mandatory Lifecycle Invariants
1. **Unidirectional Data Flow (UDF) & One-Shot Effects**:
   - Every screen exposes a single `@Immutable` `StateFlow<UiState>` and accepts explicit `UiIntent` actions.
   - Transient effects (Snackbars, SAF picker launches, navigation) MUST flow through `Channel<UiEffect>(Channel.BUFFERED)` consumed with `repeatOnLifecycle(STARTED)`—never stored as persistent booleans in `UiState` (prevents duplicate dialogs after rotation) and never sent via `MutableSharedFlow(replay = 0)` (prevents dropped events during transitions).
2. **Process Death Survival (OEM SAF Resilience)**:
   - On aggressive OEM ROMs (ColorOS, HyperOS, OriginOS), opening the system SAF file picker frequently kills the backgrounded Manager process before returning the `Uri`.
   - Navigation arguments, active category tab, search query, filter chips, and uncommitted rule drafts MUST survive process death via `SavedStateHandle` + atomic private draft persistence; SAF `ActivityResultContracts` callbacks MUST cleanly re-attach to the restored ViewModel.
3. **Zero-Flicker Refresh State Machine**:
   - `DiagnosticState` (`Initial` → `Probing(previousSnapshot?)` → `Verified` | `Degraded` | `Error`) MUST preserve `previousSnapshot` while probing so refreshing never wipes cards back to blank placeholders.
4. **Android 16 Predictive Back & Interrupt Guard**:
   - When `hasPendingDiff == true`, register `PredictiveBackHandler` to prompt before discarding uncommitted rule changes.
   - During `ApplyState.ApplyingAtomic` (Phase 2), intercept back gestures until the atomic commit completes or hits its bounded timeout.
5. **Memory Pressure Hygiene**:
   - `InstalledAppsCache` MUST register `ComponentCallbacks2.onTrimMemory` and evict decoded app icons under `TRIM_MEMORY_UI_HIDDEN` / `TRIM_MEMORY_RUNNING_LOW`, keeping metadata and rule maps intact.

---

## 3. Strict Decoupling Boundaries (Pluggable M3E Design System)

The `manager-app/` workspace MUST maintain a strict 5-layer downward-only dependency graph so the external M3E template repository plugs in cleanly without coupling to native, root, or protocol internals:

```text
1. :ui-design-system-m3e (Owned by external M3E template repo: theme, shapes, typography, motion, components)
        │  zero domain/root/IFW knowledge
        ▼
2. :feature-*            (Compose screens + ViewModels; maps Domain semantic roles -> M3E components)
        │  depends ONLY on immutable Domain models + Port interfaces
        ▼
3. :domain               (Pure Kotlin/JVM: UseCases, StateMachines, RuleDiffEngine, SortedXmlSerializer)
        │  ZERO android.view / androidx.compose / su / ProcessBuilder imports (100% JVM unit testable)
        ▼
4. :core-adapter         (Adapts manager-app/core-protocol & backup-migration behind headless Ports)
        │  implements StatusProbePort, IfwDeployPort, BackupPort, AuditLogPort, PairingContractPort
        ▼
5. contracts/            (Frozen cross-domain contracts: release-train.json, guard-protocol-v1, manager-status, ifw-xml)
        ✕  HARD WALL: ZERO source/Gradle/class imports from zygisk-module/
```

### Mandatory Decoupling Clauses
1. **External M3E Ownership**: `:ui-design-system-m3e` MUST NOT contain Boot Guard, IFW, Zygisk, or Root concepts; `:feature-*` binds the five semantic status roles (`ActiveVerified`, `PendingObservation`, `BypassWarning`, `SafeLatchedDanger`, `ErrorFailClosed`) onto M3E tokens and components.
2. **Headless Core Protocol (Decoupling Legacy `Safety.java` UI Calls)**:
   - Legacy `Safety.java` invoked `Toast` and `AlertDialog` directly for smali compatibility. In the v1.0 clean-room app, `:core-adapter` MUST expose **strictly headless** structured returns (`Result<T, DomainError>`, `ActivationReport`, `AuditRecord`); **all** UI feedback belongs exclusively to `:feature-*` using M3E components.
3. **3-Layer Status Integrity**: Per [`contracts/manager-status-contract.md`](./manager-status-contract.md), UI MUST keep Boot Guard (Layer 1), Module Variant (Layer 2), and Live PMS Handshake (Layer 3) strictly separate and MUST NEVER misreport Guard CLI `hook_active=false` as "module inactive".
4. **Draft Store vs Live IFW Separation**: Local selected rules (DataStore/SQLite) and `/data/system/ifw/*.xml` MUST remain distinct models reconciled via deterministic sorted Diff (`RuleDiffEngine`), never relying on unordered hash-table iteration.
5. **SAF Transport vs `StrictBackup` Validation**: SAF handles ONLY `Uri` and streams; all schema, UTF-8, depth, size (`8 MiB`), entry cap (`20,000`), deduplication, and component regex checks MUST delegate to pure JVM `StrictBackup`.
6. **Module ↔ App Version-Train Pairing Guard**:
   - Inject `contracts/release-train.json` metadata (`version_label`, `version_code`, `guard_protocol_version`, `module_id`) into the App at build time.
   - During Layer 2 probe, inspect installed module `module.prop` / `pairing.json`:
     - `guard_protocol_version` mismatch → **block writes** (`BLOCK_WRITES_WITH_GUIDED_UPDATE`) and direct user to download a paired release from the same GitHub Release entry.
     - Same protocol version but different release train/version → display a **non-blocking pairing notice** (`NON_BLOCKING_PAIRING_BANNER`).

---

## 4. UI Stability, Safety UX, Accessibility & Automated CI Gates

While visual appearance is governed by the M3E template repository, the following **behavioral and runtime stability invariants** are mandatory regardless of theme or component styling:

1. **Zero-Jank Compose & Layout Stability**:
   - Cold-start TTID `≤ 500 ms` (render shell/cached state immediately; never block first frame on `su`).
   - All `UiState` classes MUST be `@Immutable` with `ImmutableList`; every `LazyColumn`/`LazyGrid` over 437–20,000 rules MUST declare stable `key` and `contentType` and enable Compose Strong Skipping Mode so M3E transitions never drop frames.
   - Preserve layout geometry across async refreshes (`zero_layout_shift_on_refresh: true`) and respect `ANIMATOR_DURATION_SCALE == 0` / reduced-motion flags so animations never block state completion.
2. **Deliberate Friction on Destructive / High-Risk Actions**:
   - `guard reset --protocol 1 --confirm-operator`: MUST display the failing `boot_id` and runtime evidence context before operator confirmation, followed by reboot convergence guidance.
   - Full IFW wipe or 437+ backup restore: MUST present a **Diff Impact Preview** (added/removed/archived uninstalled counts + preference changes) before committing, with an optional pre-overwrite backup step.
3. **Honest Fail-Closed Error Presentation**:
   - Every failure maps to a typed `DomainError` with actionable remediation (Root denied, Guard `SAFE_LATCHED`, conflicting module variant, malformed backup JSON, protocol version mismatch). Never swallow exceptions or fake active status.
4. **Accessibility, Scaling & Edge-to-Edge Hygiene**:
   - Never encode safety status by color alone (`color_only_status_encoding_allowed: false`): always pair with distinct icon, clear text label, and TalkBack `contentDescription`.
   - Mandatory edge-to-edge inset handling (`statusBars`, `navigationBars`, `ime`, `displayCutout`) and verified legibility at `360 dp` width + `2.0x` system font scale with 1:1 `values/` (EN) & `values-zh-rCN/` (ZH) strings.
5. **Privacy-by-Default Diagnostics**:
   - Copy/share diagnostics MUST auto-redact personal paths, serial numbers, and full user package inventories; raw 437+ rule lists are exported ONLY via explicit user-triggered Backup.
6. **Mandatory CI Quality Gates (Enforced in `app-ci.yml` Once M3E UI Lands)**:
   - **Pure JVM tests**: ViewModel state machines, `RuleDiffEngine`, deterministic XML serializer, process-death `SavedStateHandle` restoration, `StrictBackup` fixtures.
   - **Static Forbidden-Import Check**: Verify zero `ui_forbidden_imports` in UI/ViewModel packages and zero Compose/`AlertDialog`/`Toast` imports in `:domain` / `:core-adapter`.
   - **Compose Stability & Regression Gate**: Verify `@Immutable` skippability metrics, 3-layer status & `SAFE_LATCHED` write-disablement UI tests, and `2.0x` font-scale layout integrity.
   - **Release Optimization**: Ship Baseline Profile + R8 + 16 KB `zipalign` + `apksigner` verification via `.github/workflows/app-build.yml`.
