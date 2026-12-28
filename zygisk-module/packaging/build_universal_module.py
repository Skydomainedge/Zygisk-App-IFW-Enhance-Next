#!/usr/bin/env python3
"""Build the unified single-package Universal SDK 32-36 Fat Module ZIP inside `zygisk-module/`.

Self-contained, module-scoped packager (strictly decoupled from `manager-app/`):
- Reads shared cross-domain pairing contract from `contracts/release-train.json`.
- Optionally builds Boot Guard (arm64-v8a + x86_64) and Zygisk loader (arm64-v8a + x86_64) via `--build-all`.
- Supports `--version-label` (e.g. `v0.8.0` or `nightly-20261228-abc1234`) and `--version-code`.
- Embeds `pairing.json` inside the Fat Module ZIP and emits `module-receipt.json` (plus `build-receipt.json` alias) and `SHA256SUMS`.
"""
import argparse
import hashlib
import json
import pathlib
import re
import subprocess
import sys
import zipfile

MOD_ROOT = pathlib.Path(__file__).resolve().parent.parent
REPO_ROOT = MOD_ROOT.parent
TRAIN_PATH = REPO_ROOT / "contracts" / "release-train.json"
DEFAULT_DIST = MOD_ROOT / "dist"


def load_release_train() -> dict:
    assert TRAIN_PATH.is_file(), f"Missing shared release contract: {TRAIN_PATH}"
    data = json.loads(TRAIN_PATH.read_text(encoding="utf-8"))
    assert data.get("schema") == 1, f"Unsupported release-train schema: {data.get('schema')}"
    return data


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: pathlib.Path) -> str:
    return sha256_bytes(p.read_bytes())


def git_head() -> str:
    try:
        return subprocess.check_output(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL
        ).strip()
    except Exception:
        return "UNKNOWN"


