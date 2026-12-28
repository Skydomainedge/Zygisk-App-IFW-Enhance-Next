#pragma once

#include <android/log.h>
#include <stdlib.h>

#ifdef __cplusplus
extern "C" {
#endif

#include "guard_gate.h"
#if GUARD_BYPASS_SCENARIO_TEST
#define TAG INTENT_BUILD_TAG
#else
#define TAG "ZygoteLoader[Native]"
#endif

#ifdef DEBUG
#define LOGD(...) __android_log_print(ANDROID_LOG_DEBUG, TAG, __VA_ARGS__)
#define LOGF(...) do { __android_log_print(ANDROID_LOG_FATAL, TAG, __VA_ARGS__); abort(); } while (0)
#else
#define LOGD(...)
#define LOGF(...) abort()
#endif

#define fatal_assert(expr) if (!(expr)) LOGF("!(" #expr ")")

#ifdef __cplusplus
};
#endif
