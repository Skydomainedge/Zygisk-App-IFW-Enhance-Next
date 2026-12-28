#!/usr/bin/env python3
"""Build universal SDK 32-36 Zygisk loader (.so) + business DEX and run host unit tests.

Use `--host-only` in CI environments without Android SDK/NDK to run C host tests
(`test-binder`, `test-art-backend`, `test-guard` production & bypass variants).
"""
import argparse
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import uuid
import zipfile

D = pathlib.Path(__file__).resolve().parent
R = D / "repaired-loader"
B = D / "business-dex"
sys.path.insert(0, str(D))
import toolchain as tc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--guard-bypass-scenario-test", action="store_true")
    ap.add_argument("--abi", choices=["arm64-v8a", "x86_64"], default="arm64-v8a")
    ap.add_argument("--host-only", action="store_true", help="Run C host tests only (no Android SDK/NDK required)")
    args = ap.parse_args()

    TC = tc.resolve_host_toolchain() if args.host_only else tc.resolve_toolchain()
    test = args.guard_bypass_scenario_test
    abi = args.abi
    abi_prefix = "" if abi == "arm64-v8a" else "X86_64_GUEST_TEST-"
    label = ("X86_64_GUEST_TEST_" if abi != "arm64-v8a" else "") + ("GUARD_DISABLED_TEST_ONLY" if test else "PRODUCTION")
    flags = ["-DGUARD_BYPASS_SCENARIO_TEST=1"] if test else []
    prefix = abi_prefix + ("GUARD_DISABLED_TEST_ONLY-" if test else "")

    O = D / "build" / (prefix + str(uuid.uuid4()))
    O.mkdir(parents=True)
    J = TC["java_home"]
    env = dict(os.environ, JAVA_HOME=str(J), LC_ALL="C.UTF-8", TZ="UTC")
    env["PATH"] = str(J / "bin") + os.pathsep + env["PATH"]
    if test:
        env["GUARD_BYPASS_SCENARIO_TEST"] = "1"
    else:
        env.pop("GUARD_BYPASS_SCENARIO_TEST", None)

    r = {
        "abi": abi,
        "variant": label,
        "compile_option": "GUARD_BYPASS_SCENARIO_TEST=1" if test else "GUARD_BYPASS_SCENARIO_TEST=0",
        "run_id": O.name,
        "status": "FAIL",
        "inputs": {},
        "steps": [],
        "artifacts": {},
    }
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()

    def run(a):
        a = list(map(str, a))
        p = subprocess.run(a, cwd=D, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=150)
        r["steps"].append({"argv": a, "exit": p.returncode, "output": p.stdout})
        print(label + ": " + p.stdout, end="")
        p.check_returncode()
        return p.stdout

    try:
        head, head_src = tc.read_repo_head(D.parent.parent)
        r["repo_head"] = head
        r["repo_head_source"] = head_src

        names = ["main.c", "dex.c", "binder.c", "art_backend.c", "guard_gate.c", "mem.cpp", "main_zygisk.cpp"]
        inputs = (
            [R / "cpp" / n for n in names]
            + [R / "cpp" / n for n in ["main.h", "dex.h", "binder.h", "art_backend.h", "guard_gate.h", "mem.h", "main_zygisk.h", "ext/zygisk.hpp", "logger.h"]]
            + [R / "test-binder.c", R / "test-guard.c", R / "test-art-backend.c", D.parent / "boot-guard/guard.c",
               R / "TestLoader.java", R / "java/com/github/kr328/zloader/internal/Loader.java",
               D / "toolchain.py", D / "rebuild-loader.py", D / "verify-loader.py",
               B / "build-business.py", B / "test-contracts.py", B / "verify-business.py"]
        )
        for p in inputs:
            r["inputs"][str(p)] = sha(p)

        run([TC["clang"], "--version"])
        run([TC["clang"], "-std=c11", "-Wall", "-Wextra", "-Werror", "-DJNINativeInterface=JNINativeInterface_",
             "-I", J / "include", "-I", J / "include/linux", R / "test-binder.c", "-o", O / "test-binder"])
        run([O / "test-binder"])

        run([TC["clang"], "-std=c11", "-Wall", "-Wextra", "-Werror", "-DJNINativeInterface=JNINativeInterface_",
             "-I", J / "include", "-I", J / "include/linux", R / "test-art-backend.c", "-o", O / "test-art-backend"])
        run([O / "test-art-backend"])

        # test-guard checks root ownership/permissions (requires euid == 0, e.g. sudo/root in CI)
        run([TC["clang"], "-std=c11", "-Wall", "-Wextra", "-Werror", "-pthread", *flags, R / "test-guard.c", "-o", O / "test-guard"])
        opposite = [] if test else ["-DGUARD_BYPASS_SCENARIO_TEST=1"]
        other = O / ("test-guard-production" if test else "test-guard-GUARD_DISABLED_TEST_ONLY")
        run([TC["clang"], "-std=c11", "-Wall", "-Wextra", "-Werror", "-pthread", *opposite, R / "test-guard.c", "-o", other])
        if os.geteuid() == 0:
            run([O / "test-guard"])
            run([other])
        else:
            print(f"{label}: SKIP running test-guard (requires euid=0; compiled cleanly)")

        if args.host_only:
            r["status"] = "PASS_HOST_TESTS_ONLY"
            return

        S = TC["ndk_sysroot"]
        if abi == "arm64-v8a":
            target, abi_flags, ld, elf_arch, so_rel = (
                "aarch64-linux-android32", ["-ffixed-x18"], S / "usr/lib/aarch64-linux-android/32", "AArch64", "zygisk/arm64-v8a.so"
            )
        else:
            target, abi_flags, ld, elf_arch, so_rel = (
                "x86_64-linux-android32", [], S / "usr/lib/x86_64-linux-android/32", "X86-64", "zygisk/x86_64.so"
            )

        objs = []
        for name in names:
            p = R / "cpp" / name
            obj = O / (p.stem + ".o")
            objs.append(obj)
            cxx = p.suffix == ".cpp"
            opts = ["-std=c++17", "-fno-exceptions", "-fno-rtti", "-fno-threadsafe-statics"] if cxx else ["-std=c11"]
            run([
                TC["clangxx"] if cxx else TC["clang"], "--target=" + target, "--sysroot=" + str(S),
                *opts, *flags, "-O2", "-fPIC", "-fvisibility=hidden", "-ffunction-sections", "-fdata-sections",
                *abi_flags, "-Wall", "-Wextra", "-Werror=format", "-c", p, "-o", obj,
            ])

        lib = O / (prefix + "libintent-production-api32.so")
        run([
            TC["clangxx"], "--target=" + target, "--sysroot=" + str(S), "--ld-path=" + str(TC["lld"]),
            "-shared", "-nostdlib", ld / "crtbegin_so.o", *objs,
            "-L" + str(ld), "-lc", "-ldl", "-llog", ld / "crtend_so.o",
            "-Wl,--gc-sections,--no-undefined,-z,relro,-z,now,-z,noexecstack,-z,max-page-size=16384",
            "-o", lib,
        ])
        elf = run([TC["readelf"], "-h", "-l", "-d", lib])
        assert elf_arch in elf and "0x4000" in elf and "BIND_NOW" in elf
        symbols = run([TC["nm"], "-D", "--defined-only", lib])
        assert "zygisk_module_entry" in symbols and "zygisk_companion_entry" in symbols

        for script in ["build-business.py", "test-contracts.py", "verify-business.py"]:
            run([sys.executable, B / script])

        bl = json.loads((B / ("LATEST-GUARD_DISABLED_TEST_ONLY.json" if test else "LATEST.json")).read_text(encoding="utf-8"))
        BO = B / "build" / bl["run_id"]
        br = json.loads((BO / "receipt.json").read_text(encoding="utf-8"))
        r["business_receipt"] = str(BO / "receipt.json")
        r["business_receipt_sha256"] = sha(BO / "receipt.json")
        assert (R / "java/com/github/kr328/zloader/internal/Loader.java").read_bytes() == (B / "src/com/github/kr328/zloader/internal/Loader.java").read_bytes()

        jar = TC["android_jar"]
        ann = TC["annotation_jar"]
        r["external_inputs"] = {str(p): sha(p) for p in [jar, ann]}
        cp = str(BO / "classes") + os.pathsep + str(jar) + os.pathsep + str(ann)
        tests = O / "java-tests"
        tests.mkdir()
        run([J / "bin/javac", "-proc:none", "--release", "17", "-cp", cp, "-d", tests, R / "TestLoader.java"])
        run([J / "bin/java", "-cp", str(tests) + os.pathsep + cp, "TestLoader"])

        module = O / "module"
        (module / "zygisk").mkdir(parents=True)
        (module / so_rel).write_bytes(lib.read_bytes())
        (module / "classes.dex").write_bytes((BO / "dex/classes.dex").read_bytes())
        if test:
            (module / "module.prop").write_text(
                "id=intent_guard_disabled_scenario_test\n"
                "name=GUARD_DISABLED_TEST_ONLY GUARD_BYPASS_SCENARIO_TEST\n"
                "version=GUARD_DISABLED_TEST_ONLY\n"
                "versionCode=1\n"
                "author=IFW Enhance Next\n"
                "description=GUARD_DISABLED_TEST_ONLY NOT FOR DAILY USE.\n"
                "entrypoint=com.github.kr328.ifw.Main\n"
                "dataDirectory=/data/adb/intent-tools\n"
                "useBinderInterceptors=true\n",
                encoding="utf-8",
            )
        else:
            (module / "module.prop").write_text(
                "id=intent_startup_observer\n"
                "name=IFW Enhance (Universal SDK 32-36 + Boot Guard)\n"
                "version=0.8-universal\n"
                "versionCode=8\n"
                "author=IFW Enhance Next\n"
                "description=Unified single-package Zygisk PMS Intent Firewall enhancer + Boot Guard for Android 12L-16 (SDK 32-36), dynamic ART PLAIN_ART_JNI + zero-override gate.\n"
                "entrypoint=com.github.kr328.ifw.Main\n"
                "dataDirectory=/data/adb/intent-tools\n"
                "useBinderInterceptors=true\n",
                encoding="utf-8",
            )
        (module / "skip_mount").touch()

        outzip = O / (prefix + "intent-tools-production-payload.zip")
        with zipfile.ZipFile(outzip, "w", zipfile.ZIP_DEFLATED) as z:
            for p in sorted(module.rglob("*")):
                if p.is_file():
                    z.write(p, p.relative_to(module).as_posix())
        with zipfile.ZipFile(outzip) as z:
            assert z.testzip() is None and set(z.namelist()) == {so_rel, "classes.dex", "module.prop", "skip_mount"}
        for p in [lib, O / "test-binder", O / "test-art-backend", O / "test-guard", other, outzip, *[p for p in sorted(module.rglob("*")) if p.is_file()]]:
            r["artifacts"][str(p.relative_to(O))] = sha(p)
        r["status"] = "PASS_GUARD_DISABLED_TEST_ONLY_BUILD_HOST_TESTS_ONLY" if test else "PASS_PRODUCTION_BUILD_HOST_TESTS_ONLY"
    finally:
        (O / (prefix + "receipt-loader.json")).write_text(json.dumps(r, indent=2) + "\n", encoding="utf-8")
        if not args.host_only:
            latest_name = f'LATEST-LOADER-{abi_prefix}{"GUARD_DISABLED_TEST_ONLY-" if test else ""}BUILD.json'
            (D / latest_name).write_text(
                json.dumps({"run_id": O.name, "status": r["status"], "receipt": str(O / (prefix + "receipt-loader.json"))}, indent=2) + "\n",
                encoding="utf-8",
            )
        print("Receipt:", O / (prefix + "receipt-loader.json"))


if __name__ == "__main__":
    main()
