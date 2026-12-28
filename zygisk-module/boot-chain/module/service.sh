#!/system/bin/sh
MODDIR=${0%/*}
STAGE=observe
. "$MODDIR/common.sh"
# Never compensate for a missing/failed post-fs-data begin with init or stable.
B="$R/$BOOT-begin/1-begin.out"
[ -f "$B" ] && [ ! -L "$B" ] || exit 21
grep -q '"exit":0' "$R/$BOOT-begin/commands.jsonl" || exit 21
grep -q '"guard_verified":true' "$B" || exit 21
capture status "$GUARD" current-status --protocol 1 || exit 21
verified && non_safe || exit 21
# Already stable on this boot: do not increment generation or replace evidence.
grep -q '"pending":true' "$F.out" || exit 0
# service.sh may start well before Android completes boot. Wait for the real
# property, not uptime, then retain the existing two matching framework samples.
# Bounded ten-minute wait; no reset/init/SAFE bypass on failure or timeout.
WAIT=0; BOOT_WAIT_LIMIT=600; SYS=''
while [ "$WAIT" -lt "$BOOT_WAIT_LIMIT" ]; do
 WAIT=$((WAIT+1))
 capture boot-completed getprop sys.boot_completed || exit 21
 SYS=$(cat "$F.out")
 case "$SYS" in 1) break;; ''|0) bounded sleep 1 || exit 21;; *) exit 21;; esac
done
[ "$SYS" = 1 ] || exit 21
PREV=''; I=0; GOOD=0
while [ "$I" -lt 30 ]; do
 I=$((I+1)); OK=1
 capture sys getprop sys.boot_completed || OK=0
 SYS=$(cat "$F.out"); [ "$SYS" = 1 ] || OK=0
 capture dev getprop dev.bootcomplete || OK=0
 DEV=$(cat "$F.out"); case "$DEV" in ''|1) :;; *) OK=0;; esac
 capture activity service check activity || OK=0
 [ "$(cat "$F.out")" = 'Service activity: found' ] || OK=0
 capture ps ps -A -o PID,NAME || OK=0
 PID=''
 while read -r _p _n _rest; do
  if [ "$_n" = "system_server" ]; then PID=$_p; break; fi
 done < "$F.out"
 case "$PID" in ''|*[!0-9]*) OK=0;; esac
 if [ "$OK" = 1 ] && [ -n "$PREV" ] && [ "$PREV" = "$PID" ]; then GOOD=1; break; fi
 if [ "$OK" = 1 ]; then PREV=$PID; else PREV=''; fi
 # A delay only separates observations. It never substitutes for the predicates.
 bounded sleep 1 || exit 21
done
[ "$GOOD" = 1 ] || exit 21
capture final-status "$GUARD" current-status --protocol 1 || exit 21
verified && non_safe || exit 21
# Keep pre-stable event receipt immutable; stable command has a separate appended event.
cp "$D/commands.jsonl" "$D/pre-stable-commands.jsonl" || exit 21
CH=$(hash "$D/pre-stable-commands.jsonl")
[ ${#CH} = 64 ] || exit 21
printf '{"schema":1,"scope":"TRUSTED_ROOT_EVENTS_NOT_ATTESTATION","boot_id":"%s","guard_sha256":"%s","sys_boot_completed":"1","dev_bootcomplete":"%s","activity":"Service activity: found","system_server_pid":"%s","consecutive_matching_samples":2,"final_sample":%s,"commands_sha256":"%s","production_writes":false}\n' "$BOOT" "$EXPECTED" "$DEV" "$PID" "$I" "$CH" > "$D/evidence.json" || exit 21
OBSHASH=$(hash "$D/evidence.json")
[ ${#OBSHASH} = 64 ] || exit 21
printf '%s  evidence.json\n' "$OBSHASH" > "$D/evidence.sha256" || exit 21
# One attempt only. SAFE/permission/timeout errors terminate and cannot trigger retries.
capture stable "$GUARD" stable --protocol 1 --trusted-observation-sha256 "$OBSHASH" || exit 21
verified && non_safe || exit 21
grep -q '"pending":false' "$F.out" || exit 21
grep -q "\"trusted_observation_digest\":\"$OBSHASH\"" "$F.out" || exit 21
exit 0
