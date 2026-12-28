# Changelog

本文件记录 **IFW Enhance Next（`Zygisk-App-IFW-Enhance-Next`）** 的主要版本演进与关键里程碑。

---

## [Unreleased]

### Frontend Architecture & Lifecycle Management Contract
- **冻结前端设计约定与生命周期规范（面向即将接入的 Kotlin / Jetpack Compose / Material 3 UI 模板）**：
  - 新增规范性契约 [`contracts/frontend-architecture-contract.md`](./contracts/frontend-architecture-contract.md)、机器可读预算规范 [`contracts/frontend-lifecycle-spec.json`](./contracts/frontend-lifecycle-spec.json) 及 1:1 双语专题手册 [`docs/zh/FRONTEND_CONTRACT.md`](./docs/zh/FRONTEND_CONTRACT.md) / [`docs/en/FRONTEND_CONTRACT.md`](./docs/en/FRONTEND_CONTRACT.md)；
  - 明确 R1（帧级同步实时）/ R2（事件驱动准实时）/ A1（可取消异步）/ A2（应用级不可中断原子事务）四级并发边界、五层单向解耦架构（无头化核心层、零 `zygisk-module/` 反向耦合）、抗 OEM SAF 进程被杀恢复、Monet + 安全语义色锁定、等宽数字零抖动、2.0× 字体缩放无障碍与 App ↔ Module 版本列车配对自检；
  - 新增 [`tools/test_frontend_contract.py`](./tools/test_frontend_contract.py) 契约一致性校验器并接入 [`docs-ci.yml`](./.github/workflows/docs-ci.yml)。

### Synchronized Module + App Co-Release Pipeline
- **模块与管理客户端同栏目同步发布（防用户侧版本混乱）**：
  - 新增唯一跨领域发版契约 [`contracts/release-train.json`](./contracts/release-train.json)，锁定双端 `module_id`、`guard_protocol_version`、SDK 范围与握手协议常量；
  - 将发版编译彻底解耦为互不混杂的可复用工作流 [`module-build.yml`](./.github/workflows/module-build.yml)（仅构建 `zygisk-module/`）与 [`app-build.yml`](./.github/workflows/app-build.yml)（仅构建 `manager-app/` + 独占签名密钥，并内置 [`manager-app/packaging/build_app_release.py`](./manager-app/packaging/build_app_release.py) 自动探测 UI Gradle APK 或过渡期核心 SDK Bundle）；
  - 新增 fail-closed 配对校验合装器 [`tools/assemble_paired_release.py`](./tools/assemble_paired_release.py) 及 11 项单测 [`tools/test_paired_release.py`](./tools/test_paired_release.py)，在 [`release-nightly.yml`](./.github/workflows/release-nightly.yml) 与 [`release-main.yml`](./.github/workflows/release-main.yml) 发布前强校验双端 `git_head`、`version_label`、`version_code`、契约与 SHA-256 完全一致，并在**同一 GitHub Release 栏目**同步发布模块、客户端、统一 `release-manifest.json` 与统一 `SHA256SUMS`。
  - 修复 `ci-build-automerge.yml` 通过 `GITHUB_TOKEN` 自动合入 `ci-build` 后无法触发 `push` 事件的边界：合入后自动通过 `workflow_dispatch` 派发同步 Nightly 构建，并在 `release-nightly.yml` 中增加 `workflow_run` 与 Commit SHA 去重保护。

### Monorepo Workspace Isolation & CI/CD Branch Governance
- **严格隔离模块域与客户端域目录与工作流**：
  - 系统侧组件统一收拢至 [`zygisk-module/`](./zygisk-module/README.md)（`boot-guard`、`boot-chain`、`hideapi`、`loader`、`native-policy`、`transport-redesign`、`packaging`）；
  - 管理客户端核心层独立收拢至 [`manager-app/`](./manager-app/README.md)（`core-protocol` + 解耦协议夹具、`backup-migration`），暂缓 UI 迭代以等待独立 UI 现代化模板仓库完工；
  - 将原单一 `ci.yml` 拆分为互不混杂的 [`module-ci.yml`](./.github/workflows/module-ci.yml)、[`app-ci.yml`](./.github/workflows/app-ci.yml)、[`docs-ci.yml`](./.github/workflows/docs-ci.yml)，并由 [`ci-gate.yml`](./.github/workflows/ci-gate.yml) 按变更路径按需触发并聚合为统一必选状态 **`CI Gate`**。
- **双轨发布与分支保护策略（`ci-build` Nightly vs `main` Stable）**：
  - 默认分支迁移为 `main`（受保护，**严禁自动合并**），配套 [`release-main.yml`](./.github/workflows/release-main.yml) 仅在 `main` 上通过人工 `v*.*.*` Tag 或 `workflow_dispatch` 执行 Draft-First 正式发布；
  - 新增 `ci-build` 集成分支，配套 [`ci-build-automerge.yml`](./.github/workflows/ci-build-automerge.yml)（短生命分支 `feat/**`、`fix/**`、`chore/**`、`dev/**`、`ci/**`、`docs/**` 自动提 PR 至 `ci-build` 并在 `CI Gate` 全绿后自动 Squash 合并与删除分支）及 [`release-nightly.yml`](./.github/workflows/release-nightly.yml) 滚动构建 `nightly` Pre-release。

