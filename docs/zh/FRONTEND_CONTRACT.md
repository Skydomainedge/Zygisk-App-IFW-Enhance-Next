# 前端设计约定契约与生命周期管理规范

**简体中文** · [English](../en/FRONTEND_CONTRACT.md) · [返回首页](../../README.md)

本手册面向 **IFW Enhance Next 管理客户端（`manager-app/`，目标 Android 12L–16 / SDK 32–36，Kotlin + Jetpack Compose + Material 3）**，阐明规范性契约 [`contracts/frontend-architecture-contract.md`](../../contracts/frontend-architecture-contract.md) 与机器可读预算配置 [`contracts/frontend-lifecycle-spec.json`](../../contracts/frontend-lifecycle-spec.json) 的核心工程决策，确保外部 UI 现代化模板合入后同时具备 **高视觉质感** 与 **系统级 UI 稳定性**。

---

## 1. 四级并发边界：哪些必须实时，哪些必须异步？

Root / Zygisk 管理客户端最常见的体验崩坏源于混淆「交互实时反馈」「系统真实状态感知」与「阻塞型特权 I/O」。前端全部工作必须严格落入以下四级执行模型：

| 分级 | 执行上下文 | 预算 / 超时 | 必须落入本级的事项 | 严格禁止事项 |
| --- | --- | --- | --- | --- |
| **R1 · 帧级同步实时** | `Main.immediate` | 单事件 `< 4 ms`（120Hz `8.33 ms` / 60Hz `16.67 ms` 帧预算） | 触摸涟漪与弹簧动效、搜索框输入回显、**内存内草稿规则勾选（`PendingRuleDiff`）**、防双击单飞锁（Single-Flight）、本地筛选标签切换 | **零**磁盘 I/O、零 `SharedPreferences.commit()`、零 `su`/`ProcessBuilder`、零全量 `PackageManager` 扫描、零图标位图解码、零 `StrictBackup` 解析 |
| **R2 · 事件驱动准实时** | `IO` / `Default`，仅在 `Lifecycle.State.STARTED` 期间收集 | Layer 3 PMS 握手 `≤ 1.5 s`；Layer 1/2 Root 探测 `≤ 4 s`；合并防抖 `500 ms` | 三层运行状态看板（Boot Guard / Module Variant / Live PMS Handshake）、前台 `ACTION_PACKAGE_*` 增量应用变更感知（`500 ms` 防抖）、`derivedStateOf` 实时草稿 Diff 汇总 | **严禁后台定时轮询 `su`**（防刷爆 Root 日志与耗电）；**严禁缓存写门禁 `verifyWriteGate`（TTL 恒为 `0`）**；严禁将三层状态压扁成单一布尔值 |
| **A1 · 可取消异步任务** | `viewModelScope`（`IO` / `Default` 结构化并发） | 全量应用扫描 `≤ 15 s`；SAF 备份解析 `≤ 10 s`；审计分页 `≤ 5 s` | 5 大 Intent 分类扫描（`SEND` / `SEND_MULTIPLE` / `VIEW` / `PROCESS_TEXT` / `BROWSABLE`）、有界并发 LRU 图标解码（`limitedParallelism(4)`）、`140 ms` 去抖 + `collectLatest` 的 437–20,000 条规则检索、SAF 流读取与 `StrictBackup.decode()` 预览、审计 JSONL 分页读取 | 预览阶段严禁改写 `/data/system/ifw/`；严禁依赖 ColorOS/MIUI 等 OEM 私有文件路径；严禁静默丢弃已卸载应用的历史规则 |
| **A2 · 不可中断原子事务** | **应用级** `AppTransactionScope` + 单一串行 `Mutex` | 单条 `su` `≤ 5 s`；完整 5+1 XML 事务 `≤ 15 s` | `applyAllIfw`、`removeIfw`、`toggleDirectShare`、`restoreAndApply`、`operatorResetGuard` | **严禁将写盘事务绑定到 Composable 或短命 Activity 生命周期**；Phase 2 提交中严禁因旋转屏幕、切后台或返回手势中途取消导致规则撕裂 |

### 为什么「勾选规则」属于 R1，而「写入 IFW」属于 A2？
- 用户点按开关时，立即在内存内更新 `PendingRuleDiff` 并以 120Hz 无卡顿反馈更新底部浮动操作栏「应用变更（N）」与 Diff 摘要；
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

    subgraph UI["Compose UI (collectAsStateWithLifecycle · STARTED)"]
        SCREEN["Material 3 屏幕 + PredictiveBackHandler\n零业务 I/O · 仅上抛显式 UiIntent"]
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
1. **无闪烁刷新状态机**：诊断状态流转 `Initial → Probing(previousSnapshot?) → Verified | Degraded | Error`；二次刷新时**保留旧快照**并仅展示顶部细微进度指示，杜绝全屏清空回退骨架屏造成的视觉跳动。
2. **抗 OEM 激进杀后台（SAF 进程重建恢复）**：在 ColorOS / HyperOS 等 ROM 打开系统文件选择器期间，管理端进程常被后台回收；导航参数、当前分类 Tab、检索词与未提交规则草稿必须经由 `SavedStateHandle` + 私有原子草稿文件完整恢复，并无缝承接 SAF 返回的 `Uri`。
3. **单次副作用严禁复用持久态**：Snackbar、SAF 唤起与跳转统一通过 `Channel<UiEffect>(BUFFERED)` 在 `repeatOnLifecycle(STARTED)` 中消费，杜绝旋转屏幕重复弹窗，也不因 `SharedFlow(replay=0)` 丢失瞬时事件。
4. **Android 16 预测返回手势（`PredictiveBackHandler`）**：存在未保存草稿时拦截返回弹出「放弃 / 立即应用 / 继续编辑」确认 Sheet；处于 `ApplyingAtomic`（Phase 2）时禁止中途打断并展示原子写入进度。

