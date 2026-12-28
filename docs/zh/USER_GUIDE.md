# 使用指南与排障手册

**简体中文** · [English](../en/USER_GUIDE.md) · [返回首页](../../README.md)

本手册涵盖 **IFW Enhance Next（`v0.8-universal`）** 的单包安装、旧版双模块平滑迁移、运行态核查以及 Boot Guard `READ_ONLY_SAFE` 熔断后的安全恢复流程。

---

## 1. 环境前提

- **Android 版本**：Android 12L–16（API 32–36），64 位 `arm64-v8a` 真机或 `x86_64` 虚拟测试平台。
- **Root 与 Zygisk 框架**：BakaSU / KernelSU / APatch / Magisk，且已正常启用 Zygisk（Zygisk Next / ReZygisk / Magisk Zygisk）。
- **权限边界**：全程运行在标准 **SELinux Enforcing** 模式，**不需要**关闭 SELinux 或放宽 `/data/adb` 权限。

---

## 2. 单包安装与旧版双模块升级迁移

### 2.1 全新安装
1. **从同一 Release 栏目配对下载**：请始终在同一个 GitHub Release（同一 Nightly 或同一 `v*.*.*` 正式版）下成套下载模块与客户端产物（可用同栏目 `SHA256SUMS` 与 `release-manifest.json` 核验），**切勿混用不同版本的模块与客户端**。
2. 在 BakaSU / KernelSU / Magisk 管理器中选择刷入 `IFW-Enhance-Universal-SDK32-36-<version>.zip`（单包已内置 Boot Guard v1 与双架构 Zygisk 加载器，**无需再刷独立的 Boot Guard ZIP**）。
2. 安装脚本 `customize.sh` 会自动执行：
   - 校验 Android SDK 版本（低于 API 32 fail-closed 中止，高于 API 36 输出告警并由运行期门禁把关）；
   - 识别 64 位架构（`arm64-v8a` 或 `x86_64`），逐一校验 `.so`、`guard` 与 `classes.dex` 的 SHA-256，并删除冗余架构二进制；
   - 部署 `/data/adb/intent-tools-boot-guard/bin/guard`（权限 `0700`）与 `status` 软链；
   - 仅当 `/data/adb/intent-tools-boot-guard/state/state.bin` 不存在时执行首次 `guard init --protocol 1`。
3. **重启设备**，等待开机完成后静置约 15–30 秒，让 `service.sh` 完成两次连续稳定观测并自动收敛 Boot Guard 状态。

### 2.2 从旧版双模块（`v0.7`）平滑升级
若设备此前同时安装了 `intent_readonly_guard` 与 `intent_startup_observer`：
- **直接刷入 `IFW-Enhance-Universal-SDK32-36-v0.8.zip` 即可**，无需手动提前卸载；
- 安装脚本检测到既有 `state.bin` 后会完整保留其历史与世代计数（**绝不会自动清空 `SAFE` 锁存**）；
- 同时自动为旧版 `/data/adb/modules/intent_readonly_guard` 写入 `disable` 与 `remove` 标记，下次重启后由 Root 框架自动清理，彻底收敛为单一模块。

---

## 3. 运行态核查清单

### 3.1 检查 Boot Guard 状态
```sh
su -c "/data/adb/intent-tools-boot-guard/bin/status --protocol 1"
```
健康收敛后的关键字段：
- `"guard_verified": true`
- `"state": "READ_ONLY_PRODUCTION_BLOCKED"`（非 `READ_ONLY_SAFE`）
- `"pending": false` 且 `"pending_count": 0`

> 注：CLI 输出中的 `"hook_active": false` 与 `"table_writes": false` **仅描述 `guard` 可执行文件本身的能力范围**（见 `"capability_scope": "THIS_EXECUTABLE_ONLY_NOT_SYSTEM_GLOBAL"`），不代表全局 PMS 拦截未激活。

### 3.2 检查动态 ART 门禁与 Binder 拦截器日志
```sh
su -c "logcat -b all -d | grep -E 'IntentProduction|IFWEnhance'"
```
正常启动的关键日志序列：
1. `IntentProduction: guard_pre allowed=1 ...`
2. `IntentProduction: art_gate accepted=1 stage=OK mode=DYNAMIC_SDK32_36 build_id=<hex> ...`
3. `IntentProduction: art_publish returned=1 mode=DYNAMIC_SDK32_36 ...`
4. `IntentProduction: binder_init codes=3 ...`
5. `IFWEnhance: Binder interceptor installed`
6. 首次查询触发后：`IFWEnhance: IntentFirewall of ActivityManagerService: ...`

---

## 4. `READ_ONLY_SAFE` 熔断排查与人工恢复

当设备连续 **3 次启动** 均未通过 `service.sh` 稳定观测时，Boot Guard 会自动锁存 `READ_ONLY_SAFE`：
- **行为表现**：`guard_pre` 返回 `allowed=0 reason=READ_ONLY_SAFE`，跳过全部 ART/Binder 发布，保障设备安全进桌面；管理端写门禁同步阻断 `/data/system/ifw/` 写入。
- **排查原因**：检查 `/data/adb/modules/intent_startup_observer/runtime/` 下最近一次启动的 `*-begin/` 与 `*-observe/` 回执日志，确认是否存在 ROM 异常重启或系统服务超时。
- **确认安全后的人工解除命令**：
  ```sh
  su -c "/data/adb/intent-tools-boot-guard/bin/guard reset --protocol 1 --confirm-operator"
  ```
  执行后会写入不可覆盖的审计文件 `reset-<generation>.json`，将状态置为 `pending=1`，随后**正常重启一次**待 `service.sh` 收敛至 `pending=false` 即可恢复。

---

## 5. 常见故障排障

| 现象 | 常见原因 | 排查与处理 |
| --- | --- | --- |
| `art_gate accepted=0 stage=OVERRIDE_ZERO_CHECK` | 另一 Zygisk 模块更早修改了 `JNIEnvExt::table_override_` | 检查已启用 Zygisk 模块列表；模块已 fail-closed 拒载避免冲突 |
| `art_gate accepted=0 stage=PLAIN_ART_JNI_MATCH` | 系统启用了 `CheckJNI`（常见于 debug ROM） | `CheckJNI` 环境禁止覆写 JNI 表，保持安全降级 |
| `guard_pre allowed=0 reason=CURRENT_BOOT_MISMATCH` | `post-fs-data.sh` 未在本次开机运行 | 检查 Zygisk / Root 框架是否处于安全模式或模块被禁用 |
| `guard_pre allowed=0 reason=COMPANION_CONNECT_FAILED` | Zygisk Companion 进程未就绪 | 确认 Zygisk 实现正常激活且模块目录下 `zygisk/<abi>.so` 权限为 `0755` |
| 规则写入 `/data/system/ifw/` 后似乎未生效 | 规则文件名/XML 语法异常，或调用方为 `root`/`shell`（自动放行） | 检查 `logcat | grep IntentFirewall` 是否输出 `Read new rules`，并使用普通应用 UID 测试 |
