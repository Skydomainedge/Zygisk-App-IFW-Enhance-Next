# 架构与安全设计

**简体中文** · [English](../en/ARCHITECTURE.md) · [返回首页](../../README.md)

本文档说明 **IFW Enhance Next** 的核心安全不变量、动态 SDK 32–36 ART 解析机制、SELinux Enforcing Root Companion 协议、Binder 定向同步路由以及 Boot Guard v1 状态机。完整机器可读契约位于 [`contracts/`](../../contracts/)。

---

## 1. 安全红线与设计原则

1. **绝不削弱系统安全边界**：始终运行于 **SELinux Enforcing**，绝不 `setenforce 0`、绝不 `chmod 777`、绝不放宽 `/data/adb` 权限。
2. **Fail-Closed 优先于强行注入**：任意阶段（Companion 鉴权、Guard 状态、ELF 解析、ART 门禁、Binder 事务码查找、DEX 加载）出现异常或契约失配，均安全中止并保持 `published=0`，绝不导致 `system_server` 崩溃或卡米。
3. **最小暴露面（零 `kr328.magic` 残留）**：不向 `IPackageManager` 注入自定义接口描述符或 `queryLocalInterface("kr328.magic")` 魔数，不劫持 `dump`、`shell`、`oneway`、`root`/`shell` 调用，也不调用 `Binder.clearCallingIdentity()` 篡改调用方身份。

---

## 2. 认证 Zygisk Root Companion IPC（`guard_gate.c`）

### 为什么需要 Root Companion
在 `preServerSpecialize` 阶段，虽然进程 `euid == 0`，但其 SELinux 域仍为 `u:r:zygote:s0`：
- SELinux 明确拒绝 `zygote` 对 `/data/adb`（`adb_data_file`）执行 `search` / `open`；
- 经 `SCM_RIGHTS` 跨进程传递 `/data/adb` 目录文件描述符在现代内核的 `security_file_receive` 检查中会被拦截并触发 `MSG_CTRUNC`。

### 协议保障（详见 [`contracts/companion-ipc-protocol.md`](../../contracts/companion-ipc-protocol.md)）
- **对端身份校验**：Companion 服务端调用 `getsockopt(fd, SOL_SOCKET, SO_PEERCRED, ...)` 强制要求 `uid == 0 && gid == 0 && pid > 1`。
- **防重放与有界 I/O**：双方均设置 2 秒 `SO_RCVTIMEO` / `SO_SNDTIMEO`；客户端附带 16 字节 `/dev/urandom` nonce 与当前 `/proc/sys/kernel/random/boot_id`，服务端核对 `boot_id` 一致性并原样回显 nonce。
- **编译期固定路径 + `O_NOFOLLOW`**：客户端**不能**传入任何路径或文件描述符；服务端逐级以 `openat(..., O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC)` 打开固定状态目录与模块目录，校验属主与模式（状态目录严格 `0700`，状态文件严格 `0600` 且 `st_nlink == 1`）。
- **双端流式 SHA-256**：校验 Guard v1 非 `READ_ONLY_SAFE` 后，流式传输 `module.prop` 与 `classes.dex` 并附带摘要；客户端校验哈希无误后执行 `mprotect(..., PROT_READ)` 锁为只读内存映射。

---

## 3. 零硬编码动态 SDK 32–36 ART 门禁（`art_backend.c`）

旧版方案依赖单机型 `libart.so` GNU Build ID 与静态符号/槽位偏移表；`v0.8` 将其彻底升级为运行时通用解析：

1. **Fault-Safe 内存读取**：所有对进程映像与 ELF 结构的探测均经过 `read_mem()`（`syscall(SYS_process_vm_readv, ...)` 全 64 位 `long` 参数避免 `x86_64` 第 7 参数高位脏值，失败遇 `ENOSYS`/`EPERM`/`EACCES` 自动降级为无阻塞 `pipe2` 读写校验），杜绝空指针或越界映射引发的 `SIGSEGV`。
2. **定位 `libart.so` 映像**：优先通过 `dl_iterate_phdr()` 匹配 `/apex/com.android.art{,@ver,.release,.debug}/lib64/libart.so` 或 `/system/lib64/libart.so`，若失败则从 `*env` 经 `dladdr()` 回溯并校验 `Elf64_Ehdr`。
3. **解析 `PT_DYNAMIC` 动态符号表**：优先走 `DT_GNU_HASH`（Bloom 过滤 + 链步数上限 4096 防坏链死循环），兜底走 `DT_HASH`，动态解析两个 AOSP 稳定导出符号并执行 `dladdr()` 地址/名称双向一致验证：
   - `_ZN3art9JNIEnvExt16SetTableOverrideEPK18JNINativeInterface`
   - `_ZN3art9JNIEnvExt16GetFunctionTableEb`
