# Frontend Architecture Contract & Lifecycle Management Guide

[简体中文](../zh/FRONTEND_CONTRACT.md) · **English** · [Back to Home](../../README_EN.md)

This guide explains the engineering decisions behind the normative [`contracts/frontend-architecture-contract.md`](../../contracts/frontend-architecture-contract.md) and machine-readable [`contracts/frontend-lifecycle-spec.json`](../../contracts/frontend-lifecycle-spec.json) for the **IFW Enhance Next Manager App** (`manager-app/`, targeting **Android 12L–16 / SDK 32–36**, Kotlin + Jetpack Compose + Material 3), guaranteeing both **high visual craft** and **system-grade UI stability** once the external UI modernization template lands.

---

## 1. Four-Tier Concurrency Boundary: Real-Time vs Asynchronous

Root/Zygisk manager apps degrade when UI interaction latency, live system-truth probing, and blocking privileged I/O are conflated. Every frontend workload MUST map to exactly one of four tiers:

| Tier | Execution Context | Budget / Timeout | Mandatory Scope | Hard Prohibitions |
| --- | --- | --- | --- | --- |
| **R1 · Frame-Sync Real-Time** | `Main.immediate` | `< 4 ms` per event (`8.33 ms` @ 120 Hz / `16.67 ms` @ 60 Hz frame budget) | Touch ripples & spring physics, search text cursor echo, **in-memory draft rule toggles (`PendingRuleDiff`)**, single-flight submit lock, local filter chip toggles | **Zero** disk I/O, zero `SharedPreferences.commit()`, zero `su`/`ProcessBuilder`, zero bulk `PackageManager` scans, zero icon bitmap decode, zero `StrictBackup` parsing |
| **R2 · Event-Driven Reactive Live** | `IO` / `Default`, collected only while `Lifecycle.State.STARTED` | Layer 3 PMS handshake `≤ 1.5 s`; Layer 1/2 Root probe `≤ 4 s`; `500 ms` coalesce window | 3-layer live status dashboard (Boot Guard / Module Variant / Live PMS Handshake), foreground-only `ACTION_PACKAGE_*` incremental updates (`500 ms` debounce), `derivedStateOf` live pending Diff counter | **No background `su` polling loops** (prevents root log spam & battery drain); **never cache `verifyWriteGate` (TTL = `0`)**; never collapse 3 status layers into 1 boolean |
| **A1 · Cancellable Async** | `viewModelScope` (`IO` / `Default` structured concurrency) | Full app scan `≤ 15 s`; SAF decode `≤ 10 s`; audit page `≤ 5 s` | 5-category Intent component scan (`SEND`, `SEND_MULTIPLE`, `VIEW`, `PROCESS_TEXT`, `BROWSABLE`), bounded LRU icon decoding (`limitedParallelism(4)`), `140 ms` debounced `collectLatest` search across 437–20,000 rules, SAF stream read + `StrictBackup.decode()` preview, paginated JSONL audit logs | Never mutate `/data/system/ifw/` during preview; never rely on OEM-specific SAF file paths; never drop uninstalled app rules during scans or restore |
| **A2 · Atomic Serialized Transaction** | **Application-scoped** `AppTransactionScope` + single `Mutex` | Single `su` cmd `≤ 5 s`; full 5+1 XML commit `≤ 15 s` | `applyAllIfw`, `removeIfw`, `toggleDirectShare`, `restoreAndApply`, `operatorResetGuard` | **Never bind write commits to a Composable or Activity scope**; never cancel Phase 2 mid-write on rotation, backgrounding, or back press |

### Why Rule Toggles Are R1 While IFW Writes Are A2
- Toggling a switch mutates `PendingRuleDiff` in memory within 1 frame (`R1`), smoothly revealing a floating "Apply Changes (N)" bar with Diff preview.
- Explicit user confirmation starts a **Two-Phase A2 Atomic Transaction**:
  1. **Phase 1 (Cancellable Preflight)**: Acquire serialized `Mutex` → run live zero-cache `verifyWriteGate` (Root `id`, Guard non-`SAFE`, Module non-`CONFLICTING`, pairing protocol check) → emit lexicographically sorted deterministic XML and `fsync()` into private cache;
  2. **Phase 2 (`NonCancellable` Atomic Commit)**: Execute `cp -> .tmp -> mv -f -> chown 1000:1000 -> chmod 644 -> restorecon`, append hash-chained audit record, immediately re-verify Layer 3 PMS + rule file counts, and publish terminal state to the persistent `StateFlow`.

