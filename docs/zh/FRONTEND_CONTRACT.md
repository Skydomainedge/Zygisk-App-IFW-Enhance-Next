# 前端架构契约与生命周期管理手册

**简体中文** · [English](../en/FRONTEND_CONTRACT.md) · [返回首页](../../README.md)

本手册面向 **IFW Enhance Next 管理客户端（`manager-app/`，目标 Android 12L–16 / SDK 32–36，Kotlin + Jetpack Compose + Material 3 Expressive）**，阐明规范性契约 [`contracts/frontend-architecture-contract.md`](../../contracts/frontend-architecture-contract.md) 与机器可读预算 [`contracts/frontend-lifecycle-spec.json`](../../contracts/frontend-lifecycle-spec.json) 的核心工程约束。

> **视觉规范边界说明**：本仓库**不重复制定**颜色色板、Monet 取色、圆角/间距网格、字号层级或 M3E 动效曲线等具体视觉样式契约——这些视觉质感由外部专门的 **M3E（Material 3 Expressive）模板仓库** 统一提供参考与承载。本契约专注于**实时与异步并发边界、生命周期治理、五层解耦、高危安全交互与 UI 运行稳定性**，确保 M3E 视觉层合入后长期稳定、零掉帧、零状态失真。

---

## 1. 四级并发边界：哪些必须实时，哪些必须异步？

Root / Zygisk 管理客户端最常见的稳定性崩坏源于混淆「交互实时反馈」「系统真实状态感知」与「阻塞型特权 I/O」。前端全部工作必须严格落入以下四级执行模型：

| 分级 | 执行上下文 | 预算 / 超时 | 必须落入本级的事项 | 严格禁止事项 |
| --- | --- | --- | --- | --- |
| **R1 · 帧级同步实时** | `Main.immediate` | 单事件 `< 4 ms`（120Hz `8.33 ms` / 60Hz `16.67 ms` 帧预算） | 触摸与动效派发、搜索框光标回显、**内存内草稿规则勾选（`PendingRuleDiff`）**、防双击单飞锁（Single-Flight）、本地筛选标签切换 | **零**磁盘 I/O、零 `SharedPreferences.commit()`、零 `su`/`ProcessBuilder`、零全量 `PackageManager` 扫描、零图标位图解码、零 `StrictBackup` 解析 |
| **R2 · 事件驱动准实时** | `IO` / `Default`，仅在 `Lifecycle.State.STARTED` 期间收集 | Layer 3 PMS 握手 `≤ 1.5 s`；Layer 1/2 Root 探测 `≤ 4 s`；合并防抖 `500 ms` | 三层运行状态看板（Boot Guard / Module Variant / Live PMS Handshake）、前台 `ACTION_PACKAGE_*` 增量应用变更感知（`500 ms` 防抖）、`derivedStateOf` 实时草稿 Diff 汇总 | **严禁后台定时轮询 `su`**（防刷爆 Root 日志与耗电）；**严禁缓存写门禁 `verifyWriteGate`（TTL 恒为 `0`）**；严禁将三层状态压扁成单一布尔值 |
| **A1 · 可取消异步任务** | `viewModelScope`（`IO` / `Default` 结构化并发） | 全量应用扫描 `≤ 15 s`；SAF 备份解析 `≤ 10 s`；审计分页 `≤ 5 s` | 5 大 Intent 分类扫描（`SEND` / `SEND_MULTIPLE` / `VIEW` / `PROCESS_TEXT` / `BROWSABLE`）、有界并发 LRU 图标解码（`limitedParallelism(4)`）、`140 ms` 去抖 + `collectLatest` 的 437–20,000 条规则检索、SAF 流读取与 `StrictBackup.decode()` 预览、审计 JSONL 分页读取 | 预览阶段严禁改写 `/data/system/ifw/`；严禁依赖 ColorOS/MIUI 等 OEM 私有文件路径；严禁静默丢弃已卸载应用的历史规则 |
| **A2 · 不可中断原子事务** | **应用级** `AppTransactionScope` + 单一串行 `Mutex` | 单条 `su` `≤ 5 s`；完整 5+1 XML 事务 `≤ 15 s` | `applyAllIfw`、`removeIfw`、`toggleDirectShare`、`restoreAndApply`、`operatorResetGuard` | **严禁将写盘事务绑定到 Composable 或短命 Activity 生命周期**；Phase 2 提交中严禁因旋转屏幕、切后台或返回手势中途取消导致规则撕裂 |

