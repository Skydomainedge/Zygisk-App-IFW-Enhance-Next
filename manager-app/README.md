# Manager App Workspace (`manager-app/`)

本目录为 **IFW Enhance Next 管理客户端** 的独立工作区，与 [`../zygisk-module/`](../zygisk-module/) 在目录结构与 CI 工作流（[`.github/workflows/app-ci.yml`](../.github/workflows/app-ci.yml)）上完全解耦隔离。

## 当前状态（UI 模板待接入）
- **UI 层暂缓迭代**：待独立 UI 现代化开发模板仓库完工后，将在此目录下以干净 Gradle / Kotlin / Jetpack Compose / Material 3 工程接入 UI 层，避免提前引入临时的混合样板代码。
- **已就绪且独立可测的核心底座**：
  - `core-protocol/`：三层分离状态协议（`Protocol.java`）、受限 Root 执行器（`RootClient.java`）、写门禁（`Safety.java`）、IFW XML 读写桥（`IfwRulesBridge.java`）与解耦后的 Boot Guard v1 协议夹具（`fixtures/guard-protocol-v1-samples.json`）。
  - `backup-migration/`：严格 JSON 备份解析/验证器（`StrictBackup.java` + 25 项边界夹具）。
- **跨领域契约**：所有与 Zygisk 模块的交互严格受 [`../contracts/`](../contracts/) 约束，零反向源码导入。

## 独立自测命令
```sh
python3 manager-app/core-protocol/test-manager-protocol.py --host-only
python3 manager-app/backup-migration/build.py --host-only
```
