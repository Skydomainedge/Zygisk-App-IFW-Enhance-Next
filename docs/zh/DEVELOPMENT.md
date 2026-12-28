# 开发、构建与测试手册

**简体中文** · [English](../en/DEVELOPMENT.md) · [返回首页](../../README.md)

本手册提供 **IFW Enhance Next** 的宿主机单测流程、全量双架构（`arm64-v8a` + `x86_64`）单包交叉编译命令以及文档/隐私质量门禁说明。

---

## 1. 工具链环境变量约定（[`zygisk-module/loader/toolchain.py`](../../zygisk-module/loader/toolchain.py)）

脚本优先读取标准环境变量，不硬编码任何个人路径：

| 环境变量 | 用途 | 必需场景 |
| --- | --- | --- |
| `CLANG` / `CLANGXX` / `LLD` | LLVM/Clang 编译器与 LLD 链接器（自动回退 `clang-19` → `clang`） | 全部构建 |
| `JAVA_HOME` | JDK 17/21 安装根目录（自动回退 `PATH` 中 `javac`） | 全部构建 |
| `ANDROID_SDK_ROOT` / `ANDROID_HOME` | Android SDK 根目录（含 `platforms/android-36/android.jar` 与 `build-tools/*/lib/d8.jar`） | 全量交叉编译 / DEX 构建 |
| `ANDROID_NDK_HOME` / `NDK_SYSROOT` | Android NDK r27+ 路径或直接指定 `sysroot` | 全量交叉编译 `.so` / `guard` |
| `ANDROID_ANNOTATION_JAR` | `androidx.annotation:annotation-jvm` JAR 路径（自动回退 `$GRADLE_USER_HOME` 缓存） | 构建 `classes.dex` |

---

## 2. 域隔离宿主机快速测试门禁（无需 Android SDK/NDK）

以下全部命令分别对应独立工作流 [`docs-ci.yml`](../../.github/workflows/docs-ci.yml)、[`module-ci.yml`](../../.github/workflows/module-ci.yml) 与 [`app-ci.yml`](../../.github/workflows/app-ci.yml)（由 [`ci-gate.yml`](../../.github/workflows/ci-gate.yml) 统一调度）：

```sh
# 1. Docs CI：文档双语 1:1 镜像、链接校验、同步发版校验与前端契约一致性校验
python3 tools/verify_docs.py
python3 tools/test_paired_release.py
python3 tools/test_frontend_contract.py

# 2. Module CI：Zygisk 模块与 Boot Guard 宿主机测试（与 manager-app 完全隔离）
sudo -E python3 zygisk-module/boot-guard/build_c.py --host-only
for s in zygisk-module/boot-chain/module/*.sh; do sh -n "$s"; done
! grep -q 'awk ' zygisk-module/boot-chain/module/service.sh
sudo -E python3 zygisk-module/boot-chain/scripts/test_mock.py
sudo -E python3 zygisk-module/loader/rebuild-loader.py --host-only
bash zygisk-module/native-policy/run-tests.sh
python3 zygisk-module/transport-redesign/run.py

# 3. App CI：Manager App 核心协议（89+14 项）、严格 JSON 备份（25 项）与独立打包器自测
python3 manager-app/core-protocol/test-manager-protocol.py --host-only
python3 manager-app/backup-migration/build.py --host-only
python3 manager-app/packaging/build_app_release.py --host-only --out-dir /tmp/app-ci-dist
```

若本机备有离线提取的 `libart.so` 样本，还可直接对动态解析器做真实 ELF64 校验：
```sh
clang -std=c11 -Wall -Wextra -Werror -DJNINativeInterface=JNINativeInterface_ \
  -I"$JAVA_HOME/include" -I"$JAVA_HOME/include/linux" \
  zygisk-module/loader/repaired-loader/test-art-backend.c -o /tmp/test-art-backend
/tmp/test-art-backend /path/to/libart.so 0 0
```

---

## 3. 构建统一双架构单包（`IFW-Enhance-Universal-SDK32-36-*.zip`）

配置好 `ANDROID_SDK_ROOT`、`ANDROID_NDK_HOME`（或 `NDK_SYSROOT`）与 `ANDROID_ANNOTATION_JAR` 后执行：

```sh
sudo -E python3 zygisk-module/packaging/build_universal_module.py --build-all
```