### 为什么「勾选规则」属于 R1，而「写入 IFW」属于 A2？
- 用户点按开关时，立即在内存内更新 `PendingRuleDiff`（`R1`），让 M3E 交互动效在 120Hz 帧预算内顺畅完成，同时更新待应用 Diff 汇总；
- 点击确认应用后进入 **两阶段 A2 原子事务**：
  1. **Phase 1（可安全取消的预检）**：抢占串行 `Mutex` → 零缓存实时执行 `verifyWriteGate`（Root `id` + Boot Guard 非 `SAFE` + 模块无冲突 + 协议版本配对检查）→ 按组件名词典序生成确定性 XML 并 `fsync()` 至私有缓存目录；
  2. **Phase 2（`NonCancellable` 原子提交）**：执行 `cp -> .tmp -> mv -f -> chown 1000:1000 -> chmod 644 -> restorecon`、追加哈希链审计日志、立即复检 Layer 3 PMS 握手与规则文件数，再通过持久 `StateFlow` 将终态回传给（可能已重建的）UI。

---

## 2. 前端生命周期管理与状态机

```mermaid
flowchart TB
    subgraph APP["Application 进程级单例 (跨旋转/跨页面/抗中途取消)"]
        COORD["AppTransactionCoordinator\n串行 Mutex + StateFlow(ApplyState)"]
        ADAPT["CoreBridgeAdapter\n无头封装 Protocol / RootClient / StrictBackup"]
        CACHE["InstalledAppsCache + LRU 图标池\n监听 onTrimMemory 优雅降载"]
    end

    subgraph VM["ViewModel + SavedStateHandle (抗配置变更与进程被杀恢复)"]
        STATE["不可变 StateFlow(ScreenUiState)\n保留 previousSnapshot 防刷新闪烁"]
        EFFECT["有界 Channel(UiEffect)\n一次性 Snackbar / SAF 唤起 / 导航"]
        DRAFT["未应用规则草稿持久化\n防 OEM SAF 选择器杀后台丢编辑"]
    end

    subgraph UI["Compose UI + 外部 M3E 视觉层 (collectAsStateWithLifecycle · STARTED)"]
        SCREEN["M3E 屏幕 + PredictiveBackHandler\n零业务 I/O · 仅上抛显式 UiIntent"]
        BR["前台动态 Package BroadcastReceiver\nON_START 注册 · ON_STOP 注销"]
    end

    SCREEN --> |"UiIntent"| VM
    VM --> |"Immutable UiState + UiEffect"| SCREEN
    VM --> |"A1 可取消异步"| CACHE
    VM --> |"A2 原子写事务"| COORD
    COORD --> ADAPT
    BR -. "500ms 防抖增量刷新" .-> VM
```

### 关键生命周期守护条款
1. **无闪烁刷新状态机**：诊断状态流转 `Initial → Probing(previousSnapshot?) → Verified | Degraded | Error`；二次刷新时**保留旧快照**，杜绝全屏清空回退占位造成跳动。
2. **抗 OEM 激进杀后台（SAF 进程重建恢复）**：在 ColorOS / HyperOS 等 ROM 打开系统文件选择器期间，管理端进程常被后台回收；导航参数、当前分类 Tab、检索词与未提交规则草稿必须经由 `SavedStateHandle` + 私有原子草稿文件完整恢复，并无缝承接 SAF 返回的 `Uri`。
3. **单次副作用严禁复用持久态**：Snackbar、SAF 唤起与跳转统一通过 `Channel<UiEffect>(BUFFERED)` 在 `repeatOnLifecycle(STARTED)` 中消费，杜绝旋转屏幕重复弹窗，也不因 `SharedFlow(replay=0)` 丢失瞬时事件。
4. **Android 16 预测返回手势（`PredictiveBackHandler`）**：存在未保存草稿时拦截返回提醒用户确认；处于 `ApplyingAtomic`（Phase 2）时禁止中途打断。

---

## 3. 五层严格解耦边界（外部 M3E 仓库零痛接入）

