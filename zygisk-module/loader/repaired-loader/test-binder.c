// Original test code, ISC. White-box unit test of patched MIT upstream binder.c.
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include "cpp/binder.c"
int art_backend_resolve(JNIEnv *e,struct ArtBackend *a){(void)e;(void)a;return 1;}
int art_backend_publish(JNIEnv *e,const struct ArtBackend *a,const struct JNINativeInterface *t){(void)e;(void)a;(void)t;return 1;}
static struct JNINativeInterface_ table;
static jobject source=(jobject)(uintptr_t)1,target=(jobject)(uintptr_t)2;
static jobject data_obj=(jobject)(uintptr_t)3,reply_obj=(jobject)(uintptr_t)4;
static int calls,maps,deletes,exception,seen_code,seen_flags,fail_map;
static jlong seen_data,seen_reply;
static jobject seen_receiver;
static jboolean check(JNIEnv *env){(void)env;return exception;}
static jint calling_uid=10001;
static jint uid(JNIEnv *e,jclass c,jmethodID m,...){(void)e;(void)c;(void)m;return calling_uid;}
static jboolean same(JNIEnv *e,jobject a,jobject b){(void)e;return a==b;}
static jboolean instance(JNIEnv *env,jobject o,jclass c){(void)env;(void)c;return o==source||o==target;}
static jobject global(JNIEnv *e,jobject o){(void)e;return o;}
static void delete_global(JNIEnv *e,jobject o){(void)e;(void)o;}
static jint monitor(JNIEnv *env,jobject o){(void)env;(void)o;return JNI_OK;}
static jobject get(JNIEnv *env,jobject o){(void)env;(void)o;++maps;if(fail_map){exception=1;return NULL;}return target;}
static void del(JNIEnv *env,jobject o){(void)env;assert(o==target);++deletes;}
static jboolean next_v(JNIEnv *env,jobject o,jmethodID m,va_list a){
 (void)env;(void)m;++calls;seen_receiver=o;seen_code=va_arg(a,jint);seen_data=va_arg(a,jlong);seen_reply=va_arg(a,jlong);seen_flags=va_arg(a,jint);return JNI_TRUE;
}
static jboolean next_a(JNIEnv *env,jobject o,jmethodID m,const jvalue *a){
 (void)env;(void)m;++calls;seen_receiver=o;seen_code=a[0].i;seen_data=a[1].j;seen_reply=a[2].j;seen_flags=a[3].i;return JNI_TRUE;
}
static jlong field(JNIEnv *e,jobject o,jfieldID f){(void)e;(void)f;assert(o==data_obj||o==reply_obj);return o==data_obj?0x1122334455667788LL:0x7766554433221100LL;}
static jboolean via_v(JNIEnv *e,jobject o,jmethodID m,...){va_list a;va_start(a,m);jboolean r=replaced_call_boolean_method_v(e,o,m,a);va_end(a);return r;}
int main(void){
 table.NewGlobalRef=global;table.DeleteGlobalRef=delete_global;table.ExceptionCheck=check;table.IsInstanceOf=instance;table.MonitorEnter=monitor;table.MonitorExit=monitor;table.NewLocalRef=get;table.CallStaticIntMethod=uid;table.IsSameObject=same;table.DeleteLocalRef=del;table.CallBooleanMethodV=next_v;table.CallBooleanMethodA=next_a;table.GetLongField=field;
 JNIEnv env=&table;original_jni_env=&table;m_exec_transact=(jmethodID)(uintptr_t)9;
 assert(binder_interceptors_init(&env,NULL)==2);
 assert(binder_interceptors_init(&env,(jclass)(uintptr_t)99)==2);
 static const jint codes[]={42};verified_codes=codes;verified_code_count=1;
 assert(jni_register_redirect(&env,NULL,source,target));
 assert(!jni_register_redirect(&env,NULL,source,target));
 jvalue a[4]={0};a[0].i=43;a[1].j=0x1122334455667788LL;a[2].j=0x7766554433221100LL;
 assert(replaced_call_boolean_method_a(&env,source,m_exec_transact,a));assert(maps==0&&calls==1&&seen_receiver==source);
 assert(via_v(&env,source,m_exec_transact,(jint)43,a[1].j,a[2].j,(jint)0));assert(maps==0&&seen_reply==a[2].j);
 assert(replaced_call_boolean_method(&env,source,m_exec_transact,(jint)42,a[1].j,a[2].j,(jint)1));assert(maps==0&&seen_flags==1);
 assert(replaced_call_boolean_method(&env,source,m_exec_transact,(jint)42,a[1].j,a[2].j,(jint)0x11));assert(maps==0&&seen_flags==0x11);
 assert(replaced_call_boolean_method(&env,source,m_exec_transact,(jint)42,a[1].j,a[2].j,(jint)0x04));assert(maps==0&&seen_flags==0x04);
 assert(via_v(&env,source,m_exec_transact,(jint)42,a[1].j,a[2].j,(jint)0));assert(maps==1&&deletes==1&&seen_receiver==target&&seen_code==42&&seen_data==a[1].j&&seen_reply==a[2].j);
 assert(via_v(&env,source,m_exec_transact,(jint)42,a[1].j,a[2].j,(jint)0x10));assert(maps==2&&deletes==2&&seen_receiver==target&&seen_flags==0x10);
 assert(via_v(&env,source,m_exec_transact,(jint)42,a[1].j,a[2].j,(jint)0x32));assert(maps==3&&deletes==3&&seen_receiver==target&&seen_flags==0x32);
 a[0].i=42;assert(replaced_call_boolean_method_a(&env,source,m_exec_transact,a));assert(maps==4&&deletes==4&&seen_receiver==target);
 routing=1;assert(replaced_call_boolean_method_a(&env,source,m_exec_transact,a));routing=0;assert(maps==4&&seen_receiver==source);
 exception=1;assert(replaced_call_boolean_method_a(&env,source,m_exec_transact,a));exception=0;assert(maps==4&&seen_receiver==source);
 int prev_maps=maps;
 calling_uid=2000;assert(replaced_call_boolean_method_a(&env,source,m_exec_transact,a));assert(maps==prev_maps&&seen_receiver==source);
 calling_uid=0;assert(replaced_call_boolean_method_a(&env,source,m_exec_transact,a));assert(maps==prev_maps&&seen_receiver==source);calling_uid=10001;
 a[0].i=0x5f444d50;assert(replaced_call_boolean_method_a(&env,source,m_exec_transact,a));assert(maps==prev_maps&&seen_receiver==source);a[0].i=42;
 int previous=calls; fail_map=1;
 assert(!replaced_call_boolean_method_a(&env,source,m_exec_transact,a));assert(calls==previous&&exception==1);fail_map=0;exception=0;
 // Private map infrastructure failure never retries the original after a failed route.
 previous=calls;
 assert(jni_call_exec_transact(&env,NULL,source,42,data_obj,reply_obj,0));assert(calls==previous+1&&maps==5&&seen_receiver==source&&seen_data==a[1].j&&seen_reply==a[2].j);
 assert(jni_call_exec_transact(&env,NULL,source,42,data_obj,NULL,0));assert(seen_reply==0);
 assert(jni_call_exec_transact(&env,NULL,source,42,NULL,reply_obj,0));assert(seen_data==0&&seen_reply==a[2].j);
 assert(!jni_unregister_redirect(&env,NULL,target));
 assert(jni_unregister_redirect(&env,NULL,source));
 assert(!jni_unregister_redirect(&env,NULL,source));
 previous=maps;assert(replaced_call_boolean_method_a(&env,source,m_exec_transact,a));assert(maps==previous&&seen_receiver==source);
 assert(!jni_register_redirect(&env,NULL,source,target)); // bounded, never republish/delete in-flight refs
 printf("PASS patched binder: V/A/ellipsis code gate, va_copy preserves IJJI, flags/oneway bypass, reentry/pending bypass, direct delegate exactly once, reply!=data, null reply, SAFE resolver rejection, root/shell/dump bypass, lock-free cached PMS target\n");
}
