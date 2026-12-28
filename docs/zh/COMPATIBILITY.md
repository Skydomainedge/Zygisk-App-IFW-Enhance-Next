# 兼容性与验证边界

**简体中文** · [English](../en/COMPATIBILITY.md) · [返回首页](../../README.md)

本文档如实区分**离线静态/ELF 验证**、**A/B 虚拟机闭环实测**与**物理真机验收**三类证据，绝不以宿主机测试替代真机结论。

---

## 1. Android SDK 与架构适配矩阵

| Android 版本 / API | 架构 | ART 动态符号 | PMS Flags 签名 | Boot Guard 生命周期 | 验证级别 |
| --- | --- | --- | --- | --- | --- |
| **Android 16 (API 36)** | `arm64-v8a` | 已验证真实 PJZ110 `libart.so` ELF64 | `long` | 零 `awk` POSIX `sh` | `v0.7` 同源链路物理机全量验收通过；`v0.8` 统一单包物理机升级待回归 |
| **Android 16 (API 36)** | `x86_64` | 已验证真实 Google Guest `libart.so` ELF64 | `long` | 零 `awk` POSIX `sh` | **`v0.8` 单包端到端 VM 实测通过**（首刷 + 冷启 + LSPosed 共存 + PMS 过滤 + 旧版双模块迁移） |
| **Android 15 (API 35)** | `arm64-v8a` / `x86_64` | 动态 `DT_GNU_HASH` / `DT_HASH` | `long` | 零 `awk` POSIX `sh` | 离线编译与 freestanding API 35 核验通过；**真机待测** |
| **Android 14 (API 34)** | `arm64-v8a` / `x86_64` | 已验证真实 Google Play `x86_64` `libart.so` ELF64 | `long` | 零 `awk` POSIX `sh` | 真实 ELF64 解析通过；**真机待测** |
| **Android 13 (API 33)** | `arm64-v8a` / `x86_64` | 动态 `DT_GNU_HASH` / `DT_HASH` | `long` | 零 `awk` POSIX `sh` | 离线编译与 `ServerProxy` `long` 契约通过；**真机待测** |
| **Android 12L (API 32)** | `arm64-v8a` / `x86_64` | 动态 `DT_GNU_HASH` / `DT_HASH` | `int` | 零 `awk` POSIX `sh` | API 32 目标链接、`--min-api 32` DEX 与 `ServerProxy` `int` 契约通过；**真机待测** |
| **Android 12 及以下 (≤31)** | — | — | — | — | **明确不支持**（`customize.sh` 低于 API 32 fail-closed 拦截） |
| **Android 17+ (≥37)** | — | 运行期动态尝试（fail-closed） | 未核验 | — | **未宣称支持**（安装期告警） |

---

## 2. 已完成的实证摘要

### 2.1 真实 `libart.so` ELF64 离线解析验证（同一套无偏移 `art_backend.c`）
| 来源镜像 | 架构 / API | GNU Build ID | 解析到的 `SetTableOverride` | 解析到的 `GetFunctionTable` |
| --- | --- | --- | --- | --- |
| OnePlus PJZ110 ColorOS | `arm64-v8a` / API 36 | `1e79d1cc6407955add96712f4f18fe0f` | `0xac1338` | `0xac0944` |
| Google Guest Emulator | `x86_64` / API 36 | `108a321dc93c20580e74b855c407e975` | `0x686c60` | `0x685e20` |
| Google Play Emulator | `x86_64` / API 34 | `b6dc79e02101ea00827a35a55ab6597a` | `0x5f6090` | `0x5f5320` |

### 2.2 全局 A/B 虚拟平台 `v0.8` 单包端到端实测
- **环境**：Android 16 (`x86_64`, SELinux Enforcing) + BakaSU `v4.2.0-rc3 (35304/6)` + Zygisk Next `1.5.3 (880)` + LSPosed `v2.2.2 (7954)`。
- **首刷单包**：仅通过 `ksud module install` 刷入 1 个 `IFW-Enhance-Universal-SDK32-36-v0.8.zip` → 自动裁剪 `arm64-v8a` 并初始化 Boot Guard → 冷重启 → Boot Guard 收敛至 `pending=false, gen=3` → `art_gate accepted=1 stage=OK mode=DYNAMIC_SDK32_36` → `art_publish returned=1` → `binder_init codes=3` → `Binder interceptor installed` → `LSPosedService: version 2.2.2 (7954)` 共存正常 → 实时 PMS 握手过滤为 `[]`（shell 可见 `ModuleAvailable`）、`kr328.magic` 抛出 `SecurityException`、`8×10` 并发一致、0 tombstones、0 kernel panic。
- **旧版双模块平滑迁移**：注入模拟旧版 `intent_readonly_guard` 后重刷单包 → 保留既有 `state.bin` → 重启后旧模块彻底清除（`legacy_removed: true`），Boot Guard 收敛至 `gen=5, pending=false`，PMS 拦截持续生效。

### 2.3 物理真机（OnePlus PJZ110, Android 16 `arm64-v8a`）基线验收（`v0.7` 同源核心）
- SELinux Enforcing 下完成冷重启、`zygisk-sui` 链式共存、`LSPosed` 共存、普通应用 UID 真实 PMS 浏览器/文本/分享列表过滤、静置 90s+ 后 Duck Detector 风险项与基线 100% 持平（零新增检测、零 `kr328.magic`）。

---

## 3. OEM 与共存已知限制（待后续实测覆盖）

1. **多 Zygisk 模块 `table_override_` 顺序敏感性**：
   - `art_backend.c` 严格要求发布时 `table_override_ == NULL`。当本模块先于 `zygisk-sui` 发布时（已实测于 PJZ110）两者可安全链式共存；若其他 Zygisk 模块更早写入 `table_override_`，本模块将主动 fail-closed 拒载。协作链策略已列入 [演进路线图](./ROADMAP.md)。
2. **深度魔改 ROM 的 `IntentFirewall` 反射路径**：
   - `Firewall.java` 已升级为通过 `getDeclaredFieldHierarchy` 沿继承链查找 `this$0` 与 `mIntentFirewall`，但若某些厂商彻底重命名或拆解了 `ActivityManagerService.mIntentFirewall`，过滤将自动透传降级并在 logcat 记录异常。
3. **32 位纯 `armeabi-v7a` 设备**：
   - 本模块仅支持 64 位 `arm64-v8a` 与 `x86_64`，`customize.sh` 会在 32 位设备上 fail-closed 中止安装。
