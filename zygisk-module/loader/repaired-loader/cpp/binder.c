#include "binder.h"
#include "art_backend.h"
#include "guard_gate.h"
#ifdef __ANDROID__
#include <android/log.h>
#endif
#include <stdatomic.h>

#include <malloc.h>
#include <string.h>
#include <stdarg.h>

static jclass c_binder;
static jmethodID m_exec_transact;
static jmethodID m_calling_uid;
static jfieldID f_native_ptr;
static jobject redirect_source, redirect_target;
static _Atomic int redirect_enabled;
static struct JNINativeInterface resident_table;
static jint code_storage[3];

static const struct JNINativeInterface *original_jni_env;

// Codes and original table freeze before the one postServerSpecialize publication.
static const jint *verified_codes;
static size_t verified_code_count;
static _Thread_local int routing;
#ifdef __ANDROID__
static _Atomic int logged_first_hit;
#endif
/* Allow only verified synchronous Android Binder transaction flags:
 * 0x10 = TF_ACCEPT_FDS (set by IPCThreadState on all sync IPC),
 * 0x02 = IBinder.FLAG_COLLECT_NOTED_APP_OPS,
 * 0x20 = TF_CLEAR_BUF.
 * Strictly reject TF_ONE_WAY (0x01) and all other flag bits. */
static const jint ALLOWED_SYNC_FLAGS = 0x10 | 0x02 | 0x20;
static int code_allowed(jint code, jint flags) {
    if ((flags & ~ALLOWED_SYNC_FLAGS) != 0) return 0;
    for (size_t i = 0; i < verified_code_count; ++i)
        if (verified_codes[i] == code) return 1;
    return 0;
}
static int code_in_verified(jint code) {
    for (size_t i = 0; i < verified_code_count; ++i)
        if (verified_codes[i] == code) return 1;
    return 0;
}
static jobject select_receiver(JNIEnv *env, jobject obj, jmethodID method, jint code, jint flags) {
    // Non-target calls never touch Java magic map/proxy or decode/rebuild a Parcel.
    if (method != m_exec_transact || obj == NULL || routing || !code_in_verified(code)
        || original_jni_env->ExceptionCheck(env)) return obj;
    if (!atomic_load_explicit(&redirect_enabled,memory_order_acquire) ||
        !original_jni_env->IsSameObject(env,obj,redirect_source)) return obj;
    if (!code_allowed(code, flags)) {
#ifdef __ANDROID__
        if (!atomic_exchange_explicit(&logged_first_hit, 1, memory_order_relaxed)) {
            __android_log_print(ANDROID_LOG_INFO, INTENT_BUILD_TAG,
                "binder_route_sample code=%d flags=0x%x uid=-1 routed=0 reason=FLAGS",
                (int)code, (unsigned)flags);
        }
#endif
        return obj;
    }
    routing = 1;
    jint uid=original_jni_env->CallStaticIntMethod(env,c_binder,m_calling_uid);
    if (original_jni_env->ExceptionCheck(env)) { routing=0; return NULL; }
    if (uid==0 || uid==2000) { routing=0; return obj; }
    jobject target=original_jni_env->NewLocalRef(env,redirect_target);
    routing=0;
#ifdef __ANDROID__
    if (!atomic_exchange_explicit(&logged_first_hit, 1, memory_order_relaxed)) {
        __android_log_print(ANDROID_LOG_INFO, INTENT_BUILD_TAG,
            "binder_route_sample code=%d flags=0x%x uid=%d routed=%d",
            (int)code, (unsigned)flags, (int)uid, target != NULL ? 1 : 0);
    }
#endif
    if (!target) return NULL; // never replay an attempted route

    return target ? target : obj;
}
static jboolean replaced_call_boolean_method_v(JNIEnv *env, jobject obj, jmethodID method, va_list args) {
    if (method != m_exec_transact || !obj || routing || !verified_code_count)
        return original_jni_env->CallBooleanMethodV(env,obj,method,args);
    va_list copy; va_copy(copy,args);
    jint code = va_arg(copy,jint);
    (void)va_arg(copy,jlong); (void)va_arg(copy,jlong);
    jint flags = va_arg(copy,jint); va_end(copy);
    jobject receiver = select_receiver(env,obj,method,code,flags);
    if (!receiver) return JNI_FALSE;
    // Reentry guard covers the whole delegate invocation, including proxy -> original.
    int saved = routing; routing = 1;
    jboolean result = original_jni_env->CallBooleanMethodV(env,receiver,method,args);
    routing = saved;
    if (receiver != obj) original_jni_env->DeleteLocalRef(env,receiver);
    return result;
}
static jboolean replaced_call_boolean_method_a(JNIEnv *env,jobject obj,jmethodID method,const jvalue *args) {
    if (method != m_exec_transact || !obj || routing || !verified_code_count)
        return original_jni_env->CallBooleanMethodA(env,obj,method,args);
    jobject receiver=select_receiver(env,obj,method,args[0].i,args[3].i);
    if (!receiver) return JNI_FALSE;
    int saved=routing; routing=1;
    jboolean result=original_jni_env->CallBooleanMethodA(env,receiver,method,args);
    routing=saved;
    if (receiver != obj) original_jni_env->DeleteLocalRef(env,receiver);
    return result;
}
static jboolean replaced_call_boolean_method(JNIEnv *env,jobject obj,jmethodID method,...) {
    va_list args;va_start(args,method);
    jboolean result=replaced_call_boolean_method_v(env,obj,method,args);
    va_end(args);return result;
}