---

## 2. Frontend Lifecycle Management & State Machines

```mermaid
flowchart TB
    subgraph APP["Application Process Singletons (Survive Rotation / Navigation / Mid-Commit)"]
        COORD["AppTransactionCoordinator\nSerialized Mutex + StateFlow(ApplyState)"]
        ADAPT["CoreBridgeAdapter\nHeadless wrapper over Protocol / RootClient / StrictBackup"]
        CACHE["InstalledAppsCache + LRU Icon Pool\nonTrimMemory eviction on memory pressure"]
    end

    subgraph VM["ViewModel + SavedStateHandle (Survive Config Change & Process Death)"]
        STATE["Immutable StateFlow(ScreenUiState)\nRetains previousSnapshot to prevent refresh flicker"]
        EFFECT["Buffered Channel(UiEffect)\nOne-shot Snackbar / SAF picker / Navigation"]
        DRAFT["Persistent Pending Rule Draft\nSurvives OEM SAF background kills"]
    end

    subgraph UI["Compose UI (collectAsStateWithLifecycle · STARTED)"]
        SCREEN["Material 3 Screens + PredictiveBackHandler\nZero business I/O · Emits explicit UiIntent"]
        BR["Foreground Package BroadcastReceiver\nRegistered ON_START · Unregistered ON_STOP"]
    end

    SCREEN --> |"UiIntent"| VM
    VM --> |"Immutable UiState + UiEffect"| SCREEN
    VM --> |"A1 Cancellable Async"| CACHE
    VM --> |"A2 Atomic Commit"| COORD
    COORD --> ADAPT
    BR -. "500ms debounced incremental refresh" .-> VM
```

### Key Lifecycle Safeguards
1. **Zero-Flicker Refresh State Machine**: `DiagnosticState` transitions `Initial → Probing(previousSnapshot?) → Verified | Degraded | Error`; refreshes retain `previousSnapshot` and show a subtle top progress indicator instead of collapsing cards into blank skeletons.
2. **OEM Process-Death Resilience (SAF Picker Survival)**: Aggressive OEM ROMs (ColorOS, HyperOS) frequently kill the backgrounded Manager process while the system SAF file picker is open. Navigation arguments, active tab, search query, and uncommitted drafts survive via `SavedStateHandle` + atomic private draft files and re-attach seamlessly when the SAF `Uri` returns.
3. **Strict One-Shot Effect Semantics**: Snackbars, SAF launches, and navigation events flow exclusively through `Channel<UiEffect>(BUFFERED)` collected via `repeatOnLifecycle(STARTED)`—preventing duplicate dialogs on rotation and dropped events during transitions.
4. **Android 16 Predictive Back (`PredictiveBackHandler`)**: Intercepts back gestures when `hasPendingDiff == true` ("Discard / Apply Now / Keep Editing" sheet) and blocks mid-commit interruption during `ApplyingAtomic` (Phase 2).

---

## 3. Five-Layer Strict Decoupling Architecture

```mermaid
flowchart TD
    L1["1. :ui-design-system\nMaterial 3 Theme · Monet Tokens · Motion · Pure UI Primitives\n(Zero Boot Guard / IFW / Root knowledge)"]
    L2["2. :feature-*\nCompose Screens + ViewModels\n(Maps Domain states to Design System semantic roles)"]
    L3["3. :domain (Pure Kotlin/JVM)\nUseCases · State Machines · RuleDiffEngine · Sorted XML\n(Zero Android View / Compose / su imports · 100% JVM tested)"]
    L4["4. :core-adapter\nHeadless adapter over manager-app/core-protocol & backup-migration\n(Replaces legacy Safety.java Toast / AlertDialog calls)"]
    L5["5. contracts/ Frozen Contracts\nrelease-train.json · guard-protocol-v1 · manager-status · ifw-xml"]
    WALL["X HARD WALL: Zero source, class, or Gradle imports from zygisk-module/"]

    L1 --> L2 --> L3 --> L4 --> L5 -.-> WALL
```

