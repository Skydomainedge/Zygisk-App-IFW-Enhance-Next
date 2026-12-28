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
# 1. Docs CI：文档双语 1:1 镜像与全仓相对链接校验
python3 tools/verify_docs.py

# 2. Module CI：Zygisk 模块与 Boot Guard 宿主机测试（与 manager-app 完全隔离）
sudo -E python3 zygisk-module/boot-guard/build_c.py --host-only
for s in zygisk-module/boot-chain/module/*.sh; do sh -n "$s"; done
! grep -q 'awk ' zygisk-module/boot-chain/module/service.sh
sudo -E python3 zygisk-module/boot-chain/scripts/test_mock.py
sudo -E python3 zygisk-module/loader/rebuild-loader.py --host-only
bash zygisk-module/native-policy/run-tests.sh
python3 zygisk-module/transport-redesign/run.py

# 3. App CI：Manager App 核心协议（89+14 项）与严格 JSON 备份校验器（25 项，零模块依赖）
python3 manager-app/core-protocol/test-manager-protocol.py --host-only
python3 manager-app/backup-migration/build.py --host-only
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

## 4. 分支治理与发版流水线（`ci-build` Nightly vs `main` Stable）

- **短生命开发分支 → `ci-build` 自动集成**：推送 `feat/**`、`fix/**`、`chore/**`、`dev/**`、`ci/**`、`docs/**` 时，[`ci-build-automerge.yml`](../../.github/workflows/ci-build-automerge.yml) 自动开启指向 `ci-build` 的 PR 并启用 Squash 自动合并与分支自动清理；合入后由 [`release-nightly.yml`](../../.github/workflows/release-nightly.yml) 自动交叉编译并更新滚动 `nightly` Pre-release。
- **`main` 稳定发布分支（严禁自动合并）**：受 GitHub Ruleset 保护（禁止强推、禁止删除、必须经由 PR 且 `CI Gate` 通过），仅由维护者人工合入 `ci-build → main`，并通过推送 `v*.*.*` Tag 或在 `main` 上手动触发 [`release-main.yml`](../../.github/workflows/release-main.yml) 生成 Draft-First 正式 Release。

---

## 4. 提交前安全与卫生门禁

- `.gitignore` 默认拦截全部构建产物（`dist/`、`build/`、`c-evidence*/`、`LATEST*.json`）及敏感文件（`*.jks`、`*.p12`、`*.keystore`、`*.key`、`*password*`、`sensitive-*/`、`TigerInTheWall_backup_*.json`）。
- 修改文档后必须同步更新 `docs/zh/` 与 `docs/en/` 对应镜像，并确保 `python3 tools/verify_docs.py` 返回退出码 `0`。
- 禁止将任何闭源 APK 反编译 smali、测试私钥或真实设备序列号提交至仓库。
