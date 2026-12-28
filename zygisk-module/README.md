# Zygisk Module & Boot Guard Workspace (`zygisk-module/`)

本目录包含 **IFW Enhance Next** 全部系统侧组件（Zygisk 加载器、动态 SDK 32–36 ART 门禁、Root Companion、业务 DEX、Boot Guard v1 与单包打包器），与 [`../manager-app/`](../manager-app/) 目录及 CI/构建工作流（[`.github/workflows/module-ci.yml`](../.github/workflows/module-ci.yml)、[`.github/workflows/module-build.yml`](../.github/workflows/module-build.yml)）完全隔离，仅通过 [`../contracts/release-train.json`](../contracts/release-train.json) 在发版阶段与管理端锁定同一版本列车。

## 目录划分
- `boot-guard/`：原生 C Boot Guard v1 状态机 CLI 与 39 项宿主机安全夹具
- `boot-chain/`：统一模块 POSIX `sh` 生命周期脚本（零 `awk`）与 16 项 mock 测试
- `hideapi/`：仅编译期使用的 Android 隐藏 API stub
- `loader/`：原生 Zygisk 加载器（`repaired-loader/`）、Java 业务 DEX（`business-dex/`）与便携工具链解析器（`toolchain.py`）
- `native-policy/` & `transport-redesign/`：独立原生策略与传输层主机测试夹具
- `packaging/`：统一双架构（`arm64-v8a` + `x86_64`）单包构建脚本（`build_universal_module.py`）

## 独立自测与单包构建
```sh
# 宿主机全套测试（无需 Android SDK/NDK）
sudo -E python3 zygisk-module/boot-guard/build_c.py --host-only
sudo -E python3 zygisk-module/boot-chain/scripts/test_mock.py
sudo -E python3 zygisk-module/loader/rebuild-loader.py --host-only
bash zygisk-module/native-policy/run-tests.sh
python3 zygisk-module/transport-redesign/run.py

# 全量交叉编译单包 Fat Module（需 Android SDK + NDK + androidx.annotation）
sudo -E python3 zygisk-module/packaging/build_universal_module.py --build-all
```
