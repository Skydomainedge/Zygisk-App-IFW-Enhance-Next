#!/system/bin/sh
# Manager installer extracts only to MODPATH; never install guard or initialize state.
[ "$(id -u)" = 0 ] || abort ROOT_REQUIRED
[ -n "$MODPATH" ] && [ ! -L "$MODPATH" ] || abort INVALID_MODPATH
[ -f /data/adb/intent-tools-boot-guard/bin/guard ] || abort GUARD_NOT_INSTALLED
H=$(sha256sum /data/adb/intent-tools-boot-guard/bin/guard) || abort HASH_READ_FAILED
[ "${H%% *}" = 141842219379079e2d62020536bb60dd2dd519f8862baaadc6bf86911a994665 ] || abort GUARD_HASH_MISMATCH
set_perm_recursive "$MODPATH" 0 0 0700 0600
set_perm "$MODPATH/post-fs-data.sh" 0 0 0700
set_perm "$MODPATH/service.sh" 0 0 0700
# No init/begin/stable during installation. No writes outside manager's module dir.