- **Pluggable UI Template**: `:ui-design-system` encapsulates pure visual craft with zero root/IFW semantics; feature screens depend solely on immutable Domain models and Port interfaces, banning imports of `RootClient`, `ProcessBuilder`, `Safety`, `IfwRulesBridge`, or `Toast`.
- **Headless Core Protocol**: Legacy `Safety.java` `Toast`/`AlertDialog` helpers (from the smali era) are replaced in `v1.0` by pure structured `Result<T, DomainError>` returns so Compose owns 100% of presentation, confirmation sheets, and haptics.
- **Uncompromised 3-Layer Status Model**: Follows [`contracts/manager-status-contract.md`](../../contracts/manager-status-contract.md) strictly, rendering Boot Guard (Layer 1), Module Variant (Layer 2), and Live PMS Handshake (Layer 3) separately without ever misinterpreting Guard CLI `hook_active=false` as inactive filtering.

---

## 4. Beyond Async/Realtime/Decoupling: Visual Craft & Stability Pillars

Five additional engineering pillars guarantee both high visual polish and long-term UI reliability:

1. **Visual Craft with Safety-Semantic Color Locking**:
   - Supports Android 12+ Dynamic Color (Monet) and light/dark adaptation **while locking safety-critical semantic colors** (`SAFE_LATCHED` red, `BYPASS_WARNING` amber, `ACTIVE_VERIFIED` green) to calibrated high-contrast palettes (`≥ 4.5:1` text / `≥ 3.0:1` icons) so bright wallpapers never dilute warnings.
   - Uses Material 3 tonal surface steps (`surfaceContainerLowest` → `Highest`) and a `4 dp` spacing grid; enforces tabular figures (`fontFeatureSettings = "tnum"`) for versions, Guard generations, SHA-256 digests, and rule counts to prevent layout jitter.
   - Calibrated spring physics (`120 ms` micro-feedback, `240 ms` state change, `280 ms` sheets/routes) paired with graded haptics and strict compliance with `ANIMATOR_DURATION_SCALE == 0` reduced-motion settings.
2. **Zero-Jank Compose & Zero Layout Shift (CLS = 0)**:
   - `@Immutable` UiStates + `ImmutableList` + Strong Skipping Mode; stable `key` and `contentType` for 437–20,000 rule rows;
   - Fixed `40 dp` icon slots and card geometry, cold-start TTID `≤ 500 ms` (renders shell/cached state immediately without blocking on `su`), Baseline Profile + R8 in release builds.
3. **Deliberate Friction & Fail-Closed Safety UX**:
   - Operator Guard reset (`guard reset --protocol 1 --confirm-operator`), full IFW wipe, and 437+ backup restores require a **Diff Impact Preview + Confirmation Sheet** with optional pre-overwrite backup;
   - Typed `DomainError` remediation cards instead of swallowed exceptions or fake green states.
4. **App ↔ Module Version-Train Pairing Guard**:
   - Compares build-injected [`contracts/release-train.json`](../../contracts/release-train.json) metadata against installed `module.prop` / `pairing.json`:
     - Protocol major mismatch → **blocks writes** with guided update instructions pointing to the synchronized GitHub Release;
     - Compatible protocol with different train version → **non-blocking pairing notice banner**, closing the loop with synchronized co-releases.
5. **Accessibility, 2.0× Font Scaling, Privacy Redaction & CI Gates**:
   - Never encode status by color alone (always icon + text + TalkBack `contentDescription`);
   - Verified at `360 dp` width and `2.0x` font scale; diagnostic copy/export auto-redacts serials and full personal rule inventories;
   - Once the UI template lands, `app-ci.yml` enforces pure JVM state-machine tests, static forbidden-import architecture checks, Compose skippability metrics, and UI accessibility regression tests.