4. **数学等价的 `PLAIN_ART_JNI` + `table_override_ == NULL` 证明**：
   - 在 ART 源码（`art/runtime/jni/jni_env_ext.cc`）中：
     ```cpp
     const JNINativeInterface* JNIEnvExt::GetFunctionTable(bool check_jni) {
       const JNINativeInterface* override = JNIEnvExt::table_override_;
       if (override != nullptr) return override;
       return check_jni ? GetCheckJniNativeInterface() : GetJniNativeInterface();
     }
     ```
   - 因此依次调用只读的 `plain_tbl = GetFunctionTable(false)` 与 `check_tbl = GetFunctionTable(true)`：
     - 若 `plain_tbl == check_tbl`，则必有 `table_override_ != nullptr` → **立即 fail-closed 拒载**；
     - 若 `plain_tbl != check_tbl`，则数学等价证明 `table_override_ == nullptr`，且 `plain_tbl` 为真原生表、`check_tbl` 为 CheckJNI 表；
     - 校验 `plain_tbl` 与 `check_tbl` 均位于 `libart.so` 只读段、当前 `*env == plain_tbl`（自动排除 CheckJNI）、16 个关键 JNI 槽位位于 `libart.so` 可执行段（`PF_R|PF_X`）且 5 个对照槽位与 `check_tbl` 互异。
5. **发布前二次闸门**：`art_backend_publish()` 在调用 `set_override(&resident_table)` 前强制复核 `guard_gate_post()`（同次 `boot_id` 且距 pre 校验 ≤ 30 秒）、`GetFunctionTable(false) == art->original` 且 `GetFunctionTable(true) != art->original`，并附带 `memory_order_release` 栅栏。

---

## 4. 定向同步 PMS Binder 路由与业务 DEX（`binder.c` + `business-dex/`）

- **单点锁自由分发**：`binder.c` 覆写 `resident_table` 的 `CallBooleanMethod{,V,A}`，仅当同时满足：
  1. `method == Binder.execTransact(IJJI)Z`；
  2. 非重入（`_Thread_local int routing == 0`）且无待处理 JNI 异常；
  3. `obj` 为已注册的 `package`（`IPackageManager`）Binder；
  4. `code` 命中动态解析的 `TRANSACTION_queryIntentActivities` / `TRANSACTION_queryIntentActivityOptions` / `TRANSACTION_queryIntentServices`；
  5. `flags` 严格落入同步白名单 `0x10 | 0x02 | 0x20`（拒绝 `TF_ONE_WAY` 及未知位）；
  6. `Binder.getCallingUid()` 非 `0 (root)` 且非 `2000 (shell)`；
  才会将本次调用路由至代理 Binder；其余一切系统调用零分配直通原表。
- **Java 业务过滤层**：
  - `ServiceManagerProxy` 捕获 `addService("package", service)` 并通过 `BinderInterceptors.install` 仅注册 `IPackageManager`；
  - `Proxy` 保留 `int`（SDK 32）与 `long`（SDK 33–36）全套 6 个查询重载（`javap` 契约验证零 `l2i` 截断），对管理端自身的 `ACTION_PROCESS_TEXT + text/tigerinthewall` 握手返回空列表用于 Layer 3 活性探测，对普通应用调用 `AMS.mIntentFirewall` 的 `checkStartActivity` / `checkService` 过滤结果并始终在 `finally` 还原 `Intent` 原始 `component`/`package`。

---

## 5. Boot Guard v1 状态机（`boot-guard/` + `boot-chain/`）

- **持久化格式**（见 [`contracts/guard-protocol-v1.schema.json`](../../contracts/guard-protocol-v1.schema.json)）：4912 字节定长 `Envelope`（4880 字节 `State` + 32 字节 SHA-256），由独占/共享 `flock` 与原子 `renameat + fsync` 保护，拒绝符号链接、硬链接、FIFO、截断与越权权限。
- **防重放与零 `awk` 观测**：历史记录保留最多 128 个唯一 `boot_id` 防止回滚重放；`service.sh` 使用纯 POSIX `sh` 的 `while read` 解析 `ps -A -o PID,NAME` 获取 `system_server` PID，确保在无 `awk` 的 Android 12–14 ROM 上同样可靠收敛。

---

## 6. 管理客户端前端架构与生命周期契约（`manager-app/`）

- 前端架构与生命周期治理严格受 [`contracts/frontend-architecture-contract.md`](../../contracts/frontend-architecture-contract.md) 及机器可读预算 [`contracts/frontend-lifecycle-spec.json`](../../contracts/frontend-lifecycle-spec.json) 约束，详见双语专题手册 [前端架构契约与生命周期管理](./FRONTEND_CONTRACT.md)。
- 核心红线包括：视觉样式委托给外部 M3E 模板仓库（不硬编码样式令牌）、四级并发边界（R1 帧级草稿同步 / R2 事件驱动准实时 / A1 可取消异步 / A2 应用级不可中断原子写事务）、无闪烁状态机与 OEM SAF 进程被杀恢复、五层单向解耦（零 `zygisk-module/` 反向依赖、核心层无头化）及 UI 运行稳定性不变量。
