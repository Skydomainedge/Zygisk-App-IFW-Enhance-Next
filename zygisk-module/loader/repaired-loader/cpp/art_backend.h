#pragma once
#include <jni.h>
#include <stdbool.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
struct ArtBackend {
    const struct JNINativeInterface *original;
    const struct JNINativeInterface *(*get_table)(bool check_jni);
    void (*set_override)(const struct JNINativeInterface *);
};
/* Dynamic SDK 32-36 ART backend: zero hardcoded ROM offsets; enforces PLAIN_ART_JNI + override==0. */
void art_backend_observe_pre(JNIEnv *);
int art_backend_resolve(JNIEnv *, struct ArtBackend *);
int art_backend_publish(JNIEnv *, const struct ArtBackend *, const struct JNINativeInterface *);
#ifdef __cplusplus
}
#endif
