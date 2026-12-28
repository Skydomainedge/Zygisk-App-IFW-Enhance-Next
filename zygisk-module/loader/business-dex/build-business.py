#!/usr/bin/env python3
"""Build hardened Java business classes.dex from repo sources + compile-only hideapi stubs."""
import hashlib
import json
import os
import pathlib
import re
import struct
import subprocess
import sys
import uuid
import zipfile

D = pathlib.Path(__file__).resolve().parent
P = D.parent.parent
sys.path.insert(0, str(D.parent))
import toolchain as tc

TC = tc.resolve_toolchain()
test = os.environ.get("GUARD_BYPASS_SCENARIO_TEST") == "1"
prefix = "GUARD_DISABLED_TEST_ONLY-" if test else ""
O = D / "build" / (prefix + str(uuid.uuid4()))
O.mkdir(parents=True)
J = TC["java_home"]
env = dict(os.environ, JAVA_HOME=str(J))
env["PATH"] = str(J / "bin") + os.pathsep + env["PATH"]

r = {
    "status": "FAIL",
    "run_id": O.name,
    "steps": [],
    "inputs": {},
    "artifacts": {},
    "activation": (
        "GUARD_DISABLED_TEST_ONLY_ART_AND_BINDER_GATES_REQUIRED"
        if test
        else "OPERATOR_APPROVED_NATIVE_ART_GATE_REQUIRED"
    ),
}
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def run(a):
    a = list(map(str, a))
    p = subprocess.run(a, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=75)
    r["steps"].append({"argv": a, "exit": p.returncode, "output": p.stdout})
    print(p.stdout, end="")
    p.check_returncode()
    return p.stdout


try:
    head, head_src = tc.read_repo_head(P.parent)
    r["repo_head"] = head
    r["repo_head_source"] = head_src

    sdk = TC["android_jar"]
    ann = TC["annotation_jar"]
    cp = str(sdk) + os.pathsep + str(ann)
    hidden = O / "hidden"
    hidden.mkdir()
    classes = O / "classes"
    classes.mkdir()
    gen = O / "generated/com/github/kr328/zloader/BuildConfig.java"
    gen.parent.mkdir(parents=True)
    gen.write_text("package com.github.kr328.zloader; public final class BuildConfig { public static final boolean DEBUG=false;}\n", encoding="utf-8")

    hidden_sources = sorted((P / "hideapi/src/main/java").rglob("*.java"))
    assert hidden_sources, f"Missing compile-only hideapi stubs under {P / 'hideapi/src/main/java'}"
    sources = sorted((D / "src").rglob("*.java"))
    for p in [*hidden_sources, *sources, sdk, ann, D / "build-business.py", D.parent / "toolchain.py"]:
        r["inputs"][str(p)] = sha(p)

    run([J / "bin/javac", "-proc:none", "--release", "17", "-cp", cp, "-d", hidden, *hidden_sources])
    compile_sources = sources
    if test:
        compile_sources = []
        for p in sources:
            out = O / "GUARD_DISABLED_TEST_ONLY-sources" / p.relative_to(D / "src")
            out.parent.mkdir(parents=True, exist_ok=True)
            text = re.sub(r'(String TAG = )"[^"\n]+"', r'\1"GUARD_DISABLED_TEST_ONLY"', p.read_text(encoding="utf-8"))
            out.write_text(text, encoding="utf-8")
            compile_sources.append(out)
        r["generated_log_only_sources"] = {str(p): sha(p) for p in compile_sources}

    run([J / "bin/javac", "-proc:none", "--release", "17", "-cp", str(hidden) + os.pathsep + cp, "-d", classes, gen, *compile_sources])
    jar = O / "business-classes.jar"
    with zipfile.ZipFile(jar, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(classes.rglob("*.class")):
            z.write(p, p.relative_to(classes).as_posix())

    dex = O / "dex"
    dex.mkdir()
    run([J / "bin/java", "-cp", TC["d8_jar"], "com.android.tools.r8.D8", "--release", "--min-api", "32", "--lib", sdk, "--classpath", hidden, "--output", dex, jar])

    # Verify DEX class-def descriptors contain zero android/ or com/android/ compile-only stubs.
    b = (dex / "classes.dex").read_bytes()
    strings = []
    n, off = struct.unpack_from("<II", b, 56)
    for i in range(n):
        q = struct.unpack_from("<I", b, off + i * 4)[0]
        while b[q] & 128:
            q += 1
        q += 1
        strings.append(b[q:b.index(0, q)].decode("utf8", "replace"))
    n, off = struct.unpack_from("<II", b, 64)
    types = [strings[struct.unpack_from("<I", b, off + i * 4)[0]] for i in range(n)]
    n, off = struct.unpack_from("<II", b, 96)
    defs = [types[struct.unpack_from("<I", b, off + i * 32)[0]] for i in range(n)]
    assert not any(s.startswith(("Landroid/", "Lcom/android/")) for s in defs)
    required = (
        ["Lcom/github/kr328/ifw/" + x + ";" for x in ["Main", "Proxy", "Firewall", "Reflections", "BusinessActivation"]]
        + [
            "Lcom/github/kr328/magic/aidl/ServerProxy;",
            "Lcom/github/kr328/magic/services/ServiceManagerProxy;",
            "Lcom/github/kr328/zloader/BinderInterceptors;",
            "Lcom/github/kr328/zloader/ZygoteLoader;",
            "Lcom/github/kr328/zloader/internal/Loader;",
        ]
    )
    assert all(x in defs for x in required)
    (O / "dex-classes.json").write_text(json.dumps(defs, indent=2) + "\n", encoding="utf-8")
    r["defined_classes"] = len(defs)
    for p in [jar, dex / "classes.dex", O / "dex-classes.json"]:
        r["artifacts"][str(p.relative_to(O))] = sha(p)
    r["status"] = (
        "PASS_GUARD_DISABLED_TEST_ONLY_JAVA_BUSINESS_DEX_NO_DEVICE_TEST"
        if test
        else "PASS_COMPLETE_JAVA_BUSINESS_DEX_PRODUCTION_CANDIDATE_NO_DEVICE_TEST"
    )
finally:
    (O / "receipt.json").write_text(json.dumps(r, indent=2) + "\n", encoding="utf-8")
    (D / ("LATEST-GUARD_DISABLED_TEST_ONLY.json" if test else "LATEST.json")).write_text(
        json.dumps({"run_id": O.name, "status": r["status"], "receipt": str(O / "receipt.json")}, indent=2) + "\n",
        encoding="utf-8",
    )
    print("RECEIPT", O / "receipt.json")
