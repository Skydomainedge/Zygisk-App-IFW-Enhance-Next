<div align="center">

# IFW Enhance Next

**Unified Zygisk Intent Firewall Enhancer + Boot Guard · 意图防火墙增强（下一代重构版）**

**按规则过滤查询结果，而不是劫持整个系统服务。**

面向 **Android 12L–16（API 32–36）** 的单包统一 **Zygisk 意图防火墙（IFW）增强模块** 与 **Boot Guard 启动熔断守卫**：采用运行时零硬编码动态 ART 符号门禁与认证 Root Companion 通道，在严格 **SELinux Enforcing** 下仅对受验证的 `IPackageManager` 同步查询事务实施定向路由，彻底消除 `kr328.magic` 接口泄露，并为下一代 Compose / Material 3 管理客户端沉淀冻结契约。

**简体中文** · [English](./README_EN.md)

[![CI Gate](https://github.com/Skydomainedge/Zygisk-App-IFW-Enhance-Next/actions/workflows/ci-gate.yml/badge.svg)](https://github.com/Skydomainedge/Zygisk-App-IFW-Enhance-Next/actions/workflows/ci-gate.yml)
[![Nightly](https://img.shields.io/github/v/release/Skydomainedge/Zygisk-App-IFW-Enhance-Next?include_prereleases&label=Nightly&color=f59e0b)](https://github.com/Skydomainedge/Zygisk-App-IFW-Enhance-Next/releases/tag/nightly)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](./LICENSE)
[![Zygisk](https://img.shields.io/badge/Zygisk-API%20v2%20%C2%B7%20Single--ZIP-6366f1.svg)](#architecture)
[![Android](https://img.shields.io/badge/Android-API%2032%E2%80%9336%20%2864--bit%29-3ddc84.svg)](#compatibility-status)
[![Security](https://img.shields.io/badge/Security-SELinux%20Enforcing%20%C2%B7%2016KB-0ea5e9.svg)](#features)
[![AI Collaboration](https://img.shields.io/badge/Vibe%20Coding-Eta%20Agent%20%E2%86%92%20Google%20Antigravity-8b5cf6.svg)](#ai-collaboration)

[核心特性](#features) · [支持与验证状态](#compatibility-status) · [架构设计](#architecture) · [快速上手](#quick-start) · [源码构建](#build-from-source) · [路线图](#roadmap) · [文档导航](#documentation) · [协作声明](#ai-collaboration) · [开源协议](#attribution-license)

</div>

---

> [!NOTE]
> **派生演进与开源许可声明（GNU GPLv3 · 派生自 `TigerBeanst/Riru-IFWEnhance-TIW`）**  
> **IFW Enhance Next（`Zygisk-App-IFW-Enhance-Next`）** 是在 [TigerBeanst/Riru-IFWEnhance-TIW](https://github.com/TigerBeanst/Riru-IFWEnhance-TIW)（源于 Kr328 的 `Riru-IFWEnhance` / `ZygoteLoader` / `MagicLibrary`）基础上深度重构的下一代仓库，完整保留上游提交历史并以 **GNU General Public License v3.0（GPL-3.0）** 发布（上游 MIT 组件声明保留于 [THIRD_PARTY_NOTICES.md](./THIRD_PARTY_NOTICES.md)）。本分支已彻底移除旧版 Riru / `kr328.magic` 代理泄露与整机 Binder 无差别重定向，重写为动态 ART 安全门禁 + 内置 Boot Guard 单包形态。

> [!IMPORTANT]
> **维护者自述与 AI 协作链路声明（Vibe Coding）**  
> 本项目源自维护者的 **Vibe Coding 工程修复与学习实践**，并非经过全品牌机型商业认证的系统产品。前期底层审计、最小化临时修补与安全边界构建由 **Eta Agent 平台** 协助推进；随后由 **Google Antigravity（反重力）Agent 底座** 接手完成可回滚 BakaSU + Zygisk Next + LSPosed 虚拟化验证平台、认证 Root Companion IPC 修复、Android 16 真机全链路验收、SDK 32–36 零硬编码动态 ART 解析器、单包 Boot Guard 合一与自动化 CI 建设。AI 协作、静态审计或宿主机单测通过均不替代独立安全审查与目标机实测；**当前仓库基线为 `v0.8-universal`（模块单包已就绪，下一代 Compose/M3 独立管理 App 正在规划中，请始终保留 Root 恢复通道）**。

---

<a id="features"></a>
## 核心特性

- **单包合一（Zygisk 模块 + 内置 Boot Guard v1）**
  - **仅需刷入 1 个 ZIP**：将原分离的启动守卫与 Zygisk 加载器统一收敛至单一模块 `id=intent_startup_observer`，同时内置 `arm64-v8a` 与 `x86_64` 双架构（`zygisk/*.so` + `bin/guard-*`），安装期按 `$ARCH` 自动校验 SHA-256 并裁剪冗余架构；
  - **三启动防卡米熔断（`READ_ONLY_SAFE`）**：`post-fs-data.sh` 记录当次内核 `boot_id`，`service.sh` 以纯 POSIX `sh`（零 `awk` 外部依赖）观测 `sys.boot_completed`、`activity` 服务与稳定 `system_server` PID 后写入可信观测摘要并收敛为 `pending=false`；连续 3 次未收敛即永久锁存 `READ_ONLY_SAFE` 跳过 Hook，且升级绝不静默清空 `state.bin` 或 `SAFE` 锁存；
  - **旧版双模块无缝迁移**：检测到旧版独立 `/data/adb/modules/intent_readonly_guard` 时自动标记 `disable` + `remove`，重启后平滑接管。
- **零硬编码动态 SDK 32–36 ART 安全门禁**
  - **彻底告别机型 Build ID / 静态偏移表**：在 `postServerSpecialize` 通过 fault-safe `read_mem()`（`process_vm_readv` + 管道兜底）解析映射 `libart.so` 的 `PT_DYNAMIC`（`DT_GNU_HASH` 优先、`DT_HASH` 兜底、防坏链死循环），动态定位并经 `dladdr()` 交叉校验 `_ZN3art9JNIEnvExt16SetTableOverrideEPK18JNINativeInterface` 与 `_ZN3art9JNIEnvExt16GetFunctionTableEb`；
  - **数学等价安全不变量**：调用只读 `GetFunctionTable(false)` 与 `GetFunctionTable(true)`，以 `plain_tbl != check_tbl` 证明 `table_override_ == NULL`，以 `env->functions == plain_tbl` 证明 `PLAIN_ART_JNI`（严格拒载 `CheckJNI` 与冲突 Hook），并校验 16 个关键 JNI 槽位均位于 `libart.so` 可执行段（`PF_R|PF_X`），发布点二次复核 `guard_gate_post()`，全链路 fail-closed 不卡米。
- **SELinux Enforcing Root Companion 与零 `kr328.magic` 暴露**
  - **认证 Unix Socket 资源中继**：在 `u:r:zygote:s0` 的 `preServerSpecialize` 中绝不直接访问 `/data/adb` 或传递目录 FD，而是经 Zygisk Root Companion 校验 `SO_PEERCRED`（`uid=0, gid=0, pid>1`）、16 字节随机 nonce、内核 `boot_id`、`O_NOFOLLOW` 与双端流式 SHA-256 后安全加载 `module.prop` 与 `classes.dex`；
  - **精准同步 PMS 事务路由与隐蔽性**：仅在 `Binder.execTransact` 拦截动态解析的 `IPackageManager$Stub` 查询事务（`queryIntentActivities` / `queryIntentActivityOptions` / `queryIntentServices`，同步保留 SDK 32 `int` 与 SDK 33–36 `long` 双重载且无 `l2i` 截断），仅放行同步白名单 flags（`TF_ACCEPT_FDS | FLAG_COLLECT_NOTED_APP_OPS | TF_CLEAR_BUF`，严格拒绝 `TF_ONE_WAY`），`root`/`shell`/无关事务零开销直通，**零 `kr328.magic` 接口描述符或本地接口暴露**；
  - **16 KB 页大小对齐**：全部原生二进制启用 `-z max-page-size=16384 -z relro -z now -z noexecstack`，同时兼容 4 KB 与 16 KB 内核。
- **面向下一代管理客户端的冻结契约与洁净基础层**
  - 在 `manager-app/`（独立工作区，暂缓 UI 迭代以等待外部 UI 现代化模板完工）与 `contracts/` 中沉淀纯开源的 **三层分离状态协议**（Boot Guard / 模块变体 / 实时 PMS 握手）、Root 命令白名单桥接、IFW XML 原子写入规范与 25 项夹具验证的严格 JSON 备份校验器（`StrictBackup`），与 `zygisk-module/` 目录及 CI 流水线彻底隔离。

---

<a id="compatibility-status"></a>
## 支持范围与当前验证状态

| 目标范围 | 适配机制 | 静态 / 离线核验 | 当前运行态验证状态 |
| --- | --- | --- | --- |
| **Android 16（API 36，`arm64-v8a`）** | 动态 ART 解析 + `long` flags 重载 + 16 KB 对齐 | 真实 OnePlus PJZ110 `libart.so` ELF64 解析通过（`SetTableOverride=0xac1338`、`GetFunctionTable=0xac0944`） | `v0.7` 核心同源链路已在 OnePlus PJZ110（SELinux Enforcing、BakaSU + Zygisk Next + `zygisk-sui` + LSPosed + Duck Detector 对照）完成实机全量验收；**`v0.8` 统一单包真机升级回归待执行** |
| **Android 16（API 36，`x86_64` VM）** | 动态 ART 解析 + 单包 Boot Guard + 16 KB 对齐 | 真实 Google Guest `libart.so` ELF64 解析通过（`0x686c60` / `0x685e20`） | **`v0.8` 单包已完成端到端实测**：冷净首刷、重启收敛、LSPosed `v2.2.2-7954` 共存、实时 PMS 握手过滤、零 `kr328.magic`、`8×10` 并发一致性与旧版双模块平滑升级迁移全通 |
| **Android 14（API 34，`x86_64`）** | 动态 ART 解析 + `long` flags 重载 | 真实 Google Play `libart.so` ELF64 解析通过（`0x5f6090` / `0x5f5320`） | 仅离线真实 ELF64 验证，未实机运行 |
| **Android 12L / 13 / 15（API 32 / 33 / 35）** | 动态 ART 解析 + `int`/`long` 双重载 + 零 `awk` POSIX `service.sh` | API 32 目标编译 + freestanding API 32–36 检查 + `ServerProxy` `int`/`long` 双重载宿主机契约通过 | 基于 AOSP 稳定导出接口设计，**尚未逐一实机回归**（详见 [兼容矩阵](./docs/zh/COMPATIBILITY.md)） |
| **Android 17+（API 37+）** | 安装期告警、运行期 ART 门禁 fail-closed | 未核验 | 未测（未宣称支持） |

> [!WARNING]
> **已知边界与使用提示**  
> 1. **Fail-Closed 安全降级**：若目标 ROM 开启 `CheckJNI`、已有其他 Zygisk 模块更早占用 `JNIEnvExt::table_override_`、或深度魔改 `ActivityManagerService.mIntentFirewall` 字段结构，模块将安全拒绝发布（`published=0`），`system_server` 正常启动不受影响；  
> 2. **管理客户端现状**：本仓库目前仅开源纯净协议层与架构契约（不含任何闭源重打包 APK 或本地测试密钥）；现有兼容管理端依赖 `id=intent_startup_observer` 与 `ACTION_PROCESS_TEXT + text/tigerinthewall` 握手契约，纯开源 Jetpack Compose / Material 3 管理客户端计划于 `v1.0` 落地；  
> 3. **隐私与安全**：禁止在公开 Issue 或 PR 中附带私钥、密码、个人 437+ 完整应用规则备份或真实设备序列号。

---

<a id="architecture"></a>
## 架构设计与模块分层

模块严格划分 **启动守卫生命周期**、**特权 Root Companion**、**`system_server` 动态 ART/Binder 拦截面** 与 **客户端协议/规则管理面**，确保最小权限与 SELinux Enforcing 零违规：

```mermaid
flowchart TB
    subgraph BOOT["启动守卫层 (root · post-fs-data.sh / service.sh)"]
        GUARD_CLI["Boot Guard v1 CLI (guard.c)\nstate.bin (SHA-256 + 0600 + flock)"]
        BOOT_SH["post-fs-data.sh (begin)\nservice.sh (零 awk 观测 → stable)"]
        BOOT_SH --> GUARD_CLI
    end

    subgraph COMP["Zygisk Root Companion (uid=0, 独立特权进程)"]
        COMP_SRV["guard_gate.c · Companion Server\nSO_PEERCRED · 16B Nonce · boot_id · O_NOFOLLOW\n校验 SAFE 锁存并流式传输 module.prop / classes.dex"]
        GUARD_CLI -. "只读校验 state.bin" .-> COMP_SRV
    end

    subgraph SYS["system_server 进程 (Zygisk API v2)"]
        PRE["preServerSpecialize (u:r:zygote:s0)\n仅只读观测 pre_table + 连接 Companion"]
        POST["postServerSpecialize\nGuard 时效/boot_id 复核 → InMemoryDexClassLoader"]
        ART["art_backend.c (动态 SDK 32–36 门禁)\nDT_GNU_HASH/DT_HASH → SetTableOverride & GetFunctionTable\n强制 PLAIN_ART_JNI 且 table_override_ == NULL"]
        BINDER["binder.c (定向同步 PMS 路由)\n仅拦截 3 项查询事务 + 同步 flags 白名单\nroot/shell/oneway/无关事务直通"]
        DEX["business-dex (Java 17 → DEX minApi 32)\nServiceManagerProxy → ServerProxy → Proxy → AMS IntentFirewall\n零 kr328.magic 暴露 · int/long flags 双重载"]
        PRE --> POST --> ART --> BINDER --> DEX
    end

    subgraph MGR["管理端与契约层 (contracts/ · manager-integration/ · backup-migration/)"]
        PROTO["三层分离状态模型\nLayer 1 Guard · Layer 2 Module · Layer 3 PMS Handshake"]
        IFW["/data/system/ifw/*.xml 原子写入 + StrictBackup JSON 校验"]
    end

    PRE <--> |"AF_UNIX + SHA-256"| COMP_SRV
    PROTO -. "只读 status --protocol 1" .-> GUARD_CLI
    PROTO -. "非特权 PMS 握手" .-> DEX
    IFW -. "IntentFirewall 实时加载" .-> DEX
```

### 代码分层与职责边界

| 目录 / 模块 | 所属工作区 & 语言 | 职责边界 |
| --- | --- | --- |
| [`zygisk-module/loader/`](./zygisk-module/README.md) | **Module** · C11 / C++17 & Java 17 → DEX | Zygisk 生命周期、`art_backend.c` 动态 ELF64 解析、`guard_gate.c` 认证 Companion、`binder.c` 同步 PMS 路由、业务 `classes.dex` 及宿主机单测 |
| `zygisk-module/boot-guard/` & `boot-chain/` | **Module** · 纯 C11 & POSIX `sh` | Boot Guard v1 状态机 CLI（39 项单测）与零 `awk` 生命周期脚本（16 项 mock 测试） |
| `zygisk-module/hideapi/` & `packaging/` | **Module** · Java 17 stub & Python 3 | 仅编译期 Android 隐藏 API stub 与确定性单包 Fat Module 构建器（`build_universal_module.py`） |
| [`manager-app/core-protocol/`](./manager-app/README.md) | **App** · 纯 Java 17 | 三层分离状态解析（`Protocol`）、受限 `su` 执行器（`RootClient`）、写门禁（`Safety`）、IFW 规则桥（`IfwRulesBridge`）与解耦协议夹具 |
| `manager-app/backup-migration/` | **App** · 纯 Java 17 + Python | 严格 JSON 备份解析/验证器（`StrictBackup`，支持 437+ 条目保真）及 25 项边界夹具（UI 层待模板仓库完工后接入） |
| `contracts/` · `docs/` · `tools/` | **Shared** · JSON Schema / Markdown / Python | 冻结跨领域契约、1:1 中英双语文档与 `verify_docs.py` 文档门禁 |

---

<a id="quick-start"></a>
## 快速上手

### 环境要求

- **系统版本**：Android 12L–16（`API 32–36`，64 位 `arm64-v8a` 或 `x86_64`）。
- **Root 与 Zygisk 框架**：BakaSU / KernelSU / APatch / Magisk，且已启用 Zygisk（推荐 Zygisk Next / ReZygisk 或 Magisk 内置 Zygisk）。

### 同步发版产物（模块与客户端同栏目发布）

无论是 `ci-build` 滚动 Nightly 还是 `main` 正式 Release，**Zygisk 模块与 Manager App 均严格构建自同一提交与同一版本列车，并同步发布在同一 GitHub Release 栏目下**（统一 `release-manifest.json` 与 `SHA256SUMS`），杜绝用户侧混用不匹配版本：

| 同步产物文件名 | 组件 | 适用平台与说明 |
| --- | --- | --- |
| `IFW-Enhance-Universal-SDK32-36-<version>.zip` | **Zygisk 模块 + Boot Guard** | **单包合一**：内置 `arm64-v8a` + `x86_64` 双架构加载器与 Boot Guard v1，安装时自动按架构校验哈希并裁剪多余架构 |
| `IFW-Enhance-Manager-<version>.apk` *(UI 模板接入后)* / `IFW-Enhance-Manager-Core-<version>.zip` *(当前过渡期)* | **Manager App** | 与模块共享同一版本列车与 [`contracts/release-train.json`](./contracts/release-train.json) 契约锁；待独立 UI 现代化模板接入 `manager-app/` 后同一栏目自动切换产出正式 APK |
| `release-manifest.json` & `SHA256SUMS` | **配对清单与校验** | 强制锁定双端 `git_head`、`versionCode`、`module_id` 与 `Guard v1` 契约一致 |

> [!TIP]
> 无需再单独刷入 Boot Guard 模块。若设备曾安装旧版双模块方案（`intent_readonly_guard` + `intent_startup_observer`），直接刷入单包即可自动保留 `state.bin` 并在下次重启后自动清理旧 `intent_readonly_guard`。

### 四步启用流程

1. **刷入单一模块包**：在 BakaSU / KernelSU / Magisk 管理器中刷入 `IFW-Enhance-Universal-SDK32-36-v0.8.zip`（确认安装日志出现 `Selected architecture` 与 `Initialized / Preserved Boot Guard`）。
2. **重启设备**：重启并静置等待系统启动完成（约 15–30 秒），`service.sh` 会自动观测稳定启动并将 Boot Guard 收敛至 `pending=false`。
3. **核对运行状态**：可通过 `su -c "/data/adb/intent-tools-boot-guard/bin/status --protocol 1"` 确认 `"guard_verified":true,"pending":false`，并在 logcat 中看到 `art_gate accepted=1 stage=OK mode=DYNAMIC_SDK32_36` 与 `Binder interceptor installed`。
4. **配合管理端应用规则**：安装兼容管理端并授予 Root 权限，主页确认三层状态（Boot Guard 正常、模块 `0.8-universal(8)`、PMS 握手已过滤），写入 `/data/system/ifw/` 规则后即实时生效。更多安装迁移与 `SAFE` 恢复手册见 [使用指南与排障手册](./docs/zh/USER_GUIDE.md)。

<details>
<summary><b>展开速查：Boot Guard 状态机、Binder 同步 Flags 与三层状态模型</b></summary>

#### 1. Boot Guard v1 三启动熔断规则
- 每次新 `boot_id` 触发 `post-fs-data.sh` → `guard begin --protocol 1`：`pending_count` 递增。
- `service.sh` 连续两次观测到 `sys.boot_completed=1`、`Service activity: found` 与恒定 `system_server` PID 后生成 `evidence.json` 并调用 `guard stable --protocol 1 --trusted-observation-sha256 <sha256>` → 清零 `pending_count=0`。
- 若连续 3 次启动均未收敛，`state.bin` 锁存 **`READ_ONLY_SAFE`**，Companion 返回 `allowed=0` 跳过全部 Hook；解除 `SAFE` 必须由运维/用户显式执行 `guard reset --protocol 1 --confirm-operator`（生成不可覆盖审计文件 `reset-<gen>.json`）。

#### 2. Binder 同步路由白名单（`binder.c`）
- 仅路由动态解析自 `android.content.pm.IPackageManager$Stub` 的查询事务：`TRANSACTION_queryIntentActivities`（必选）、`TRANSACTION_queryIntentActivityOptions`、`TRANSACTION_queryIntentServices`。
- 仅允许同步事务 Flags 位掩码 `0x10 (TF_ACCEPT_FDS) | 0x02 (FLAG_COLLECT_NOTED_APP_OPS) | 0x20 (TF_CLEAR_BUF)`，严格拒绝 `0x01 (TF_ONE_WAY)` 与未知位。
- 调用方 UID 为 `0 (root)` 或 `2000 (shell)` 时直接透传原 Binder，保障诊断与系统工具不受拦截影响。

#### 3. 三层分离状态协议（`contracts/manager-status-contract.md`）
| 状态层 | 探测来源 | 写门禁阻断条件 |
| --- | --- | --- |
| **Layer 1 · Boot Guard** | `/data/adb/intent-tools-boot-guard/bin/status --protocol 1` | `SAFE_LATCHED` / `PROTOCOL_ERROR` |
| **Layer 2 · 模块变体** | 只读探测 `/data/adb/modules/intent_startup_observer`（排除 `disable`/`remove`） | `CONFLICTING` / 探测异常 |
| **Layer 3 · 实时 PMS 握手** | 非特权查询 `ACTION_PROCESS_TEXT` + `text/tigerinthewall`（生效时过滤为 `[]`） | 异常永不伪造为激活 |

</details>

---

<a id="build-from-source"></a>
## 源码构建与测试

完整构建、交叉编译工具链配置与测试说明见 [开发、构建与测试手册](./docs/zh/DEVELOPMENT.md)。

| 工具 / 依赖 | 推荐基线 |
| --- | --- |
| C / C++ 编译器与链接器 | `clang` / `clang++` / `ld.lld`（已验证 LLVM 19） |
| JDK | OpenJDK / Temurin `21`（字节码目标 `--release 17`） |
| Android NDK（交叉编译需要） | NDK `r27d`（API 32 loader / API 26 guard，`16 KB` 页对齐） |
| Android SDK（打包 DEX 需要） | `platforms/android-36/android.jar` + `build-tools/36.0.0/lib/d8.jar`（`--min-api 32`） |
| 注解依赖（打包 DEX 需要） | `androidx.annotation:annotation-jvm` |

```sh
# 1. 文档双语镜像与相对链接校验（Docs CI）
python3 tools/verify_docs.py

# 2. Zygisk 模块域宿主机测试（Module CI，无需 Android SDK/NDK）
sudo -E python3 zygisk-module/boot-guard/build_c.py --host-only
sudo -E python3 zygisk-module/boot-chain/scripts/test_mock.py
sudo -E python3 zygisk-module/loader/rebuild-loader.py --host-only
bash zygisk-module/native-policy/run-tests.sh
python3 zygisk-module/transport-redesign/run.py

# 3. Manager App 核心域宿主机测试（App CI，与模块域完全隔离）
python3 manager-app/core-protocol/test-manager-protocol.py --host-only
python3 manager-app/backup-migration/build.py --host-only

# 4. 全量交叉编译并生成单包 Fat Module（需配置 ANDROID_SDK_ROOT / ANDROID_NDK_HOME / ANDROID_ANNOTATION_JAR）
sudo -E python3 zygisk-module/packaging/build_universal_module.py --build-all
# 产物输出：zygisk-module/dist/IFW-Enhance-Universal-SDK32-36-v0.8.zip + SHA256SUMS + build-receipt.json
```

### 分支治理、隔离构建与模块/App 同栏目同步发版
- **域隔离 CI 与构建**：[`module-ci.yml`](./.github/workflows/module-ci.yml) / [`module-build.yml`](./.github/workflows/module-build.yml)（仅触及 `zygisk-module/`）与 [`app-ci.yml`](./.github/workflows/app-ci.yml) / [`app-build.yml`](./.github/workflows/app-build.yml)（仅触及 `manager-app/` 及独立签名密钥）目录与工作流彻底隔离；[`ci-gate.yml`](./.github/workflows/ci-gate.yml) 按路径按需调度并汇总为必选门禁 **`CI Gate`**。
- **模块 + App 同栏目同步发布**：[`release-nightly.yml`](./.github/workflows/release-nightly.yml) 与 [`release-main.yml`](./.github/workflows/release-main.yml) 从同一提交并行调用 `module-build.yml` 与 `app-build.yml`，最终由 [`tools/assemble_paired_release.py`](./tools/assemble_paired_release.py) 对照 [`contracts/release-train.json`](./contracts/release-train.json) 强制校验双端提交哈希、`versionCode`、协议契约与 SHA-256 完全一致后，**合并发布于同一个 Release 栏目**（任一端失配即 fail-closed 阻断发版）。
- **`ci-build`（Nightly 集成分支）**：向短生命分支（`feat/**`、`fix/**`、`chore/**`、`dev/**`、`ci/**`、`docs/**`）推送后，[`ci-build-automerge.yml`](./.github/workflows/ci-build-automerge.yml) 自动创建指向 `ci-build` 的 PR，待 `CI Gate` 全绿后自动 Squash 合并、清理源分支并派发 [`release-nightly.yml`](./.github/workflows/release-nightly.yml) 滚动更新 `nightly` Pre-release。
- **`main`（受保护稳定发布分支）**：**严禁自动合并**（受 GitHub Ruleset 与工作流硬断言双重拦截），仅允许维护者人工审核合并 `ci-build → main` 后通过手动 `v*.*.*` Tag 或 `workflow_dispatch` 触发 [`release-main.yml`](./.github/workflows/release-main.yml) 执行 Draft-First 正式同步发布。

---

<a id="roadmap"></a>
## 演进路线图（Roadmap）

- [x] **底层审计与安全修补基线（`v0.7-pjz110-scoped`）**：
  - 根治 `u:r:zygote:s0` 下 `/data/adb` 访问受限与 `MSG_CTRUNC` 问题，建立认证 Root Companion IPC；
  - 修复 `x86_64` 64 位 `syscall` ABI 与 Android 16 同步 Binder Flags（`0x12`），彻底消除 `kr328.magic` 暴露；
  - 完成 OnePlus PJZ110（Android 16 SELinux Enforcing）真机冷启、`zygisk-sui` / LSPosed 共存、Duck Detector 静置前后零新增风险对照与真实 PMS 过滤验收。
- [x] **单包统一与 SDK 32–36 跨机型通用化（`v0.8-universal`）**：
  - 实现零硬编码运行时 ELF64 `DT_GNU_HASH`/`DT_HASH` + `GetFunctionTable(bool)` 动态 ART 解析器，通过 API 34/36 多份真实 `libart.so` 核验；
  - 将 Boot Guard v1（零 `awk` POSIX `service.sh`）与双架构 Zygisk 加载器合一为单包 Fat Module，并在全局 BakaSU + Zygisk Next + LSPosed 虚拟机完成首刷冷启与旧版双模块平滑迁移验收；
  - 冻结 4 份下一代接口契约，迁移至开源干净仓库并接入全绿 GitHub Actions Host CI 与双语文档门禁。
- [ ] **下一阶段重点演进（详见 [`docs/zh/ROADMAP.md`](./docs/zh/ROADMAP.md) 与 [`NEXT-GEN-ARCHITECTURE.md`](./NEXT-GEN-ARCHITECTURE.md)）**：
  - **P0 · 多版本实机回归矩阵**：完成 `v0.8` 单包在 Android 16 真机升级与 Android 12L–15（API 32–35）多 OEM 机型实测回归；
  - **P1 · 全新开源 Manager App（Kotlin + Jetpack Compose + Material 3）**：落地三层实时状态看板、规则分组/检索/应用前 Diff 预览、排序确定性 IFW XML 输出与 SAF JSON v2 备份还原；
  - **P2 · 协作式多 Zygisk 链与现代化 Gradle/CMake 单仓**：探索合作式 `table_override_` 链策略并收拢为统一 Gradle 8 + CMake + 云端签名发版流水线。

---

<a id="documentation"></a>
## 文档导航

> 中文详尽文档位于 [`docs/zh/`](./docs/zh/)，英文完整镜像位于 [`docs/en/`](./docs/en/)，中英目录 1:1 严格分离；正式接口契约位于 [`contracts/`](./contracts/)。

| 文档 | 受众 | 内容概要 |
| --- | --- | --- |
| [使用指南与排障手册](./docs/zh/USER_GUIDE.md) | 用户 | 单包安装、旧版双模块平滑迁移、运行态核查与 `READ_ONLY_SAFE` 恢复流程 |
| [架构与安全设计](./docs/zh/ARCHITECTURE.md) | 架构 / 开发者 | 动态 SDK 32–36 ART 门禁、认证 Companion IPC、Binder 同步路由与 Boot Guard 状态机 |
| [前端架构契约与生命周期管理](./docs/zh/FRONTEND_CONTRACT.md) | 客户端 / UI 开发者 | R1/R2/A1/A2 实时与异步边界、生命周期与防杀后台恢复、五层解耦、M3E 视觉委托与 UI 稳定性不变量 |
| [兼容性与验证边界](./docs/zh/COMPATIBILITY.md) | 用户 / 测试者 | API 32–37 适配矩阵、真实 `libart.so` ELF / VM / 真机实证边界与待测清单 |
| [开发、构建与测试手册](./docs/zh/DEVELOPMENT.md) | 贡献者 / 维护者 | 工具链基线、宿主机 CI 命令、全量双架构单包构建与文档/隐私门禁 |
| [演进路线图](./docs/zh/ROADMAP.md) | 全部读者 | 已完成里程碑与 P0–P2 后续优先级规划（联动 [Next-Gen 架构蓝图](./NEXT-GEN-ARCHITECTURE.md)） |
| [接口契约目录](./contracts/) | 客户端 / 协议开发者 | [Guard v1 Schema](./contracts/guard-protocol-v1.schema.json) · [Manager 状态协议](./contracts/manager-status-contract.md) · [前端契约](./contracts/frontend-architecture-contract.md) · [Companion IPC](./contracts/companion-ipc-protocol.md) · [IFW XML 规范](./contracts/ifw-xml-contract.md) |
| [变更日志](./CHANGELOG.md) | 全部读者 | `v0.8-universal`、`v0.7-pjz110-scoped` 与上游 `v22TIW` 演进记录 |
| [第三方开源许可声明](./THIRD_PARTY_NOTICES.md) | 法务 / 审计 | 上游 GPL-3.0 与 MIT 组件归属及修改说明 |

---

<a id="ai-collaboration"></a>
## 开发背景与 AI 协作声明

- **Vibe Coding 工程实践与维护责任**：本项目源自维护者的 **Vibe Coding 工程排障与系统安全学习实践**，目标是在不牺牲 Android SELinux Enforcing、系统稳定性与隐私隔离的前提下，让 Intent Firewall 增强模块以可审计、可回滚、跨 SDK 的现代方式继续演进。维护者提出工程目标、把关架构红线并承担代码审查与维护责任。
- **跨 Agent 协作交接链路**：
  - **阶段 A · 底层审计与初始安全基线**：由 **Eta Agent 平台** 协助开展原始模块逆向审计、Boot Guard v1 状态机、最小化 Java 业务 DEX 与初始管理端协议边界设计与离线验证。
  - **阶段 B · 虚拟化闭环、真机验收与 v0.8 通用单包重构**：由 **Google Antigravity（反重力）Agent 底座** 接手完成可回滚 A/B 测试虚拟平台搭建、Root Companion IPC 与 `x86_64`/Android 16 关键缺陷修复、物理机全链路验收、零硬编码 SDK 32–36 动态 ART 解析器、单包 Boot Guard 合一、纯净开源仓库整理、GitHub Actions Host CI 与双语文档体系建设。
- **诚实质量边界**：尽管仓库配备了 C/Shell/JVM 宿主机单测、真实多版本 `libart.so` ELF 解析验证、BakaSU + LSPosed 虚拟机闭环实测与双语文档链接检查，但 **AI 协作与自动化门禁均不替代独立安全审计与目标真机验证**。

---

<a id="contributing"></a>
## 参与贡献

- **反馈 Issue**：请前往 [GitHub Issues](https://github.com/Skydomainedge/Zygisk-App-IFW-Enhance-Next/issues) 并附上 Android 版本 / API 级别、ROM 名称、Root 与 Zygisk 实现版本、`getenforce` 状态及脱敏后的 `IntentProduction` / `IFWEnhance` 关键日志。提交前请务必脱敏，**切勿上传密钥、密码、个人完整应用规则备份或设备序列号**。
- **提交 PR**：欢迎小而聚焦的 Pull Request，建议将原生 ART/Binder、Boot Guard、业务 DEX 与文档改动拆分提交，并在 PR 描述中分别注明「宿主机单测」「虚拟机闭环」「真机实测」层级，不以单一层级替代其余层级。

---

<a id="attribution-license"></a>
## 致谢与开源协议

### 开源生态致谢
- 感谢 [Kr328](https://github.com/Kr328)（`Riru-IFWEnhance`、`ZygoteLoader`、`MagicLibrary`）、[TigerBeanst](https://github.com/TigerBeanst)（`Riru-IFWEnhance-TIW`、`TigerInTheWall`）以及 [topjohnwu](https://github.com/topjohnwu)（Zygisk API Header）。完整归属与修改范围请参阅 [THIRD_PARTY_NOTICES.md](./THIRD_PARTY_NOTICES.md)。

### 许可证（GNU GPLv3）

```text
Zygisk-App-IFW-Enhance-Next — Unified Zygisk Intent Firewall Enhancer + Boot Guard
Based on Riru-IFWEnhance / Riru-IFWEnhance-TIW (Kr328, TigerBeanst)
Modified and modernized by Skydomainedge (2026)

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.
```

本项目整体遵循 **GNU General Public License v3.0（`GPL-3.0`）**，完整条款请参阅 [LICENSE](./LICENSE)。内嵌或修改的 MIT 开源组件各自保留其原许可声明。
