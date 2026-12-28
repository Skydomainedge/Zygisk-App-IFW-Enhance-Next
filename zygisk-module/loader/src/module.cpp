// SPDX-License-Identifier: ISC
#include <sys/types.h>
#include <stdint.h>
#include "zygisk.hpp"
#include "adapter.hpp"
namespace production_adapter {
// Lifecycle callbacks run serially. No background thread and no retained JNIEnv/API.
static Status current=Status::unloaded;
Status status() noexcept { return current; }
class Module final : public zygisk::ModuleBase {
    zygisk::Api* api_=nullptr;
public:
    void onLoad(zygisk::Api* api, JNIEnv*) override {
        api_=api; current=Status::loaded;
    }
    void preAppSpecialize(zygisk::AppSpecializeArgs*) override {
        current=Status::unsupported_process;
        api_->setOption(zygisk::DLCLOSE_MODULE_LIBRARY);
    }
    void preServerSpecialize(zygisk::ServerSpecializeArgs*) override {
        // Only fixed capability report; never transfers dex, config, commands or policy.
        current=query_companion(api_->connectCompanion())
            ? Status::blocked_missing_transaction_and_loader_api : Status::companion_unavailable;
        // No hooks or callbacks remain installed, so unload is safe.
        api_->setOption(zygisk::DLCLOSE_MODULE_LIBRARY);
    }
    void postServerSpecialize(const zygisk::ServerSpecializeArgs*) override {
        // No business injection. postServerSpecialize is NOT services-ready.
        api_=nullptr;
    }
    void postAppSpecialize(const zygisk::AppSpecializeArgs*) override { api_=nullptr; }
};
}
REGISTER_ZYGISK_MODULE(production_adapter::Module)
REGISTER_ZYGISK_COMPANION(production_adapter::serve_companion)
