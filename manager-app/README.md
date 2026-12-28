# Manager App Workspace (`manager-app/`)

本目录为 **IFW Enhance Next 管理客户端** 的独立工作区，与 [`../zygisk-module/`](../zygisk-module/) 在目录结构与 CI/构建工作流（[`.github/workflows/app-ci.yml`](../.github/workflows/app-ci.yml)、[`.github/workflows/app-build.yml`](../.github/workflows/app-build.yml)）上完全解耦隔离。

## 当前状态（UI 模板待接入）
- **UI 层暂缓迭代**：待独立 UI 现代化开发模板仓库完工后，将在此目录下以干净 Gradle / Kotlin / Jetpack Compose / Material 3 工程接入 UI 层，避免提前引入临时的混合样板代码。
- **已就绪且独立可测的核心底座与同步发版打包器**：
  - `core-protocol/`：三层分离状态协议（`Protocol.java`）、受限 Root 执行器（`RootClient.java`）、写门禁（`Safety.java`）、IFW XML 读写桥（`IfwRulesBridge.java`）与解耦后的 Boot Guard v1 协议夹具（`fixtures/guard-protocol-v1-samples.json`）。
  - `backup-migration/`：严格 JSON 备份解析/验证器（`StrictBackup.java` + 25 项边界夹具）。
  - `packaging/build_app_release.py`：独立客户端发版打包器，读取 [`../contracts/release-train.json`](../contracts/release-train.json) 与 Zygisk 模块保持同一版本列车；当前自动打包经 `android-36` + `d8 --min-api 32` 校验的 `IFW-Enhance-Manager-Core-<version>.zip`，待 `manager-app/gradlew` 合入后将自动切换为 16 KB 对齐、支持签名指纹校验的 `IFW-Enhance-Manager-<version>.apk`，并在同一 GitHub Release 栏目与模块同步发布。
- **前端架构与生命周期冻结契约（M3E UI 模板接入准绳）**：
  - 规范性契约：[`../contracts/frontend-architecture-contract.md`](../contracts/frontend-architecture-contract.md) 与机器可读预算 [`../contracts/frontend-lifecycle-spec.json`](../contracts/frontend-lifecycle-spec.json)；
  - 中文/英文架构手册：[`../docs/zh/FRONTEND_CONTRACT.md`](../docs/zh/FRONTEND_CONTRACT.md) · [`../docs/en/FRONTEND_CONTRACT.md`](../docs/en/FRONTEND_CONTRACT.md)（视觉样式规范统一委托给外部 M3E 模板仓库，本契约聚焦 R1/R2/A1/A2 四级实时与异步边界、Application/ViewModel/STARTED 生命周期治理、五层解耦边界与 120Hz/零抖动 UI 运行稳定性）。
- **跨领域契约**：所有与 Zygisk 模块的交互严格受 [`../contracts/`](../contracts/) 约束，零反向源码导入。

## 独立自测命令
```sh
python3 manager-app/core-protocol/test-manager-protocol.py --host-only
python3 manager-app/backup-migration/build.py --host-only
python3 manager-app/packaging/build_app_release.py --host-only --out-dir /tmp/app-ci-dist
```
