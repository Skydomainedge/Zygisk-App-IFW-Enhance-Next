#!/usr/bin/env python3
"""Verify built Zygisk loader inputs, artifacts, ELF flags, and cross-language entrypoints."""
import argparse
import hashlib
import json
import pathlib
import re
import subprocess
import sys
import zipfile

D = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(D))
import toolchain as tc


def main():
    TC = tc.resolve_toolchain()
    ap = argparse.ArgumentParser()
    ap.add_argument("--guard-bypass-scenario-test", action="store_true")
    ap.add_argument("--abi", choices=["arm64-v8a", "x86_64"], default="arm64-v8a")
    ap.add_argument("--receipt", type=pathlib.Path)
    args = ap.parse_args()
    test = args.guard_bypass_scenario_test
    abi = args.abi
    abi_prefix = "" if abi == "arm64-v8a" else "X86_64_GUEST_TEST-"
    prefix = abi_prefix + ("GUARD_DISABLED_TEST_ONLY-" if test else "")
    label = ("X86_64_GUEST_TEST_" if abi != "arm64-v8a" else "") + ("GUARD_DISABLED_TEST_ONLY" if test else "PRODUCTION")
    so_rel = "zygisk/arm64-v8a.so" if abi == "arm64-v8a" else "zygisk/x86_64.so"
    elf_arch = "AArch64" if abi == "arm64-v8a" else "X86-64"
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()

    if args.receipt:
        r = json.loads(args.receipt.read_text(encoding="utf-8"))
        O = args.receipt.resolve().parent
        l = {"run_id": r["run_id"], "status": r["status"]}
    else:
        latest_name = f'LATEST-LOADER-{abi_prefix}{"GUARD_DISABLED_TEST_ONLY-" if test else ""}BUILD.json'
        l = json.loads((D / latest_name).read_text(encoding="utf-8"))
        O = D / "build" / l["run_id"]
        r = json.loads((O / (prefix + "receipt-loader.json")).read_text(encoding="utf-8"))

    assert r.get("abi", "arm64-v8a") == abi
    assert r["variant"] == label
    expected_status = "PASS_GUARD_DISABLED_TEST_ONLY_BUILD_HOST_TESTS_ONLY" if test else "PASS_PRODUCTION_BUILD_HOST_TESTS_ONLY"
    assert r["run_id"] == l["run_id"] and r["status"] == l["status"] == expected_status
    for n, h in {**r["inputs"], **r["external_inputs"]}.items():
        assert sha(pathlib.Path(n)) == h, ("changed input", n)
    expected = {
        "test-binder", "test-art-backend", "test-guard",
        "module/classes.dex", "module/module.prop", "module/skip_mount", "module/" + so_rel,
        prefix + "libintent-production-api32.so",
        prefix + "intent-tools-production-payload.zip",
        "test-guard-production" if test else "test-guard-GUARD_DISABLED_TEST_ONLY",
    }
    assert set(r["artifacts"]) == expected
    for step in r["steps"]:
        if "-c" in step["argv"]:
            assert ("-DGUARD_BYPASS_SCENARIO_TEST=1" in step["argv"]) == test
    prop = (O / "module/module.prop").read_text(encoding="utf-8")
    assert ("GUARD_DISABLED_TEST_ONLY" in prop) == test
    for n, h in r["artifacts"].items():
        assert sha(O / n) == h, ("changed artifact", n)
    assert r["steps"] and all(s["exit"] == 0 for s in r["steps"])
    assert len([s for s in r["steps"] if "-c" in s["argv"]]) == 7

    br = pathlib.Path(r["business_receipt"])
    assert sha(br) == r["business_receipt_sha256"]
    b = json.loads(br.read_text(encoding="utf-8"))
    assert sha(br.parent / "dex/classes.dex") == sha(O / "module/classes.dex")

    native = (D / "repaired-loader/cpp/main_zygisk.cpp").read_text(encoding="utf-8")
    contract = (D / "business-dex/src/com/github/kr328/zloader/ZygoteLoader.java").read_text(encoding="utf-8")
    main_java = (D / "business-dex/src/com/github/kr328/ifw/Main.java").read_text(encoding="utf-8")
    identities = re.findall(r'dex_load_and_invoke\s*\(\s*env\s*,\s*"([^"\n]+)"', native)
    sentinel = re.findall(r'public\s+static\s+final\s+String\s+PACKAGE_SYSTEM_SERVER\s*=\s*"([^"\n]+)"', contract)
    assert identities == sentinel == [".android"]
    assert "!ZygoteLoader.PACKAGE_SYSTEM_SERVER.equals(ZygoteLoader.getPackageName())" in main_java

    s = subprocess.check_output([str(TC["readelf"]), "-h", "-l", "-d", str(O / (prefix + "libintent-production-api32.so"))], text=True)
    assert elf_arch in s and "0x4000" in s and "BIND_NOW" in s
    with zipfile.ZipFile(O / (prefix + "intent-tools-production-payload.zip")) as z:
        assert z.testzip() is None and set(z.namelist()) == {so_rel, "classes.dex", "module.prop", "skip_mount"}
        for n in z.namelist():
            assert z.read(n) == (O / "module" / n).read_bytes()
    print(f"VERIFIED {label} {O.name}: native + business DEX + ELF 16KB/BIND_NOW PASS")


if __name__ == "__main__":
    main()
