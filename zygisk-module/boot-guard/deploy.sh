#!/system/bin/sh
# Manual root-only binary install/upgrade; startup module is updated separately.
set -eu
[ "$(id -u)" = 0 ] || { echo ROOT_REQUIRED >&2; exit 21; }
UPGRADE=0
if [ "${1:-}" = --upgrade ]; then UPGRADE=1; shift; fi
[ "$#" = 1 ] || { echo 'usage: sh deploy.sh [--upgrade] /absolute/guard-android' >&2; exit 21; }
SRC="$1"
[ -f "$SRC" ] && [ ! -L "$SRC" ] || exit 21
D=/data/adb/intent-tools-boot-guard
for P in /data /data/adb "$D" "$D/bin" "$D/state"; do
 [ ! -L "$P" ] || { echo SYMLINK_REJECTED >&2; exit 21; }
done
umask 077
mkdir -p "$D/bin" "$D/state"
chown 0:0 "$D" "$D/bin" "$D/state"
chmod 0700 "$D" "$D/bin" "$D/state"
# Existing lock/state are NOT overwritten or implicitly reset.
for P in "$D/bin/status" "$D/bin/guard"; do
 [ ! -L "$P" ] || { echo SYMLINK_REJECTED >&2; exit 21; }
 if [ "$UPGRADE" = 1 ]; then
  [ -f "$P" ] && [ "$(stat -c %u "$P")" = 0 ] || { echo UPGRADE_REQUIRES_ROOT_OWNED_INSTALL >&2; exit 21; }
 else
  [ ! -e "$P" ] || { echo EXISTING_INSTALL_REFUSE_OVERWRITE >&2; exit 21; }
 fi
done
T="$D/bin/.status.$$"
G="$D/bin/.guard.$$"
trap 'rm -f "$T" "$G"' EXIT
( set -C; cat "$SRC" > "$T" )
chown 0:0 "$T"; chmod 0700 "$T"
[ "$(sha256sum "$SRC" | cut -d ' ' -f 1)" = "$(sha256sum "$T" | cut -d ' ' -f 1)" ] || exit 21
# Create both names for the new inode before replacing either entry. An interrupted
# two-name upgrade must be retried; never mutate the running old inode in place.
ln "$T" "$G"
mv -f "$G" "$D/bin/guard"
mv -f "$T" "$D/bin/status"
echo 'BINARIES_INSTALLED: state preserved; no init/begin/reset/stable/service/reboot executed; synchronize module hash pin separately.'