---

## 3. 五层严格解耦边界（让外部 UI 模板零痛接入）

```mermaid
flowchart TD
    L1["1. :ui-design-system\nMaterial 3 主题 · Monet 令牌 · 动效曲线 · 纯展示组件\n(零 Boot Guard / IFW / Root 语义)"]
    L2["2. :feature-*\nCompose 页面 + ViewModel\n(领域状态 → 设计系统语义色映射)"]
    L3["3. :domain (纯 Kotlin/JVM)\nUseCases · 状态机 · RuleDiffEngine · 确定性 XML 排序\n(零 Android View / Compose / su 依赖 · 100% 宿主机单测)"]
    L4["4. :core-adapter\n无头封装 manager-app/core-protocol 与 backup-migration\n(彻底剥离旧 Safety.java 中的 Toast / AlertDialog)"]
    L5["5. contracts/ 冻结契约\nrelease-train.json · guard-protocol-v1 · manager-status · ifw-xml"]
    WALL["X 硬隔离边界：严禁任何对 zygisk-module/ 的源码、类或 Gradle 依赖"]

    L1 --> L2 --> L3 --> L4 --> L5 -.-> WALL
```

- **UI 模板可插拔**：设计系统模块只关注视觉组件与交互语言，不感知 Root 与 IFW 业务；业务模块只消费领域 Port 接口与不可变领域模型，禁止直接引用 `RootClient`、`ProcessBuilder`、`Safety`、`IfwRulesBridge` 或 `Toast`。
- **核心层彻底无头化（Headless）**：旧版 `Safety.java` 为兼容历史 smali 注入而内置的 `Toast` / `AlertDialog` 在 `v1.0` 新架构中完全退场，统一改为返回结构化 `Result<T, DomainError>`，由 Compose UI 独占全部提示、Sheet 与触觉反馈。
- **三层状态永不混同**：严格遵守 [`contracts/manager-status-contract.md`](../../contracts/manager-status-contract.md)，独立渲染 Layer 1（Boot Guard）、Layer 2（模块变体）、Layer 3（实时 PMS 握手），绝不把 Guard CLI 的 `hook_active=false` 误判为全局拦截失效。

---

## 4. 兼顾「视觉质感」与「UI 稳定性」的额外必选维度

除异步、实时与解耦外，以下 5 项维度直接决定最终成品的质感上限与长期稳定性：

1. **视觉质感与安全语义色锁**：
   - 支持 Android 12+ Dynamic Color（Monet）与明暗主题自适应，但 **安全语义色**（`SAFE_LATCHED` 熔断红、`BYPASS_WARNING` 琥珀警告、`ACTIVE_VERIFIED` 稳定绿）必须锁定高对比度校准色板（正文 ≥ `4.5:1`，图形 ≥ `3.0:1`），防止鲜艳壁纸取色冲淡危险警示。
   - 使用 Material 3 五级表面色调（`surfaceContainerLowest` → `Highest`）与 `4 dp` 空间网格替代生硬分割线；版本号、世代计数、SHA-256 与规则数强制使用等宽数字（`fontFeatureSettings = "tnum"`）消除刷新抖动。
   - 物理阻尼动效（微反馈 `120 ms`、状态切换 `240 ms`、Sheet/路由 `280 ms`）配分级触觉反馈，并强制尊重 `ANIMATOR_DURATION_SCALE == 0` 减弱动态效果设置。
2. **Compose 零掉帧与零布局抖动（CLS = 0）**：
   - 全量 `@Immutable` UiState + `ImmutableList` + Strong Skipping Mode，所有 437–20,000 条规则列表项强制提供稳定 `key` 与 `contentType`；
   - 固定图标容器（`40 dp`）、卡片最小高度与按钮加载槽尺寸，冷启动首帧（TTID）目标 `≤ 500 ms`（先出外壳与缓存态，绝不阻塞等待 `su`），发版内置 Baseline Profile + R8 优化。
3. **高危操作摩擦与诚实报错（Fail-Closed Safety UX）**：
   - 解除 `READ_ONLY_SAFE` 熔断（`guard reset --protocol 1 --confirm-operator`）、清空全部 IFW、覆盖还原 437+ 备份均强制经过 **Diff 影响摘要预览 + 二次确认 Sheet**，并支持覆盖前一键备份；
   - 任何异常均呈现类型化原因与可执行排障指引，绝不吞异常或伪造绿灯。
4. **模块 ↔ 客户端版本列车配对自检**：
   - 运行期对照编译注入的 [`contracts/release-train.json`](../../contracts/release-train.json) 与已刷入模块的 `module.prop` / `pairing.json`：
     - 协议主版本失配 → **阻断写入**并引导至同一 GitHub Release 栏目同步升级；
     - 协议兼容但发布列车版本不一致 → 显示非阻断配对提示横幅，与仓库「同栏目同步发布」策略形成端到端闭环。
5. **无障碍、2.0× 字体缩放、隐私脱敏与 CI 自动化门禁**：
   - 严禁仅靠颜色区分状态（必须同时提供图标 + 文案 + TalkBack 语义描述）；
   - 强制通过 `360 dp` 窄屏与 `2.0×` 字体缩放挤压测试，长包名省略并支持点按展开；
   - 诊断信息复制/导出默认自动脱敏设备序列号与个人规则清单；
   - UI 模板合入后，立即在 `app-ci.yml` 中启用纯 JVM 状态机单测、禁止导入静态架构检查、Compose Compiler Skippability 报告门禁与 UI 回归测试。
