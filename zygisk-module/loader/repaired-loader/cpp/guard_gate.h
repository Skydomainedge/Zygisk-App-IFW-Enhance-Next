#pragma once
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
struct GuardGate {
 int allowed;
 uint32_t pending,pending_count;
 uint64_t generation,checked_ns;
 char boot[37];
 const char *reason;
 /* Directory diagnostics only: errno=0 for a non-syscall validation failure. */
 int directory_errno;
 const char *directory_operation;
};
/* Read-only current-status equivalent, pre root. No subprocesses or guard mutation. */
int guard_gate_pre(struct GuardGate *);
/* Authenticated Root Companion client/server for preServerSpecialize resource & state relay. */
void guard_companion_serve(int client_fd);
int guard_companion_fetch(int sock_fd, struct GuardGate *g,
                          void **prop_base, size_t *prop_len,
                          void **dex_base, size_t *dex_len);
/* Same-boot/fresh pre-root snapshot required at post entry and actual publication. */
int guard_gate_post(void);
uint64_t guard_now_ns(void);
#ifdef __cplusplus
}
#endif

/* Deliberate build-time opt-in only; never controlled by device state. */
#ifndef GUARD_BYPASS_SCENARIO_TEST
#define GUARD_BYPASS_SCENARIO_TEST 0
#endif
#if GUARD_BYPASS_SCENARIO_TEST != 0 && GUARD_BYPASS_SCENARIO_TEST != 1
#error GUARD_BYPASS_SCENARIO_TEST_must_be_zero_or_one
#endif
#if GUARD_BYPASS_SCENARIO_TEST
#define INTENT_BUILD_TAG "GUARD_DISABLED_TEST_ONLY"
#define INTENT_GUARD_SCOPE "GUARD_DISABLED_TEST_ONLY_COMPANION_BOOT_FRESH_SNAPSHOT"
#define INTENT_MODULE_DIR "/data/adb/modules/intent_guard_disabled_scenario_test"
#else
#define INTENT_BUILD_TAG "IntentProduction"
#define INTENT_GUARD_SCOPE "COMPANION_ROOT_CURRENT_STATUS_SNAPSHOT"
#define INTENT_MODULE_DIR "/data/adb/modules/intent_startup_observer"
#endif
