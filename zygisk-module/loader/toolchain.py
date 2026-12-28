#!/usr/bin/env python3
"""Portable toolchain and git provenance resolver.

Resolves LLVM/Clang, JDK, Android SDK, and Android NDK from standard environment
variables (`CLANG`, `JAVA_HOME`, `ANDROID_SDK_ROOT`/`ANDROID_HOME`, `ANDROID_NDK_HOME`,
`NDK_SYSROOT`, `ANDROID_JAR`, `D8_JAR`, `ANDROID_ANNOTATION_JAR`) with clean fallbacks.
"""
import hashlib
import os
import pathlib
import shutil
import subprocess


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _first_existing(candidates):
    for c in candidates:
        if not c:
            continue
        p = pathlib.Path(c)
        if p.exists():
            return p
    return None


def _which_any(*names):
    for name in names:
        if not name:
            continue
        if os.path.sep in name or "/" in name:
            if pathlib.Path(name).exists():
                return pathlib.Path(name)
        else:
            w = shutil.which(name)
            if w:
                return pathlib.Path(w)
    return None


def resolve_host_toolchain():
    """Resolve host C/C++ compiler and JDK (no Android SDK/NDK required)."""
    clang = _which_any(os.environ.get("CLANG"), "clang-19", "clang-18", "clang")
    clangxx = _which_any(os.environ.get("CLANGXX"), "clang++-19", "clang++-18", "clang++")
    lld = _which_any(os.environ.get("LLD"), "ld.lld-19", "ld.lld-18", "ld.lld")
    readelf = _which_any(os.environ.get("LLVM_READELF"), "llvm-readelf-19", "llvm-readelf-18", "llvm-readelf", "readelf")
    nm = _which_any(os.environ.get("LLVM_NM"), "llvm-nm-19", "llvm-nm-18", "llvm-nm", "nm")

    if clang is None or clangxx is None:
        raise FileNotFoundError("Clang/Clang++ not found; install clang or set CLANG/CLANGXX")

    java_home = _first_existing([
        os.environ.get("JAVA_HOME"),
        "/usr/lib/jvm/java-21-openjdk-amd64",
        "/usr/lib/jvm/java-21-openjdk-arm64",
        "/usr/lib/jvm/java-21-openjdk",
        "/usr/lib/jvm/temurin-21-jdk-amd64",
    ])
    if java_home is None:
        javac = shutil.which("javac")
        if javac:
            java_home = pathlib.Path(javac).resolve().parent.parent
    exe = "javac.exe" if os.name == "nt" else "javac"
    if java_home is None or not (java_home / "bin" / exe).exists():
        raise FileNotFoundError("JDK 17/21 not found; set JAVA_HOME")

    return {
        "clang": clang,
        "clangxx": clangxx,
        "lld": lld,
        "readelf": readelf,
        "nm": nm,
        "java_home": java_home,
    }


def resolve_toolchain():
    """Resolve full Android cross-compilation toolchain (Clang/LLD + JDK + SDK + NDK)."""
    tc = resolve_host_toolchain()
    for tool in ("lld", "readelf", "nm"):
        if tc[tool] is None:
            raise FileNotFoundError(f"Required LLVM tool {tool} not found")

    sdk_candidates = [
        os.environ.get("ANDROID_SDK_DIR"),
        os.environ.get("ANDROID_SDK_ROOT"),
        os.environ.get("ANDROID_HOME"),
        os.path.expanduser("~/Android/Sdk"),
        "/usr/local/lib/android/sdk",
    ]
    if os.environ.get("LOCALAPPDATA"):
        sdk_candidates.append(pathlib.Path(os.environ["LOCALAPPDATA"]) / "Android/Sdk")
    sdk_dir = _first_existing(sdk_candidates)
    if sdk_dir is None:
        raise FileNotFoundError("Android SDK not found; set ANDROID_SDK_ROOT or ANDROID_HOME")

    android_jar = _first_existing([
        os.environ.get("ANDROID_JAR"),
        sdk_dir / "platforms/android-36/android.jar",
        sdk_dir / "platforms/android-35/android.jar",
        sdk_dir / "platforms/android-34/android.jar",
    ])
    if android_jar is None:
        raise FileNotFoundError(f"android.jar not found under {sdk_dir}/platforms; set ANDROID_JAR")

    d8_candidates = [os.environ.get("D8_JAR")]
    bt_dir = sdk_dir / "build-tools"
    if bt_dir.is_dir():
        for ver in sorted(bt_dir.iterdir(), reverse=True):
            d8_candidates.append(ver / "lib/d8.jar")
    d8_jar = _first_existing(d8_candidates)
    if d8_jar is None:
        raise FileNotFoundError(f"d8.jar not found under {sdk_dir}/build-tools; set D8_JAR")

    sysroot_candidates = [os.environ.get("NDK_SYSROOT")]
    ndk_home = os.environ.get("ANDROID_NDK_HOME") or os.environ.get("ANDROID_NDK_ROOT")
    if ndk_home:
        for prebuilt in ("linux-x86_64", "darwin-x86_64", "windows-x86_64"):
            sysroot_candidates.append(pathlib.Path(ndk_home) / f"toolchains/llvm/prebuilt/{prebuilt}/sysroot")
    ndk_root = sdk_dir / "ndk"
    if ndk_root.is_dir():
        for ver in sorted(ndk_root.iterdir(), reverse=True):
            for prebuilt in ("linux-x86_64", "darwin-x86_64", "windows-x86_64"):
                sysroot_candidates.append(ver / f"toolchains/llvm/prebuilt/{prebuilt}/sysroot")
    ndk_sysroot = _first_existing(sysroot_candidates)
    if ndk_sysroot is None:
        raise FileNotFoundError("Android NDK sysroot not found; set ANDROID_NDK_HOME or NDK_SYSROOT")

    ann_jar = _first_existing([os.environ.get("ANDROID_ANNOTATION_JAR")])
    if ann_jar is None:
        gradle_home = pathlib.Path(os.environ.get("GRADLE_USER_HOME") or (pathlib.Path.home() / ".gradle"))
        ann_root = gradle_home / "caches/modules-2/files-2.1/androidx.annotation"
        if ann_root.is_dir():
            found = sorted(ann_root.rglob("annotation-jvm-*.jar"), reverse=True) or sorted(ann_root.rglob("*.jar"), reverse=True)
            if found:
                ann_jar = found[0]
    if ann_jar is None:
        raise FileNotFoundError(
            "androidx.annotation jar not found; set ANDROID_ANNOTATION_JAR or populate Gradle cache"
        )

    tc.update({
        "sdk_dir": sdk_dir,
        "android_jar": android_jar,
        "d8_jar": d8_jar,
        "ndk_sysroot": ndk_sysroot,
        "annotation_jar": ann_jar,
    })
    return tc


def read_repo_head(repo_root: pathlib.Path):
    """Return (commit_sha, source_mode)."""
    if (repo_root / ".git").exists():
        try:
            head = subprocess.check_output(
                ["git", "-C", str(repo_root), "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL
            ).strip()
            return head, "git"
        except Exception:
            pass
    return "WORKTREE_NO_GIT", "worktree"
