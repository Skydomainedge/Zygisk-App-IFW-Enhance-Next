#pragma once
#include "main.h"
#include "guard_gate.h"
#include "ext/zygisk.hpp"
class ZygoteLoaderModule final : public zygisk::ModuleBase {
public:
    void onLoad(zygisk::Api *,JNIEnv *) override;
    void preAppSpecialize(zygisk::AppSpecializeArgs *) override;
    void postAppSpecialize(const zygisk::AppSpecializeArgs *) override;
    void preServerSpecialize(zygisk::ServerSpecializeArgs *) override;
    void postServerSpecialize(const zygisk::ServerSpecializeArgs *) override;
private:
    zygisk::Api *api=nullptr;
    JNIEnv *env=nullptr;
    GuardGate gate={};
    Resource *moduleProp=nullptr,*classesDex=nullptr;
};
