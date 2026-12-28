# Changelog

本文件记录 **IFW Enhance Next（`Zygisk-App-IFW-Enhance-Next`）** 的主要版本演进与关键里程碑。

---

## [Unreleased]

### Documentation & Repository Standards
- 参照 `FocusWeave-Xposed` 双语工程规范重构文档体系：
  - 将根目录 [`README.md`](./README.md) 升级为中文主门户，并新增 1:1 英文镜像 [`README_EN.md`](./README_EN.md)；
  - 新建严格分离的 [`docs/zh/`](./docs/zh/) 与 [`docs/en/`](./docs/en/) 1:1 双语详尽文档目录（`USER_GUIDE.md`、`ARCHITECTURE.md`、`COMPATIBILITY.md`、`DEVELOPMENT.md`、`ROADMAP.md`）；
  - 新增 [`tools/verify_docs.py`](./tools/verify_docs.py) 文档链接与双语镜像对称性门禁，并接入 [`.github/workflows/ci.yml`](./.github/workflows/ci.yml)。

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