static jboolean JNICALL invoke_next_call_boolean_method(
        JNIEnv *env,
        jobject obj,
        jmethodID method,
        ...
) {
    va_list args;
    va_start(args, method);
    jboolean ret = original_jni_env->CallBooleanMethodV(env, obj, method, args);
    va_end(args);
    return ret;
}

static jboolean JNICALL jni_call_exec_transact(
        JNIEnv *env,
        jclass clazz,
        jobject binder,
        jint code,
        jobject data,
        jobject reply,
        jint flags
) {
    (void) clazz;
    jlong data_ptr = 0;
    if (data != NULL) {
        data_ptr = original_jni_env->GetLongField(env, data, f_native_ptr);
    }

    jlong reply_ptr = 0;
    if (reply != NULL) {
        reply_ptr = original_jni_env->GetLongField(env, reply, f_native_ptr);
    }

    if (original_jni_env->ExceptionCheck(env)) return JNI_FALSE;
    return invoke_next_call_boolean_method(
            env,
            binder,
            m_exec_transact,
            code,
            data_ptr,
            reply_ptr,
            flags
    );
}

/* Registration is cold, serialized by Loader. One PMS binding, process lifetime.
 * Global refs deliberately remain valid after disable while in-flight calls finish.
 * No mutex, map lookup, allocation of native records or blocking I/O on dispatch. */