```mermaid
flowchart TD
    L1["1. :ui-design-system-m3e (由外部 M3E 模板仓库承载)\n色彩 · 形状 · 字体 · 动效 · 纯展示组件 (零 Boot Guard / IFW / Root 语义)"]
    L2["2. :feature-*\nCompose 页面 + ViewModel\n(仅将领域语义角色映射至 M3E 组件)"]
    L3["3. :domain (纯 Kotlin/JVM)\nUseCases · 状态机 · RuleDiffEngine · 确定性 XML 排序\n(零 Android View / Compose / su 依赖 · 100% 宿主机单测)"]
    L4["4. :core-adapter\n无头封装 manager-app/core-protocol 与 backup-migration\n(彻底剥离旧 Safety.java 中的 Toast / AlertDialog)"]
    L5["5. contracts/ 冻结契约\nrelease-train.json · guard-protocol-v1 · manager-status · ifw-xml"]
    WALL["X 硬隔离边界：严禁任何对 zygisk-module/ 的源码、类或 Gradle 依赖"]

    L1 --> L2 --> L3 --> L4 --> L5 -.-> WALL
```

- **视觉归 M3E，语义归领域**：领域与契约层仅输出 5 种语义状态角色（`ActiveVerified`、`PendingObservation`、`BypassWarning`、`SafeLatchedDanger`、`ErrorFailClosed`），具体视觉表现完全交由外部 M3E 仓库决定；业务页面与 ViewModel 严禁直接导入 `RootClient`、`ProcessBuilder`、`Safety`、`IfwRulesBridge` 或 `Toast`。
- **核心层彻底无头化（Headless）**：旧版 `Safety.java` 为兼容历史 smali 注入而内置的 `Toast` / `AlertDialog` 在 `v1.0` 新架构中完全退场，统一返回结构化 `Result<T, DomainError>`。
- **三层状态永不混同**：严格遵守 [`contracts/manager-status-contract.md`](../../contracts/manager-status-contract.md)，独立渲染 Layer 1（Boot Guard）、Layer 2（模块变体）、Layer 3（实时 PMS 握手），绝不把 Guard CLI 的 `hook_active=false` 误判为全局拦截失效。

---

## 4. 除异步/实时/解耦外，保障 UI 稳定性与安全的 5 项硬不变量

1. **Compose 零掉帧与零布局抖动**：全量 `@Immutable` UiState + `ImmutableList` + Strong Skipping Mode；437–20,000 条规则列表强制稳定 `key` 与 `contentType`；冷启动 TTID 目标 `≤ 500 ms`（首帧绝不阻塞等待 `su`）；刷新期不改变卡片几何占位并尊重 `ANIMATOR_DURATION_SCALE == 0` 减弱动态效果设置。
2. **高危操作刻意摩擦（Safety UX）**：解除 `READ_ONLY_SAFE` 熔断（`guard reset --protocol 1 --confirm-operator`）、清空全部 IFW、覆盖还原 437+ 备份均强制先展示 **Diff 影响摘要 + 二次确认**（支持覆盖前一键备份），绝不静默覆盖或伪造成功状态。
3. **无障碍、缩放与 Edge-to-Edge 健壮性**：严禁仅靠颜色区分安全状态（必须搭配图标、清晰文案与 TalkBack 语义描述）；全量适配系统栏/键盘/挖孔 Edge-to-Edge Insets，通过 `360 dp` 窄屏与 `2.0×` 字体缩放挤压测试，保持中英字符串 1:1 完整。
4. **模块 ↔ 客户端版本列车配对自检**：运行期对照编译注入的 [`contracts/release-train.json`](../../contracts/release-train.json) 与已刷入模块的 `module.prop` / `pairing.json`——协议主版本失配时**阻断写入**并引导至同一 Release 栏目同步升级；协议兼容但版本列车不同时显示非阻断提示横幅。
5. **隐私默认脱敏与 CI 自动化门禁**：复制/分享诊断信息默认自动脱敏设备序列号与完整个人规则清单；M3E UI 工程合入后，`app-ci.yml` 强制运行纯 JVM 状态机单测、静态禁止导入架构检查、Compose Skippability 报告、Baseline Profile 与无障碍回归测试。