### Documentation & Repository Standards
- 参照 `FocusWeave-Xposed` 双语工程规范重构文档体系：
  - 将根目录 [`README.md`](./README.md) 升级为中文主门户，并新增 1:1 英文镜像 [`README_EN.md`](./README_EN.md)；
  - 新建严格分离的 [`docs/zh/`](./docs/zh/) 与 [`docs/en/`](./docs/en/) 1:1 双语详尽文档目录（`USER_GUIDE.md`、`ARCHITECTURE.md`、`COMPATIBILITY.md`、`DEVELOPMENT.md`、`ROADMAP.md`）；
  - 新增 [`tools/verify_docs.py`](./tools/verify_docs.py) 文档链接与双语镜像对称性门禁，并接入 [`docs-ci.yml`](./.github/workflows/docs-ci.yml)。

---

## [v0.8-universal] - 2026-12-06

### Unified Single-Package Architecture & Universal SDK 32–36 Support
- **单包统一化（Boot Guard + Zygisk Loader 合一）**：
  - 将 Boot Guard v1（`guard-arm64-v8a` / `guard-x86_64`、`common.sh`、`post-fs-data.sh`、`service.sh`、`uninstall.sh`）与双架构 Zygisk 加载器整合为单一模块包 `IFW-Enhance-Universal-SDK32-36-v0.8.zip`（保留 `id=intent_startup_observer`）；
  - 修复升级安装期检测 `state.bin`（避免误判 `state.json` 重复初始化），完整保留既有状态与 `READ_ONLY_SAFE` 锁存，并自动标记旧版独立 `intent_readonly_guard` 为 `disable` + `remove` 实现无感迁移；
  - `boot-chain/module/service.sh` 移除外部 `awk` 依赖，改为纯 POSIX `sh` PID 解析，兼容缺少 `awk` 的 Android 12–14 ROM。
- **零硬编码动态 ART 解析器（SDK 32–36）**：
  - 重写 `production-adapter/repaired-loader/cpp/art_backend.c`，彻底移除单机型 `libart.so` Build ID、`SYM_INDEX`、`SLOT_OFFSET` 与 `known[5][3]` 静态偏移表；
  - 改为运行时通过 fault-safe `read_mem()` 解析内存映射 `libart.so` 的 `PT_DYNAMIC`（`DT_GNU_HASH` 优先、`DT_HASH` 兜底）并经 `dladdr()` 交叉校验 `SetTableOverride` 与 `GetFunctionTable(bool)`；
  - 通过只读 `GetFunctionTable(false)` vs `GetFunctionTable(true)` 数学等价强制保持 `PLAIN_ART_JNI` 且 `table_override_ == NULL` 安全门禁，并校验 16 个关键 JNI 槽位位于可执行段；通过 API 34 与 API 36 三份真实 `libart.so` ELF64 离线解析验证。
- **SDK 32–36 业务层与 Binder 加固**：
  - `Firewall.java` 的 `this$0` 改为继承链层级查找（兼容 OEM 子类化 AMS `LocalService`），`Proxy.java` / `ServerProxy.java` 补齐空指针防御；`binder.c` 保持 `TRANSACTION_queryIntentActivities` 必选并对可选事务码做容错降级。
- **开源仓库重构与云端 CI**：
  - 公开仓库重命名为 `Skydomainedge/Zygisk-App-IFW-Enhance-Next`，推送纯净零敏感源码与 4 份冻结接口契约，接入 `.github/workflows/ci.yml` 全绿 Host CI。

---

## [v0.7-pjz110-scoped] - 2026-12-06

### Core Runtime Fixes & Physical Android 16 Verification
- **SELinux Enforcing Root Companion IPC**：在 `guard_gate.c` 与 `main_zygisk.cpp` 引入认证 Zygisk Root Companion（`SO_PEERCRED`、16B nonce、`boot_id`、`O_NOFOLLOW`、双端 SHA-256），解决 `u:r:zygote:s0` 下 `/data/adb` 访问拒绝与 `MSG_CTRUNC`。
- **关键底层缺陷修复**：
  - 修复 `art_backend.c` 在 `x86_64` 上 `syscall(SYS_process_vm_readv, ...)` 第 7 参数高位脏值导致的 `EINVAL`；
  - 放宽 `binder.c` 同步 IPC flags 白名单至 `0x10 | 0x02 | 0x20`（适配 Android 16 `0x12`，继续拒绝 `TF_ONE_WAY`）；
  - 彻底清除 `kr328.magic` 接口暴露与 `clearCallingIdentity` 副作用。
- **双端验收**：完成 OnePlus PJZ110（Android 16, `arm64-v8a`, SELinux Enforcing）实机冷启、`zygisk-sui` / LSPosed 共存、Duck Detector 静置前后零新增风险对照、实时 PMS 过滤与全局 BakaSU `35304/6` + Zygisk Next `1.5.3` + LSPosed `v2.2.2-7954` A/B 虚拟平台全流程验收。

---

## [Upstream Baseline · v22TIW] - 2023-11-04

- 上游基线提交 `157743a430`（[TigerBeanst/Riru-IFWEnhance-TIW](https://github.com/TigerBeanst/Riru-IFWEnhance-TIW)）：基于 Riru / Zygisk `ZygoteLoader` 与 `MagicLibrary` 的原始 TIW 特别版 Intent Firewall 增强模块。
