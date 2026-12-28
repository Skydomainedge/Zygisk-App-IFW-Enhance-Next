#include "main_zygisk.h"
#include "art_backend.h"
#include "dex.h"
#include <android/log.h>
#include <sys/mman.h>
#include <stdlib.h>
#include <unistd.h>
#include <errno.h>

static Resource *wrap_resource(void *base, size_t length) {
    if (!base || length == 0) return nullptr;
    Resource *r = (Resource *) malloc(sizeof(Resource));
    if (!r) {
        munmap(base, length);
        return nullptr;
    }
    r->base = base;
    r->length = (uint32_t) length;
    return r;
}

void ZygoteLoaderModule::onLoad(zygisk::Api *a, JNIEnv *e) { api = a; env = e; }
void ZygoteLoaderModule::preAppSpecialize(zygisk::AppSpecializeArgs *) {
    api->setOption(zygisk::DLCLOSE_MODULE_LIBRARY);
}
void ZygoteLoaderModule::postAppSpecialize(const zygisk::AppSpecializeArgs *) { api = nullptr; env = nullptr; }

void ZygoteLoaderModule::preServerSpecialize(zygisk::ServerSpecializeArgs *) {
    // Pre runs as UID 0 in u:r:zygote:s0, where SELinux denies direct /data/adb access and
    // security_file_receive denies adb_data_file directory FDs via getModuleDir().
    // Use authenticated Root Companion over Zygisk Unix socket for Guard v1 + verified resources.
    // Never resolve, mutate or publish ART here. Read-only pre table pointer observation only.
    art_backend_observe_pre(env);
    uint64_t start = guard_now_ns();
    errno = 0;
    int sock = api->connectCompanion();
    int conn_errno = sock < 0 ? errno : 0;
    __android_log_print(sock < 0 ? ANDROID_LOG_WARN : ANDROID_LOG_INFO, INTENT_BUILD_TAG,
        "pre_companion euid=%u connected=%d errno=%d",
        (unsigned) geteuid(), sock >= 0, conn_errno);

    void *prop_base = nullptr, *dex_base = nullptr;
    size_t prop_len = 0, dex_len = 0;
    bool guard_ok = guard_companion_fetch(sock, &gate, &prop_base, &prop_len, &dex_base, &dex_len) != 0;
    uint64_t end = guard_now_ns();
    __android_log_print(guard_ok ? ANDROID_LOG_INFO : ANDROID_LOG_WARN, INTENT_BUILD_TAG,
        "guard_pre allowed=%d reason=%s generation=%llu pending=%u pending_count=%u gate_ns=%llu scope=%s",
        guard_ok, gate.reason, (unsigned long long) gate.generation, gate.pending, gate.pending_count,
        (unsigned long long) (end >= start ? end - start : 0), INTENT_GUARD_SCOPE);
    if (!guard_ok) {
        if (gate.directory_operation)
            __android_log_print(ANDROID_LOG_WARN, INTENT_BUILD_TAG,
                "guard_directory operation=%s errno=%d allowed=0 diagnostic_only=1",
                gate.directory_operation, gate.directory_errno);
        return;
    }
    moduleProp = wrap_resource(prop_base, prop_len);
    classesDex = wrap_resource(dex_base, dex_len);
    __android_log_print(moduleProp && classesDex ? ANDROID_LOG_INFO : ANDROID_LOG_WARN, INTENT_BUILD_TAG,
        "pre_resources euid=%u module_prop_mapped=%d prop_len=%zu classes_dex_mapped=%d dex_len=%zu via=COMPANION_VERIFIED_SHA256",
        (unsigned) geteuid(), moduleProp != nullptr, prop_len, classesDex != nullptr, dex_len);
}

void ZygoteLoaderModule::postServerSpecialize(const zygisk::ServerSpecializeArgs *) {
    // Exactly one publication site, after specialization has replaced any pre table.
    // Keep this module and dex mapping resident even on SAFE rejection.
    if (!gate.allowed || !guard_gate_post()) {
        __android_log_print(ANDROID_LOG_WARN, INTENT_BUILD_TAG, "SAFE guard_post snapshot_missing_stale_or_wrong_boot published=0");
    } else if (moduleProp && classesDex) {
        dex_load_and_invoke(env, ".android", classesDex->base, classesDex->length,
                            moduleProp->base, moduleProp->length, 1);
    } else __android_log_print(ANDROID_LOG_WARN, INTENT_BUILD_TAG, "SAFE missing module inputs");
    if (moduleProp) { resource_release(moduleProp); moduleProp = nullptr; }
    api = nullptr; env = nullptr;
}

static void companion_handler(int client_fd) {
    guard_companion_serve(client_fd);
}

REGISTER_ZYGISK_MODULE(ZygoteLoaderModule)
REGISTER_ZYGISK_COMPANION(companion_handler)
