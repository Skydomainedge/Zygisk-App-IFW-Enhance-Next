#include "guard_gate.h"
#include "dex.h"
#include "binder.h"
#include <android/log.h>
#include <stddef.h>

/* Lifecycle-only. A rejected ABI or missing hidden API is SAFE, never abort(). */
void dex_load_and_invoke(JNIEnv *env,const char *package_name,
        const void *dex_block,uint32_t dex_length,
        const void *properties_block,uint32_t properties_length,int use_binder_interceptors) {
    if (!use_binder_interceptors || (*env)->ExceptionCheck(env)) return;
    if ((*env)->PushLocalFrame(env,32)!=JNI_OK) {(*env)->ExceptionClear(env);return;}
    const char *reason="dex setup";
    jclass cl=(*env)->FindClass(env,"java/lang/ClassLoader");
    if (!cl) goto safe;
    jmethodID sys=(*env)->GetStaticMethodID(env,cl,"getSystemClassLoader","()Ljava/lang/ClassLoader;");
    jmethodID load=(*env)->GetMethodID(env,cl,"loadClass","(Ljava/lang/String;)Ljava/lang/Class;");
    if (!sys || !load) goto safe;
    jobject parent=(*env)->CallStaticObjectMethod(env,cl,sys);
    if (!parent || (*env)->ExceptionCheck(env)) goto safe;
    jclass memory=(*env)->FindClass(env,"dalvik/system/InMemoryDexClassLoader");
    if (!memory) goto safe;
    jmethodID ctor=(*env)->GetMethodID(env,memory,"<init>","(Ljava/nio/ByteBuffer;Ljava/lang/ClassLoader;)V");
    if (!ctor) goto safe;
    jobject bytes=(*env)->NewDirectByteBuffer(env,(void *)dex_block,dex_length);
    if (!bytes) goto safe;
    jobject loader=(*env)->NewObject(env,memory,ctor,bytes,parent);
    if (!loader || (*env)->ExceptionCheck(env)) goto safe;
    jstring name=(*env)->NewStringUTF(env,"com.github.kr328.zloader.internal.Loader");
    if (!name) goto safe;
    jclass entry=(*env)->CallObjectMethod(env,loader,load,name);
    if (!entry || (*env)->ExceptionCheck(env)) goto safe;
    jmethodID invoke=(*env)->GetStaticMethodID(env,entry,"load","(Ljava/lang/String;Ljava/nio/ByteBuffer;Z)V");
    if (!invoke) goto safe;
    jstring process=(*env)->NewStringUTF(env,package_name);
    jobject props=(*env)->NewDirectByteBuffer(env,(void *)properties_block,properties_length);
    if (!process || !props || (*env)->ExceptionCheck(env)) goto safe;
    reason="ART/PLAIN_ART_JNI/override==0 or Binder API rejected";
    if (binder_interceptors_init(env,entry)) goto safe;
    (*env)->CallStaticVoidMethod(env,entry,invoke,process,props,JNI_TRUE);
    if ((*env)->ExceptionCheck(env)) {reason="business entry (resident table retained)";goto safe;}
    __android_log_print(ANDROID_LOG_INFO,INTENT_BUILD_TAG,"postServerSpecialize table published; business entry invoked (not runtime acceptance)");
    (*env)->PopLocalFrame(env,NULL);return;
safe:
    if ((*env)->ExceptionCheck(env)) (*env)->ExceptionClear(env);
    __android_log_print(ANDROID_LOG_WARN,INTENT_BUILD_TAG,"SAFE %s",reason);
    (*env)->PopLocalFrame(env,NULL);
}
