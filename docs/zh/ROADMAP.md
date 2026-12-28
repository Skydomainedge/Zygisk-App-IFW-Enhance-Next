# 演进路线图（Roadmap）

**简体中文** · [English](../en/ROADMAP.md) · [返回首页](../../README.md)

本路线图记录 **IFW Enhance Next** 的已完成里程碑与面向 `v1.0` 的分优先级演进规划；详细技术蓝图请同步参阅 [`NEXT-GEN-ARCHITECTURE.md`](../../NEXT-GEN-ARCHITECTURE.md)。

---

## 已完成里程碑

- **基线修复与真机验证（`v0.7-pjz110-scoped`）**：
  - 认证 Zygisk Root Companion IPC（解决 `u:r:zygote:s0` `/data/adb` 访问与 `MSG_CTRUNC`）；
  - `x86_64` 64 位 `syscall` ABI 修复与 Android 16 同步 Binder Flags（`0x12`）适配；
  - 彻底清除 `kr328.magic` 暴露；OnePlus PJZ110（Android 16 SELinux Enforcing）真机全链路与 Duck Detector 静置对照通过。
- **单包合一与通用 SDK 32–36（`v0.8-universal`）**：
  - 零硬编码动态 ELF64 `DT_GNU_HASH`/`DT_HASH` + `GetFunctionTable(bool)` ART 安全门禁；
  - Boot Guard v1（零 `awk` POSIX `service.sh`）+ 双架构 Zygisk 加载器统一单包 + 旧版双模块平滑迁移；
  - 冻结 4 份下一代契约（`contracts/`），建立纯净开源仓库、全绿 GitHub Actions Host CI 与中英 1:1 双语文档体系。

---

## 后续优先级规划

### P0 · 跨 SDK 实机回归与云端 Release 流水线
- [ ] 在物理 OnePlus PJZ110（Android 16）上完成 `v0.8` 统一单包升级回归（验证旧版双模块自动接管、冷启收敛、Duck Detector 与 ShareBox 实测）。
- [ ] 补齐 Android 12L / 13 / 14 / 15（API 32–35）多 OEM 机型实测矩阵与反馈收集。
- [ ] 新增 GitHub Actions Tag Release 工作流，支持云端自动交叉编译 `IFW-Enhance-Universal-SDK32-36-*.zip` 并附带 `SHA256SUMS` 与构建回执（Draft-First）。

### P1 · 全新开源 Manager App（Kotlin + Jetpack Compose + Material 3）
- [x] 冻结前端架构契约与生命周期管理规范（[`contracts/frontend-architecture-contract.md`](../../contracts/frontend-architecture-contract.md)、[`contracts/frontend-lifecycle-spec.json`](../../contracts/frontend-lifecycle-spec.json) 与 [前端契约手册](./FRONTEND_CONTRACT.md)），明确视觉样式委托给外部 M3E 模板仓库、四级并发边界、五层解耦、进程重建恢复与 UI 运行稳定性门禁。
- [ ] 彻底取代历史 smali 重打包客户端，待外部 UI 现代化模板完工后基于 [`contracts/manager-status-contract.md`](../../contracts/manager-status-contract.md) 与 `manager-app/` 落地全新开源管理 App：
  - Dynamic Color（Monet）、自适应明暗主题、Edge-to-Edge 与 Android 16 预测返回手势；
  - 独立三层实时状态看板（Boot Guard 世代/熔断与受控引导重置、模块变体/旁路红旗、实时 PMS 握手与规则计数）；
  - 按应用名/包名/分类（`Send / Multi / View / Text / Browser`）与已安装/已卸载分栏检索，保留未安装应用历史规则不静默丢失；
  - 应用前规则 Diff 预览、**排序确定性 IFW XML 写入**（使不同设备生成的 XML 逐字节一致）；
  - 兼容历史 `TigerInTheWall` / `RnIntentClean` 437+ 备份的 Schema v2 SAF 导入导出与哈希链审计查看器。

### P2 · 协作式多 Zygisk 链与现代化 Gradle / CMake 单仓
- [ ] 评估当其他可信 Zygisk 模块先于本模块设置 `table_override_` 时的安全协作链策略（继续坚持零 `kr328.magic` 与 `PLAIN_ART_JNI` 完整性）。
- [ ] 将 `app/`、`core-protocol/`、`module-native/`（CMake + NDK）、`module-dex/` 与 `packaging/` 收拢为统一 Gradle 8.x + AGP 8.x + CMake/Ninja 单仓，打通「宿主机单测 → 便携式 BakaSU/LSPosed A/B VM 回归 → 云端签名发版」三层自动化门禁。