static jboolean JNICALL jni_register_redirect(JNIEnv *env,jclass clazz,jobject source,jobject target) {
    (void)clazz;
    if (!source || !target || redirect_source ||
        !original_jni_env->IsInstanceOf(env,source,c_binder) ||
        !original_jni_env->IsInstanceOf(env,target,c_binder)) return JNI_FALSE;
    jobject s=original_jni_env->NewGlobalRef(env,source);
    if (!s) return JNI_FALSE;
    jobject t=original_jni_env->NewGlobalRef(env,target);
    if (!t) {original_jni_env->DeleteGlobalRef(env,s);return JNI_FALSE;}
    redirect_source=s;redirect_target=t;
    atomic_store_explicit(&redirect_enabled,1,memory_order_release);
    return JNI_TRUE;
}
static jboolean JNICALL jni_unregister_redirect(JNIEnv *env,jclass clazz,jobject source) {
    (void)clazz;
    if (!source || !atomic_load_explicit(&redirect_enabled,memory_order_acquire) ||
        !original_jni_env->IsSameObject(env,source,redirect_source)) return JNI_FALSE;
    return atomic_exchange_explicit(&redirect_enabled,0,memory_order_acq_rel)?JNI_TRUE:JNI_FALSE;
}
int binder_interceptors_init(JNIEnv *env, jclass c_loader) {
    if (!c_loader) return 2;
    struct ArtBackend art={0};
    if (art_backend_resolve(env,&art)) return 2; // SAFE: no publication
    original_jni_env=art.original;
    jclass binder=(*env)->FindClass(env,"android/os/Binder");
    jclass parcel=(*env)->FindClass(env,"android/os/Parcel");
    jclass pm=(*env)->FindClass(env,"android/content/pm/IPackageManager$Stub");
    if (!binder || !parcel || !pm || (*env)->ExceptionCheck(env)) goto safe;
    m_exec_transact=(*env)->GetMethodID(env,binder,"execTransact","(IJJI)Z");
    m_calling_uid=(*env)->GetStaticMethodID(env,binder,"getCallingUid","()I");
    f_native_ptr=(*env)->GetFieldID(env,parcel,"mNativePtr","J");
    if (!m_exec_transact || !m_calling_uid || !f_native_ptr) goto safe;
    const char *names[]={"TRANSACTION_queryIntentActivities","TRANSACTION_queryIntentActivityOptions","TRANSACTION_queryIntentServices"};
    size_t code_count=0;
    for(size_t i=0;i<3;i++) {
        jfieldID f=(*env)->GetStaticFieldID(env,pm,names[i],"I");
        if (!f) {
            if ((*env)->ExceptionCheck(env)) (*env)->ExceptionClear(env);
            if (i==0) goto safe; /* queryIntentActivities is mandatory */
            continue;
        }
        jint code=(*env)->GetStaticIntField(env,pm,f);
        if ((*env)->ExceptionCheck(env) || code<1 || code>0x00ffffff) goto safe;
        for(size_t j=0;j<code_count;j++) if(code_storage[j]==code) goto safe;
        code_storage[code_count++]=code;
    }
    if (code_count==0) goto safe;
    c_binder=(*env)->NewGlobalRef(env,binder);
    if (!c_binder) goto safe;
    static const JNINativeMethod methods[]={
        {"nativeCallExecTransact","(Landroid/os/Binder;ILandroid/os/Parcel;Landroid/os/Parcel;I)Z",(void *)&jni_call_exec_transact},
        {"nativeRegisterRedirectBinder","(Landroid/os/Binder;Landroid/os/Binder;)Z",(void *)&jni_register_redirect},
        {"nativeUnregisterRedirectBinder","(Landroid/os/Binder;)Z",(void *)&jni_unregister_redirect}
    };
    if ((*env)->RegisterNatives(env,c_loader,methods,sizeof(methods)/sizeof(methods[0]))) goto safe;
    resident_table=*original_jni_env;
    resident_table.CallBooleanMethodV=&replaced_call_boolean_method_v;
    resident_table.CallBooleanMethodA=&replaced_call_boolean_method_a;
    resident_table.CallBooleanMethod=&replaced_call_boolean_method;
    verified_codes=code_storage;verified_code_count=code_count;
    if (art_backend_publish(env,&art,&resident_table)) goto safe;
#ifdef __ANDROID__
    __android_log_print(ANDROID_LOG_INFO, INTENT_BUILD_TAG,
        "binder_init codes=%zu c0=%d c1=%d c2=%d",
        code_count, (int)code_storage[0],
        code_count > 1 ? (int)code_storage[1] : -1,
        code_count > 2 ? (int)code_storage[2] : -1);
#endif
    return 0;
safe:
    verified_code_count=0;
    if ((*env)->ExceptionCheck(env)) (*env)->ExceptionClear(env);
    if (c_binder) {(*env)->DeleteGlobalRef(env,c_binder);c_binder=NULL;}
    return 2;
}
