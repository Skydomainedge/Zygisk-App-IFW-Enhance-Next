# Sourced only by root lifecycle scripts. No environment configuration accepted.
PATH=/system/bin:/system/xbin
export PATH
umask 077
GUARD=/data/adb/intent-tools-boot-guard/bin/guard
EXPECTED=141842219379079e2d62020536bb60dd2dd519f8862baaadc6bf86911a994665
BOOT_FILE=/proc/sys/kernel/random/boot_id
bounded() { /system/bin/toybox timeout -s KILL 3 "$@"; }
hash() { sha256sum "$1" | cut -d ' ' -f 1; }
[ "$(id -u)" = 0 ] || exit 21
for p in /data /data/adb /data/adb/intent-tools-boot-guard /data/adb/intent-tools-boot-guard/bin "$GUARD" "$MODDIR"; do
 [ ! -L "$p" ] || exit 21
done
[ -f "$GUARD" ] && [ -x "$GUARD" ] || exit 21
[ "$(bounded sha256sum "$GUARD" | cut -d ' ' -f 1)" = "$EXPECTED" ] || exit 21
BOOT=$(bounded cat "$BOOT_FILE") || exit 21
case "$BOOT" in *[!a-f0-9-]*|'') exit 21;; esac
[ ${#BOOT} = 36 ] || exit 21
R="$MODDIR/runtime"
[ ! -L "$R" ] || exit 21
mkdir -p "$R" || exit 21
chmod 0700 "$R" || exit 21
# Each stage is once per boot. Existing receipts refuse replay; never overwrite history.
D="$R/$BOOT-$STAGE"
mkdir "$D" || exit 21
chmod 0700 "$D" || exit 21
N=0
capture() {
 N=$((N+1)); F="$D/$N-$1"; shift
 printf '%s\n' "$@" > "$F.argv" || return 21
 AH=$(hash "$F.argv")
 bounded "$@" > "$F.out" 2> "$F.err"; RC=$?
 OH=$(hash "$F.out"); EH=$(hash "$F.err")
 [ ${#AH} = 64 ] && [ ${#OH} = 64 ] && [ ${#EH} = 64 ] || return 21
 printf '{"event":%s,"argv_sha256":"%s","exit":%s,"stdout_sha256":"%s","stderr_sha256":"%s"}\n' "$N" "$AH" "$RC" "$OH" "$EH" >> "$D/commands.jsonl" || return 21
 return "$RC"
}
verified() {
 grep -q '"guard_verified":true' "$F.out" &&
 grep -q '"production_writes":false' "$F.out" &&
 grep -q '"persisted_policy":"PRODUCTION_BLOCKED"' "$F.out" &&
 grep -q "\"boot_id\":\"$BOOT\"" "$F.out"
}
non_safe() { grep -q '"state":"READ_ONLY_PRODUCTION_BLOCKED"' "$F.out"; }