脚本会自动串联以下步骤：
1. 编译并自测 `zygisk-module/boot-guard`（`arm64-v8a` 与 `x86_64`，API 26 PIE，`-z max-page-size=16384`）；
2. 编译并自测 `zygisk-module/loader`（`arm64-v8a` 与 `x86_64`，API 32 `.so`，`-z max-page-size=16384 -z relro -z now`）及 `business-dex`（`--min-api 32`，含 `ServerProxy` 契约与 `TestLoader`）；
3. 校验 `arm64-v8a` 与 `x86_64` 生成的 `classes.dex` 逐字节一致；
4. 合成确定性单包 ZIP 并强制校验 LF 行尾、零 `awk`、内嵌 SHA-256，产出：
   - `zygisk-module/dist/IFW-Enhance-Universal-SDK32-36-v0.8.zip`
   - `zygisk-module/dist/build-receipt.json`
   - `zygisk-module/dist/SHA256SUMS`

---

## 4. 分支治理与模块/App 同栏目同步发版（`ci-build` Nightly vs `main` Stable）

- **唯一配对契约源**：[`contracts/release-train.json`](../../contracts/release-train.json) 锁定跨领域 `module_id`、`guard_protocol_version`、SDK 范围与握手常量；`zygisk-module/packaging/build_universal_module.py` 与 `manager-app/packaging/build_app_release.py` 仅读取该契约，彼此目录零交叉引用。
- **域隔离可复用构建工作流**：
  - [`module-build.yml`](../../.github/workflows/module-build.yml)：仅构建 `zygisk-module/` 双架构 Fat Module ZIP 与 `module-receipt.json`（不接触签名密钥与客户端源码）；
  - [`app-build.yml`](../../.github/workflows/app-build.yml)：仅构建 `manager-app/` 与 `app-receipt.json`（在 UI 模板合入前自动产出版本锁定的 `IFW-Enhance-Manager-Core-*.zip`，待 `manager-app/gradlew` 就绪后自动切换构建并校验 16 KB 对齐与签名 APK `IFW-Enhance-Manager-*.apk`）。
- **强制同栏目配对合装**：[`release-nightly.yml`](../../.github/workflows/release-nightly.yml) 与 [`release-main.yml`](../../.github/workflows/release-main.yml) 从同一提交并行调度上述两个构建工作流，最后由 [`tools/assemble_paired_release.py`](../../tools/assemble_paired_release.py) 强校验双端 `git_head`、`version_label`、`version_code`、`pairing_contract` 与磁盘 SHA-256 完全一致后，生成统一 `release-manifest.json`、`SHA256SUMS` 与双端对照 Release Notes，**在同一 GitHub Release 栏目同步发布**。
- **短生命分支 → `ci-build` 自动集成**：推送 `feat/**`、`fix/**`、`chore/**`、`dev/**`、`ci/**`、`docs/**` 时，[`ci-build-automerge.yml`](../../.github/workflows/ci-build-automerge.yml) 自动开启指向 `ci-build` 的 PR，待 `CI Gate` 全绿后自动 Squash 合并、删除分支并派发 [`release-nightly.yml`](../../.github/workflows/release-nightly.yml) 更新滚动 `nightly` Pre-release。
- **`main` 稳定发布分支（严禁自动合并）**：受 GitHub Ruleset 保护（禁止强推、禁止删除、必须经由 PR 且 `CI Gate` 通过），仅由维护者人工合入 `ci-build → main`，并通过推送 `v*.*.*` Tag 或在 `main` 上手动触发 [`release-main.yml`](../../.github/workflows/release-main.yml) 生成 Draft-First 正式同步 Release（UI 模板尚未合入前默认 fail-closed 拦截无 APK 正式发布，需维护者显式勾选 `allow_core_only_app=true` 方可生成过渡期 Draft）。

---

## 5. 提交前安全与卫生门禁

- `.gitignore` 默认拦截全部构建产物（`dist/`、`build/`、`c-evidence*/`、`LATEST*.json`）及敏感文件（`*.jks`、`*.p12`、`*.keystore`、`*.key`、`*password*`、`sensitive-*/`、`TigerInTheWall_backup_*.json`）。
- 修改文档后必须同步更新 `docs/zh/` 与 `docs/en/` 对应镜像，并确保 `python3 tools/verify_docs.py` 返回退出码 `0`。
- 禁止将任何闭源 APK 反编译 smali、测试私钥或真实设备序列号提交至仓库。