def write_deterministic_zip(dst: pathlib.Path, entries: list[tuple[str, bytes, int]]):
    dst.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dst, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for arcname, data, mode in sorted(entries, key=lambda x: x[0]):
            zi = zipfile.ZipInfo(arcname, date_time=(2026, 12, 6, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = (mode & 0xFFFF) << 16
            z.writestr(zi, data)


def build_common_sh(arm64_guard_sha: str, x86_64_guard_sha: str) -> bytes:
    script = f"""# Sourced only by root lifecycle scripts. No environment configuration accepted.
PATH=/system/bin:/system/xbin
export PATH
umask 077
GUARD=/data/adb/intent-tools-boot-guard/bin/guard
case "$(/system/bin/toybox uname -m 2>/dev/null || uname -m)" in
 aarch64|arm64) EXPECTED={arm64_guard_sha};;
 x86_64)        EXPECTED={x86_64_guard_sha};;
 *)             exit 21;;
esac
BOOT_FILE=/proc/sys/kernel/random/boot_id
bounded() {{ /system/bin/toybox timeout -s KILL 3 "$@"; }}
hash() {{
 _h=$(bounded /system/bin/toybox sha256sum "$1") || return 21
 printf '%s\\n' "${{_h%% *}}"
}}
[ "$(id -u)" = 0 ] || exit 21
for p in /data /data/adb /data/adb/intent-tools-boot-guard /data/adb/intent-tools-boot-guard/bin "$GUARD" "$MODDIR"; do
 [ ! -L "$p" ] || exit 21
done
[ -f "$GUARD" ] && [ -x "$GUARD" ] || exit 21
_gh=$(bounded /system/bin/toybox sha256sum "$GUARD") || exit 21
[ "${{_gh%% *}}" = "$EXPECTED" ] || exit 21
BOOT=$(bounded cat "$BOOT_FILE") || exit 21
case "$BOOT" in *[!a-f0-9-]*|'') exit 21;; esac
[ ${{#BOOT}} = 36 ] || exit 21
R="$MODDIR/runtime"
[ ! -L "$R" ] || exit 21
mkdir -p "$R" || exit 21
chmod 0700 "$R" || exit 21
D="$R/$BOOT-$STAGE"
mkdir "$D" || exit 21
chmod 0700 "$D" || exit 21
N=0
capture() {{
 N=$((N+1)); F="$D/$N-$1"; shift
 printf '%s\\n' "$@" > "$F.argv" || return 21
 AH=$(hash "$F.argv") || return 21
 bounded "$@" > "$F.out" 2> "$F.err"; RC=$?
 OH=$(hash "$F.out") || return 21
 EH=$(hash "$F.err") || return 21
 [ ${{#AH}} = 64 ] && [ ${{#OH}} = 64 ] && [ ${{#EH}} = 64 ] || return 21
 printf '{{"event":%s,"argv_sha256":"%s","exit":%s,"stdout_sha256":"%s","stderr_sha256":"%s"}}\\n' "$N" "$AH" "$RC" "$OH" "$EH" >> "$D/commands.jsonl" || return 21
 return "$RC"
}}
verified() {{
 grep -q '"guard_verified":true' "$F.out" &&
 grep -q '"production_writes":false' "$F.out" &&
 grep -q '"persisted_policy":"PRODUCTION_BLOCKED"' "$F.out" &&
 grep -q "\\"boot_id\\":\\"$BOOT\\"" "$F.out"
}}
non_safe() {{ grep -q '"state":"READ_ONLY_PRODUCTION_BLOCKED"' "$F.out"; }}
"""
    return script.encode("utf-8")


def build_customize_sh(
    arm64_so_sha: str, x86_64_so_sha: str, arm64_guard_sha: str, x86_64_guard_sha: str, dex_sha: str, ver_label: str
) -> bytes:
    script = f"""#!/system/bin/sh
[ "$(id -u)" = "0" ] || abort "ROOT_REQUIRED"
[ -n "$MODPATH" ] && [ ! -L "$MODPATH" ] || abort "INVALID_MODPATH"

SDK_API="${{API:-$(getprop ro.build.version.sdk 2>/dev/null)}}"
case "$SDK_API" in
  ''|*[!0-9]*) abort "Unable to determine Android SDK API level" ;;
esac
if [ "$SDK_API" -lt 32 ]; then
  abort "Requires Android 12L+ (SDK 32-36); detected API=$SDK_API"
elif [ "$SDK_API" -gt 36 ]; then
  ui_print "! Warning: API=$SDK_API is newer than tested SDK 32-36; runtime ART gate will validate fail-closed"
else
  ui_print "- Detected supported Android SDK API=$SDK_API (target range 32-36)"
fi

RAW_ARCH="${{ARCH:-$(/system/bin/toybox uname -m 2>/dev/null || uname -m)}}"
case "$RAW_ARCH" in
  arm64|aarch64)
    TARGET_ABI="arm64-v8a"
    UNUSED_ABI="x86_64"
    EXPECTED_SO="{arm64_so_sha}"
    EXPECTED_GUARD="{arm64_guard_sha}"
    ;;
  x64|x86_64)
    TARGET_ABI="x86_64"
    UNUSED_ABI="arm64-v8a"
    EXPECTED_SO="{x86_64_so_sha}"
    EXPECTED_GUARD="{x86_64_guard_sha}"
    ;;
  *)
    abort "Unsupported 32-bit or unknown architecture: $RAW_ARCH (requires 64-bit arm64-v8a or x86_64)"
    ;;
esac
ui_print "- Selected architecture: $TARGET_ABI"

if [ -f /apex/com.android.art/lib64/libart.so ]; then
  ui_print "- Found ART APEX runtime (/apex/com.android.art/lib64/libart.so)"
elif [ -f /system/lib64/libart.so ]; then
  ui_print "- Found system ART runtime (/system/lib64/libart.so)"
else
  ui_print "! Warning: libart.so not at standard path during install; runtime dl_iterate_phdr will locate it"
fi

H_SO=$(/system/bin/toybox sha256sum "$MODPATH/zygisk/$TARGET_ABI.so") || abort "LOADER_HASH_READ_FAILED"
[ "${{H_SO%% *}}" = "$EXPECTED_SO" ] || abort "LOADER_SO_SHA256_MISMATCH"

H_GD=$(/system/bin/toybox sha256sum "$MODPATH/bin/guard-$TARGET_ABI") || abort "GUARD_HASH_READ_FAILED"
[ "${{H_GD%% *}}" = "$EXPECTED_GUARD" ] || abort "GUARD_BINARY_SHA256_MISMATCH"

H_DX=$(/system/bin/toybox sha256sum "$MODPATH/classes.dex") || abort "DEX_HASH_READ_FAILED"
[ "${{H_DX%% *}}" = "{dex_sha}" ] || abort "CLASSES_DEX_SHA256_MISMATCH"

rm -f "$MODPATH/zygisk/$UNUSED_ABI.so" "$MODPATH/bin/guard-$UNUSED_ABI"

mkdir -p /data/adb/intent-tools-boot-guard/bin /data/adb/intent-tools-boot-guard/state || abort "GUARD_DIR_CREATE_FAILED"
chown 0:0 /data/adb/intent-tools-boot-guard /data/adb/intent-tools-boot-guard/bin /data/adb/intent-tools-boot-guard/state
chmod 0700 /data/adb/intent-tools-boot-guard /data/adb/intent-tools-boot-guard/bin /data/adb/intent-tools-boot-guard/state
cp -f "$MODPATH/bin/guard-$TARGET_ABI" /data/adb/intent-tools-boot-guard/bin/guard.tmp || abort "GUARD_COPY_FAILED"
chown 0:0 /data/adb/intent-tools-boot-guard/bin/guard.tmp
chmod 0700 /data/adb/intent-tools-boot-guard/bin/guard.tmp
mv -f /data/adb/intent-tools-boot-guard/bin/guard.tmp /data/adb/intent-tools-boot-guard/bin/guard || abort "GUARD_INSTALL_FAILED"
ln -sf /data/adb/intent-tools-boot-guard/bin/guard /data/adb/intent-tools-boot-guard/bin/status

if [ ! -f /data/adb/intent-tools-boot-guard/state/state.bin ]; then
  /data/adb/intent-tools-boot-guard/bin/guard init --protocol 1 >/dev/null || abort "GUARD_INIT_FAILED"
  ui_print "- Initialized Boot Guard protocol 1 state"
else
  ui_print "- Preserved existing Boot Guard state.bin (SAFE latch never auto-cleared)"
fi

for LEGACY in /data/adb/modules/intent_readonly_guard /data/adb/modules_update/intent_readonly_guard; do
  if [ -d "$LEGACY" ]; then
    touch "$LEGACY/disable" "$LEGACY/remove" 2>/dev/null || true
    ui_print "- Scheduled legacy $LEGACY for clean removal on next reboot"
  fi
done

set_perm_recursive "$MODPATH" 0 0 0755 0644
set_perm "$MODPATH/common.sh" 0 0 0700
set_perm "$MODPATH/post-fs-data.sh" 0 0 0700
set_perm "$MODPATH/service.sh" 0 0 0700
set_perm "$MODPATH/uninstall.sh" 0 0 0700
set_perm "$MODPATH/zygisk/$TARGET_ABI.so" 0 0 0755
set_perm "$MODPATH/bin/guard-$TARGET_ABI" 0 0 0700

ui_print "- Installed unified IFW Enhance {ver_label} ($TARGET_ABI, SDK 32-36 + Boot Guard). Reboot required."
"""
    return script.encode("utf-8")


def build_uninstall_sh() -> bytes:
    return (
        "#!/system/bin/sh\n"
        "# Clean up Boot Guard binaries & state on full module uninstall (not run on upgrades).\n"
        "rm -rf /data/adb/intent-tools-boot-guard\n"
    ).encode("utf-8")


def main():
    train = load_release_train()
    pairing_contract = train["pairing_contract"]
    module_prefix = train["artifacts"]["module_prefix"]

    ap = argparse.ArgumentParser()
    ap.add_argument("--build-all", action="store_true", help="Compile Boot Guard + Zygisk loaders for arm64-v8a & x86_64 first")
    ap.add_argument("--out-dir", type=pathlib.Path, default=DEFAULT_DIST)
    ap.add_argument("--version-label", default=f"v{train['train']['base_version']}", help="Release/nightly label (e.g. v0.8.0 or nightly-20261228-abc1234)")
    ap.add_argument("--version-code", type=int, default=int(train["train"]["base_version_code"]), help="Numeric module.prop versionCode")
    args = ap.parse_args()

    safe_label = re.sub(r"[^0-9A-Za-z._-]", "-", args.version_label.strip())
    assert safe_label, "version-label must not be empty"
    assert args.version_code >= 1, "version-code must be positive"

    if args.build_all:
        subprocess.run([sys.executable, str(MOD_ROOT / "boot-guard/build_c.py"), "--abi", "arm64-v8a"], check=True)
        subprocess.run([sys.executable, str(MOD_ROOT / "boot-guard/build_c.py"), "--abi", "x86_64"], check=True)
        subprocess.run([sys.executable, str(MOD_ROOT / "loader/rebuild-loader.py"), "--abi", "arm64-v8a"], check=True)
        subprocess.run([sys.executable, str(MOD_ROOT / "loader/verify-loader.py"), "--abi", "arm64-v8a"], check=True)
        subprocess.run([sys.executable, str(MOD_ROOT / "loader/rebuild-loader.py"), "--abi", "x86_64"], check=True)
        subprocess.run([sys.executable, str(MOD_ROOT / "loader/verify-loader.py"), "--abi", "x86_64"], check=True)

    arm64_meta = json.loads((MOD_ROOT / "loader/LATEST-LOADER-BUILD.json").read_text(encoding="utf-8"))
    x86_meta = json.loads((MOD_ROOT / "loader/LATEST-LOADER-X86_64_GUEST_TEST-BUILD.json").read_text(encoding="utf-8"))
    arm64_mod = MOD_ROOT / "loader/build" / arm64_meta["run_id"] / "module"
    x86_mod = MOD_ROOT / "loader/build" / x86_meta["run_id"] / "module"

    arm64_so = (arm64_mod / "zygisk/arm64-v8a.so").read_bytes()
    x86_64_so = (x86_mod / "zygisk/x86_64.so").read_bytes()
    classes_dex = (arm64_mod / "classes.dex").read_bytes()
    assert classes_dex == (x86_mod / "classes.dex").read_bytes(), "DEX mismatch between ABI builds"

    prop_txt = (arm64_mod / "module.prop").read_text(encoding="utf-8").replace("\r\n", "\n")
    m_id = re.search(r"^id=(.+)$", prop_txt, flags=re.M)
    assert m_id and m_id.group(1).strip() == pairing_contract["module_id"], (
        f"module.prop id mismatch: expected {pairing_contract['module_id']!r}"
    )
    prop_txt = re.sub(r"^version=.*$", f"version={safe_label}", prop_txt, flags=re.M)
    prop_txt = re.sub(r"^versionCode=.*$", f"versionCode={args.version_code}", prop_txt, flags=re.M)
    module_prop = prop_txt.encode("utf-8")

    head_sha = git_head()
    pairing_payload = {
        "schema": 1,
        "domain": "zygisk-module",
        "git_head": head_sha,
        "version_label": safe_label,
        "version_code": args.version_code,
        "pairing_contract": pairing_contract,
    }
    pairing_json = (json.dumps(pairing_payload, indent=2, sort_keys=True) + "\n").encode("utf-8")

    arm64_guard = (MOD_ROOT / "boot-guard/c-evidence/guard-android").read_bytes()
    x86_64_guard = (MOD_ROOT / "boot-guard/c-evidence-x86_64/guard-android-x86_64").read_bytes()

    arm64_so_sha = sha256_bytes(arm64_so)
    x86_64_so_sha = sha256_bytes(x86_64_so)
    arm64_guard_sha = sha256_bytes(arm64_guard)
    x86_64_guard_sha = sha256_bytes(x86_64_guard)
    dex_sha = sha256_bytes(classes_dex)
    pairing_sha = sha256_bytes(pairing_json)

    bc_dir = MOD_ROOT / "boot-chain/module"
    common_sh = build_common_sh(arm64_guard_sha, x86_64_guard_sha)
    post_fs_data_sh = (bc_dir / "post-fs-data.sh").read_bytes().replace(b"\r\n", b"\n")
    service_sh = (bc_dir / "service.sh").read_bytes().replace(b"\r\n", b"\n")
    assert b"awk " not in service_sh, "service.sh must remain zero-awk POSIX sh"
    uninstall_sh = build_uninstall_sh()
    customize_sh = build_customize_sh(arm64_so_sha, x86_64_so_sha, arm64_guard_sha, x86_64_guard_sha, dex_sha, safe_label)

    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    fat_zip = out_dir / f"{module_prefix}-{safe_label}.zip"
    entries = [
        ("module.prop", module_prop, 0o100644),
        ("pairing.json", pairing_json, 0o100644),
        ("classes.dex", classes_dex, 0o100644),
        ("skip_mount", b"", 0o100644),
        ("common.sh", common_sh, 0o100700),
        ("post-fs-data.sh", post_fs_data_sh, 0o100700),
        ("service.sh", service_sh, 0o100700),
        ("uninstall.sh", uninstall_sh, 0o100700),
        ("customize.sh", customize_sh, 0o100755),
        ("zygisk/arm64-v8a.so", arm64_so, 0o100755),
        ("zygisk/x86_64.so", x86_64_so, 0o100755),
        ("bin/guard-arm64-v8a", arm64_guard, 0o100700),
        ("bin/guard-x86_64", x86_64_guard, 0o100700),
    ]
    write_deterministic_zip(fat_zip, entries)

    with zipfile.ZipFile(fat_zip) as z:
        assert z.testzip() is None
        for n in z.namelist():
            if n.endswith((".sh", ".prop", ".json")):
                assert b"\r" not in z.read(n), f"CRLF detected in {n}"

    receipt = {
        "schema": 1,
        "domain": "zygisk-module",
        "packaging_mode": "universal_fat_zip",
        "git_head": head_sha,
        "version_label": safe_label,
        "version_code": args.version_code,
        "pairing_contract": pairing_contract,
        "artifact": fat_zip.name,
        "bytes": fat_zip.stat().st_size,
        "sha256": sha256_file(fat_zip),
        "embedded_sha256": {
            "zygisk/arm64-v8a.so": arm64_so_sha,
            "zygisk/x86_64.so": x86_64_so_sha,
            "bin/guard-arm64-v8a": arm64_guard_sha,
            "bin/guard-x86_64": x86_64_guard_sha,
            "classes.dex": dex_sha,
            "pairing.json": pairing_sha,
        },
    }
    receipt_text = json.dumps(receipt, indent=2) + "\n"
    (out_dir / "module-receipt.json").write_text(receipt_text, encoding="utf-8")
    (out_dir / "build-receipt.json").write_text(receipt_text, encoding="utf-8")
    (out_dir / "SHA256SUMS").write_text(
        f"{receipt['sha256']}  {fat_zip.name}\n"
        f"{sha256_file(out_dir / 'module-receipt.json')}  module-receipt.json\n",
        encoding="utf-8",
    )
    print(receipt_text)


if __name__ == "__main__":
    main()
