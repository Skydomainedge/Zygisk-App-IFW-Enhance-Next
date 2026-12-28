# 开发、构建与测试手册

**简体中文** · [English](../en/DEVELOPMENT.md) · [返回首页](../../README.md)

本手册提供 **IFW Enhance Next** 的宿主机单测流程、全量双架构（`arm64-v8a` + `x86_64`）单包交叉编译命令以及文档/隐私质量门禁说明。

---

## 1. 工具链环境变量约定（[`production-adapter/toolchain.py`](../../production-adapter/toolchain.py)）

脚本优先读取标准环境变量，不硬编码任何个人路径：

| 环境变量 | 用途 | 必需场景 |
| --- | --- | --- |
| `CLANG` / `CLANGXX` / `LLD` | LLVM/Clang 编译器与 LLD 链接器（自动回退 `clang-19` → `clang`） | 全部构建 |
| `JAVA_HOME` | JDK 17/21 安装根目录（自动回退 `PATH` 中 `javac`） | 全部构建 |
| `ANDROID_SDK_ROOT` / `ANDROID_HOME` | Android SDK 根目录（含 `platforms/android-36/android.jar` 与 `build-tools/*/lib/d8.jar`） | 全量交叉编译 / DEX 构建 |
| `ANDROID_NDK_HOME` / `NDK_SYSROOT` | Android NDK r27+ 路径或直接指定 `sysroot` | 全量交叉编译 `.so` / `guard` |
| `ANDROID_ANNOTATION_JAR` | `androidx.annotation:annotation-jvm` JAR 路径（自动回退 `$GRADLE_USER_HOME` 缓存） | 构建 `classes.dex` |

---

## 2. 宿主机快速测试门禁（无需 Android SDK/NDK）

以下全部命令与 [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml) 完全一致，建议在每次提交前运行：

```sh
# 1. 文档双语 1:1 镜像与全仓相对链接校验
python3 tools/verify_docs.py

# 2. Boot Guard C 原生 39 项安全夹具（验证 root 所有权/0600/防符号链接/防重放/防篡改，需 sudo）
sudo -E python3 boot-guard/build_c.py --host-only

# 3. Boot-chain Shell 语法、零 awk 检查与 16 项生命周期 mock 测试
for s in boot-chain/module/*.sh; do sh -n "$s"; done
! grep -q 'awk ' boot-chain/module/service.sh
sudo -E python3 boot-chain/scripts/test_mock.py

# 4. 原生加载器 C 单测（Binder 路由 + 动态 ART ELF64 解析 + Companion IPC 生产/绕过双变体）
sudo -E python3 production-adapter/rebuild-loader.py --host-only

# 5. 管理端三层状态协议（89 项断言）与 RootClient（14 项夹具）
python3 manager-integration/test-manager-protocol.py --host-only

# 6. 严格 JSON 备份校验器（25 项合法/非法边界夹具）
python3 backup-migration/build.py --host-only

# 7. 原生策略与传输层独立夹具
bash native/run-tests.sh
python3 transport-redesign/run.py
```

若本机备有离线提取的 `libart.so` 样本，还可直接对动态解析器做真实 ELF64 校验：
```sh
clang -std=c11 -Wall -Wextra -Werror -DJNINativeInterface=JNINativeInterface_ \
  -I"$JAVA_HOME/include" -I"$JAVA_HOME/include/linux" \
  production-adapter/repaired-loader/test-art-backend.c -o /tmp/test-art-backend
/tmp/test-art-backend /path/to/libart.so 0 0
```

---

## 3. 构建统一双架构单包（`IFW-Enhance-Universal-SDK32-36-v0.8.zip`）

配置好 `ANDROID_SDK_ROOT`、`ANDROID_NDK_HOME`（或 `NDK_SYSROOT`）与 `ANDROID_ANNOTATION_JAR` 后执行：

```sh
sudo -E python3 packaging/build_universal_module.py --build-all
```

脚本会自动串联以下步骤：
1. 编译并自测 `boot-guard`（`arm64-v8a` 与 `x86_64`，API 26 PIE，`-z max-page-size=16384`）；
2. 编译并自测 `production-adapter`（`arm64-v8a` 与 `x86_64`，API 32 `.so`，`-z max-page-size=16384 -z relro -z now`）及 `business-dex`（`--min-api 32`，含 `ServerProxy` 契约与 `TestLoader`）；
3. 校验 `arm64-v8a` 与 `x86_64` 生成的 `classes.dex` 逐字节一致；
4. 合成确定性单包 ZIP 并强制校验 LF 行尾、零 `awk`、内嵌 SHA-256，产出：
   - `dist/IFW-Enhance-Universal-SDK32-36-v0.8.zip`
   - `dist/manifest.json`
   - `dist/SHA256SUMS`

---

## 4. 提交前安全与卫生门禁

- `.gitignore` 默认拦截全部构建产物（`dist/`、`build/`、`c-evidence*/`、`LATEST*.json`）及敏感文件（`*.jks`、`*.p12`、`*.keystore`、`*.key`、`*password*`、`sensitive-*/`、`TigerInTheWall_backup_*.json`）。
- 修改文档后必须同步更新 `docs/zh/` 与 `docs/en/` 对应镜像，并确保 `python3 tools/verify_docs.py` 返回退出码 `0`。
- 禁止将任何闭源 APK 反编译 smali、测试私钥或真实设备序列号提交至仓库。
