# Zygisk Root Companion IPC & Resource Gate Contract

## Why Root Companion Is Required
In `preServerSpecialize`, even when `euid == 0`, `system_server`'s Zygote parent runs in SELinux domain `u:r:zygote:s0`, which is denied `search`/`open` on `/data/adb` (`system_data_root_file` / `adb_data_file`) and fails `SCM_RIGHTS` FD passing (`MSG_CTRUNC`). Opening `/data` directly in `pre` violates SELinux Enforcing.

## Protocol Guarantees
1. **Peer Authentication**: Companion verifies `getsockopt(fd, SOL_SOCKET, SO_PEERCRED)` requiring `cred.uid == 0 && cred.gid == 0 && cred.pid > 1`.
2. **Bounded I/O**: Both client and companion enforce `SO_RCVTIMEO` and `SO_SNDTIMEO` (2 seconds) and strict payload length bounds.
3. **Compile-Time Fixed Paths**: Client sends ONLY a fixed opcode; companion NEVER accepts client-supplied paths or arbitrary FDs. Companion opens fixed module dir & Guard state dir with `O_NOFOLLOW` / `O_CLOEXEC`.
4. **Integrity & Guard Enforcement**:
   - Companion reads current `/proc/sys/kernel/random/boot_id` and validates Guard v1 state (schema, SHA-256 digest, non-`READ_ONLY_SAFE`, current boot match).
   - Companion streams `module.prop` and `classes.dex` bytes to the loader, which validates expected compile-time SHA-256 before loading in `postServerSpecialize`.
5. **Fail-Closed**: Any socket error, timeout, hash mismatch, or `READ_ONLY_SAFE` latch results in `allowed=0`, zero ART publication, and clean `system_server` boot.
