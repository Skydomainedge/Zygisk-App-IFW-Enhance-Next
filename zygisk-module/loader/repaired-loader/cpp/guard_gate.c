#define _GNU_SOURCE 1
/* Read-only schema v1 adapter + authenticated Zygisk Root Companion relay.
 * No guard execution, writes, reset, begin or stable.
 * Production: safe latch, current boot, pending/count, integrity and permissions NEVER bypass.
 * Explicit GUARD_BYPASS_SCENARIO_TEST omits persistent state reads, not boot/fresh/integrity checks.
 * Companion strictly binds compile-time fixed module & state directories, verifies SO_PEERCRED
 * (uid=0, gid=0, pid>1), enforces socket timeouts, never accepts client paths/FDs, and checks
 * streaming SHA-256 on both ends over an authenticated Unix domain socket.
 */
#include "guard_gate.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <errno.h>
#include <time.h>

#define MAX_BOOTS 128
#define POLICY 0x50424c4bu
#define DEFAULT_DIR "/data/adb/intent-tools-boot-guard/state"
#define INTENT_COMPANION_MAGIC_REQ  0x49465743u
#define INTENT_COMPANION_MAGIC_RESP 0x49465752u
#define INTENT_COMPANION_VERSION    1u
#define INTENT_PROP_CAP             16384u
#define INTENT_DEX_CAP              (4u * 1024u * 1024u)
#define INTENT_SOCKET_TIMEOUT_SEC   2

typedef struct { uint32_t magic,version,policy,safe,pending,count,n,reason; uint64_t generation; char boot[37],history[MAX_BOOTS][37],evidence[65]; } State;
typedef struct { State state; unsigned char hash[32]; } Envelope;

static const uint32_t K[64]={0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2};
static uint32_t rr(uint32_t x,unsigned n){return(x>>n)|(x<<(32-n));}

typedef struct {
 uint32_t h[8];
 uint64_t total;
 unsigned char buf[64];
 size_t used;
} Sha256Ctx;

static void sha_block(Sha256Ctx *ctx, const unsigned char b[64]) {
 uint32_t w[64];
 for(int i=0;i<16;i++){size_t j=(size_t)i*4;w[i]=((uint32_t)b[j]<<24)|((uint32_t)b[j+1]<<16)|((uint32_t)b[j+2]<<8)|b[j+3];}
 for(int i=16;i<64;i++){uint32_t a=w[i-15],c=w[i-2];w[i]=w[i-16]+(rr(a,7)^rr(a,18)^(a>>3))+w[i-7]+(rr(c,17)^rr(c,19)^(c>>10));}
 uint32_t a=ctx->h[0],b1=ctx->h[1],c=ctx->h[2],d=ctx->h[3],e=ctx->h[4],f=ctx->h[5],g=ctx->h[6],z=ctx->h[7];
 for(int i=0;i<64;i++){uint32_t t=z+(rr(e,6)^rr(e,11)^rr(e,25))+((e&f)^(~e&g))+K[i]+w[i];uint32_t u=(rr(a,2)^rr(a,13)^rr(a,22))+((a&b1)^(a&c)^(b1&c));z=g;g=f;f=e;e=d+t;d=c;c=b1;b1=a;a=t+u;}
 ctx->h[0]+=a;ctx->h[1]+=b1;ctx->h[2]+=c;ctx->h[3]+=d;ctx->h[4]+=e;ctx->h[5]+=f;ctx->h[6]+=g;ctx->h[7]+=z;
}
static void sha_init(Sha256Ctx *ctx) {
 static const uint32_t init[8]={0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
 memcpy(ctx->h,init,sizeof(init));ctx->total=0;ctx->used=0;
}
static void sha_update(Sha256Ctx *ctx, const void *data, size_t len) {
 const unsigned char *p=(const unsigned char *)data;
 ctx->total+=len;
 if(ctx->used) {
  size_t take=64-ctx->used;if(take>len)take=len;
  memcpy(ctx->buf+ctx->used,p,take);ctx->used+=take;p+=take;len-=take;
  if(ctx->used==64){sha_block(ctx,ctx->buf);ctx->used=0;}
 }
 while(len>=64){sha_block(ctx,p);p+=64;len-=64;}
 if(len){memcpy(ctx->buf,p,len);ctx->used=len;}
}
static void sha_final(Sha256Ctx *ctx, unsigned char out[32]) {
 uint64_t bits=ctx->total*8;
 ctx->buf[ctx->used++]=0x80;
 if(ctx->used>56){memset(ctx->buf+ctx->used,0,64-ctx->used);sha_block(ctx,ctx->buf);ctx->used=0;}
 memset(ctx->buf+ctx->used,0,56-ctx->used);
 for(int i=0;i<8;i++)ctx->buf[63-i]=(unsigned char)(bits>>(8*i));
 sha_block(ctx,ctx->buf);
 for(int i=0;i<32;i++)out[i]=(unsigned char)(ctx->h[i/4]>>(24-8*(i%4)));
}
static void sha(const void *data,size_t len,unsigned char out[32]) {
 Sha256Ctx ctx;sha_init(&ctx);sha_update(&ctx,data,len);sha_final(&ctx,out);
}

static int uuidok(const char b[37]){if(b[36])return 0;for(int i=0;i<36;i++){if(i==8||i==13||i==18||i==23){if(b[i]!='-')return 0;}else if(!((b[i]>='0'&&b[i]<='9')||(b[i]>='a'&&b[i]<='f')))return 0;}return 1;}
static int valid(const State *s){
 if(s->magic!=0x42473143||s->version!=1||s->policy!=POLICY||s->safe>1||s->pending>1||s->n<1||s->n>MAX_BOOTS||!s->generation||s->generation<s->n||s->reason>4||!uuidok(s->boot)||s->pending!=(s->count>0)||s->count>s->n||(!s->safe&&s->count>=3)||s->evidence[64])return 0;
 if(strcmp(s->boot,s->history[s->n-1]))return 0;
 for(unsigned i=0;i<s->n;i++){if(!uuidok(s->history[i]))return 0;for(unsigned j=0;j<i;j++)if(!strcmp(s->history[i],s->history[j]))return 0;}return 1;
}
static int privatefile(int fd){struct stat st;return fstat(fd,&st)==0&&S_ISREG(st.st_mode)&&st.st_uid==0&&(st.st_mode&0777)==0600&&st.st_nlink==1;}
static int open_dir_nofollow(const char *path,int exact_0700,struct GuardGate *g) {
 if(g){g->directory_errno=0;g->directory_operation="PATH_VALIDATION";}
 if(!path || path[0]!='/')return -1;
 char copy[4096];if(strlen(path)>=sizeof(copy))return -1;
 strcpy(copy,path);
 if(g)g->directory_operation="OPEN_ROOT";
 int fd=open("/",O_RDONLY|O_DIRECTORY|O_CLOEXEC);
 if(fd<0){if(g)g->directory_errno=errno;return -1;}
 char *save=NULL;
 for(char *p=strtok_r(copy,"/",&save);p;p=strtok_r(NULL,"/",&save)) {
  if(!strcmp(p,".")||!strcmp(p,"..")) {
   if(g)g->directory_operation="COMPONENT_VALIDATION";
   close(fd);return -1;
  }
  if(g)g->directory_operation="OPENAT_COMPONENT";
  int n=openat(fd,p,O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
  /* Capture the failing syscall's errno before close() can overwrite it. */
  if(n<0){if(g)g->directory_errno=errno;close(fd);return -1;}
  close(fd);fd=n;
 }
 struct stat st;if(g)g->directory_operation="FSTAT_DIRECTORY";
 if(fstat(fd,&st)){if(g)g->directory_errno=errno;close(fd);return -1;}
 if(g)g->directory_operation="OWNER_MODE_VALIDATION";
 if(exact_0700) {
  if(st.st_uid||(st.st_mode&0777)!=0700){close(fd);return -1;}
 } else {
  if(!S_ISDIR(st.st_mode)||st.st_uid||(st.st_mode&0022)){close(fd);return -1;}
 }
 if(g)g->directory_operation="OK";
 return fd;
}
static int directory(const char *path,struct GuardGate *g) {
 return open_dir_nofollow(path,1,g);
}
static int load(int dir,State *s){int fd=openat(dir,"state.bin",O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);if(fd<0)return errno==ENOENT?-2:-1;Envelope e;struct stat st;int ok=privatefile(fd)&&fstat(fd,&st)==0&&st.st_size==(off_t)sizeof(e);ssize_t n=ok?read(fd,&e,sizeof(e)):-1;close(fd);unsigned char hash[32];if(n!=(ssize_t)sizeof(e))return -1;sha(&e.state,sizeof(State),hash);if(memcmp(hash,e.hash,32)||!valid(&e.state))return -1;memcpy(s,&e.state,sizeof(*s));return 0;}

_Static_assert(sizeof(State)==4880 && sizeof(Envelope)==4912,"guard v1 binary ABI");
/* Monotonic pre-root snapshot: post does not need /data/adb access or a retained FD. */
static struct GuardGate approved;
uint64_t guard_now_ns(void) {
 struct timespec t;if(clock_gettime(CLOCK_MONOTONIC,&t))return 0;
 return (uint64_t)t.tv_sec*1000000000ull+t.tv_nsec;
}
static int current_boot(char out[37]) {
 int f=open("/proc/sys/kernel/random/boot_id",O_RDONLY|O_CLOEXEC);char b[38]={0};
 if(f<0)return 0;ssize_t n=read(f,b,sizeof(b));close(f);
 if(n!=37 || b[36]!='\n')return 0;
 memcpy(out,b,36);out[36]=0;return uuidok(out);
}
static int guard_read_at(const char *path,const char boot_id[37],struct GuardGate *g) {
 memset(g,0,sizeof(*g));g->reason="STATE_DIRECTORY";
 int dir=directory(path,g);if(dir<0)return 0;
 g->reason="LOCK_INVALID_OR_BUSY";
 int lock=openat(dir,"lock",O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
 if(lock<0 || !privatefile(lock) || flock(lock,LOCK_SH|LOCK_NB)) {if(lock>=0)close(lock);close(dir);return 0;}
 State s={0};int rc=load(dir,&s);close(lock);close(dir);
 g->reason="STATE_HASH_SCHEMA_PERMISSIONS";if(rc)return 0;
 g->generation=s.generation;g->pending=s.pending;g->pending_count=s.count;
 memcpy(g->boot,s.boot,37);
 g->reason="CURRENT_BOOT_MISMATCH";if(!uuidok(boot_id)||strcmp(s.boot,boot_id))return 0;
 g->reason="READ_ONLY_SAFE";if(s.safe)return 0;
 /* valid() above enforces pending==(count>0), count<=history and !safe=>count<3.
  * Accept reset pending=1/count=1 and stable pending=0/count=0 alike.
  * Explicit production authorization is separate from the guard's legacy policy.
  */
 g->reason="OPERATOR_APPROVED_LEGACY_POLICY_CURRENT_BOOT_NON_SAFE";
 g->checked_ns=guard_now_ns();if(!g->checked_ns){g->reason="CLOCK_FAILED";return 0;}
 return g->allowed=1;
}
int guard_gate_pre(struct GuardGate *g) {
 memset(&approved,0,sizeof(approved));memset(g,0,sizeof(*g));g->reason="PRE_ROOT_REQUIRED";
 if(geteuid()!=0)return 0;
 char b[37];g->reason="KERNEL_BOOT_INVALID";if(!current_boot(b))return 0;
#if GUARD_BYPASS_SCENARIO_TEST
 /* No access to persistent guard state. Post checks only this boot/fresh snapshot. */
 memcpy(g->boot,b,37);g->checked_ns=guard_now_ns();
 g->reason="GUARD_DISABLED_TEST_ONLY";
 if(!g->checked_ns)return 0;
 g->allowed=1;approved=*g;return 1;
#else
 int ok=guard_read_at(DEFAULT_DIR,b,g);if(ok)approved=*g;return ok;
#endif
}
int guard_gate_post(void) {
 char b[37];uint64_t now=guard_now_ns();
 return approved.allowed && now>=approved.checked_ns &&
        now-approved.checked_ns<=30000000000ull && current_boot(b) && !strcmp(b,approved.boot);
}

/* ==================== Authenticated Root Companion Relay ==================== */
struct CompanionReq {
 uint32_t magic;
 uint32_t version;
 uint32_t variant;
 uint32_t reserved;
 unsigned char nonce[16];
 char boot[37];
 unsigned char pad[3];
};
struct CompanionResp {
 uint32_t magic;
 uint32_t version;
 uint32_t variant;
 uint32_t allowed;
 uint32_t pending;
 uint32_t pending_count;
 uint32_t reason_code;
 uint32_t dir_op_code;
 int32_t  dir_errno;
 uint32_t prop_len;
 uint32_t dex_len;
 uint32_t reserved;
 uint64_t generation;
 unsigned char nonce[16];
 char boot[37];
 unsigned char pad[3];
 unsigned char prop_sha256[32];
 unsigned char dex_sha256[32];
};
_Static_assert(sizeof(struct CompanionReq)==72, "CompanionReq wire ABI");
_Static_assert(sizeof(struct CompanionResp)==176, "CompanionResp wire ABI");

static const char *const REASON_TABLE[] = {
 "COMPANION_UNKNOWN",
 "PRE_ROOT_REQUIRED",
 "KERNEL_BOOT_INVALID",
 "STATE_DIRECTORY",
 "LOCK_INVALID_OR_BUSY",
 "STATE_HASH_SCHEMA_PERMISSIONS",
 "CURRENT_BOOT_MISMATCH",
 "READ_ONLY_SAFE",
 "CLOCK_FAILED",
 "OPERATOR_APPROVED_LEGACY_POLICY_CURRENT_BOOT_NON_SAFE",
 "GUARD_DISABLED_TEST_ONLY",
 "COMPANION_PEER_REJECTED",
 "COMPANION_PROTOCOL_ERROR",
 "MODULE_DIRECTORY_INVALID",
 "MODULE_RESOURCE_INVALID",
 "MODULE_RESOURCE_HASH_MISMATCH",
 "COMPANION_CONNECT_FAILED",
};
static const char *const DIROP_TABLE[] = {
 NULL,
 "PATH_VALIDATION",
 "OPEN_ROOT",
 "COMPONENT_VALIDATION",
 "OPENAT_COMPONENT",
 "FSTAT_DIRECTORY",
 "OWNER_MODE_VALIDATION",
 "OK",
};
static uint32_t encode_reason(const char *s) {
 if(!s)return 0;
 for(uint32_t i=1;i<sizeof(REASON_TABLE)/sizeof(REASON_TABLE[0]);i++)
  if(!strcmp(REASON_TABLE[i],s))return i;
 return 0;
}
static const char *decode_reason(uint32_t c) {
 return c<sizeof(REASON_TABLE)/sizeof(REASON_TABLE[0]) ? REASON_TABLE[c] : REASON_TABLE[0];
}
static uint32_t encode_dirop(const char *s) {
 if(!s)return 0;
 for(uint32_t i=1;i<sizeof(DIROP_TABLE)/sizeof(DIROP_TABLE[0]);i++)
  if(!strcmp(DIROP_TABLE[i],s))return i;
 return 0;
}
static const char *decode_dirop(uint32_t c) {
 return c<sizeof(DIROP_TABLE)/sizeof(DIROP_TABLE[0]) ? DIROP_TABLE[c] : NULL;
}

static int set_sock_timeouts(int fd) {
 struct timeval tv={INTENT_SOCKET_TIMEOUT_SEC,0};
 if(setsockopt(fd,SOL_SOCKET,SO_RCVTIMEO,&tv,sizeof(tv)))return -1;
 if(setsockopt(fd,SOL_SOCKET,SO_SNDTIMEO,&tv,sizeof(tv)))return -1;
 return 0;
}
static int read_exact(int fd,void *buf,size_t len) {
 unsigned char *p=(unsigned char *)buf;
 while(len) {
  ssize_t n=recv(fd,p,len,0);
  if(n<0){if(errno==EINTR)continue;return -1;}
  if(n==0)return -1;
  p+=n;len-=(size_t)n;
 }
 return 0;
}
static int write_exact(int fd,const void *buf,size_t len) {
 const unsigned char *p=(const unsigned char *)buf;
 while(len) {
  ssize_t n=send(fd,p,len,MSG_NOSIGNAL);
  if(n<0){if(errno==EINTR)continue;return -1;}
  if(n==0)return -1;
  p+=n;len-=(size_t)n;
 }
 return 0;
}
static int read_module_file(int dirfd,const char *name,size_t cap,int require_dex_magic,
                            void **out_buf,size_t *out_len,unsigned char out_hash[32]) {
 *out_buf=NULL;*out_len=0;
 int fd=openat(dirfd,name,O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
 if(fd<0)return -1;
 struct stat st;
 if(fstat(fd,&st)||!S_ISREG(st.st_mode)||st.st_uid||(st.st_mode&0022)||st.st_nlink!=1||st.st_size<=0||(uint64_t)st.st_size>cap) {
  close(fd);return -1;
 }
 size_t len=(size_t)st.st_size;
 void *buf=mmap(NULL,len,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
 if(buf==MAP_FAILED){close(fd);return -1;}
 size_t off=0;
 while(off<len) {
  ssize_t n=read(fd,(unsigned char *)buf+off,len-off);
  if(n<0){if(errno==EINTR)continue;munmap(buf,len);close(fd);return -1;}
  if(n==0){munmap(buf,len);close(fd);return -1;}
  off+=(size_t)n;
 }
 close(fd);
 if(require_dex_magic && (len<8 || memcmp(buf,"dex\n",4)!=0)) {
  munmap(buf,len);return -1;
 }
 sha(buf,len,out_hash);
 *out_buf=buf;*out_len=len;
 return 0;
}

static void guard_companion_serve_at(int client_fd,const char *state_dir,const char *module_dir,const char *boot_override) {
 if(client_fd<0)return;
 (void)set_sock_timeouts(client_fd);
 struct CompanionResp resp;
 memset(&resp,0,sizeof(resp));
 resp.magic=INTENT_COMPANION_MAGIC_RESP;
 resp.version=INTENT_COMPANION_VERSION;
 resp.variant=GUARD_BYPASS_SCENARIO_TEST;
 resp.reason_code=encode_reason("COMPANION_PEER_REJECTED");

 void *prop_buf=NULL,*dex_buf=NULL;
 size_t prop_len=0,dex_len=0;

 if(geteuid()!=0) goto send_and_close;

 struct ucred cred={0};
 socklen_t clen=sizeof(cred);
 if(getsockopt(client_fd,SOL_SOCKET,SO_PEERCRED,&cred,&clen)!=0 ||
    clen!=sizeof(cred) || cred.uid!=0 || cred.gid!=0 || cred.pid<=1) {
  goto send_and_close;
 }

 struct CompanionReq req;
 if(read_exact(client_fd,&req,sizeof(req))!=0 ||
    req.magic!=INTENT_COMPANION_MAGIC_REQ ||
    req.version!=INTENT_COMPANION_VERSION ||
    req.variant!=GUARD_BYPASS_SCENARIO_TEST ||
    req.reserved!=0 || !uuidok(req.boot)) {
  resp.reason_code=encode_reason("COMPANION_PROTOCOL_ERROR");
  goto send_and_close;
 }
 memcpy(resp.nonce,req.nonce,sizeof(resp.nonce));

 char comp_boot[37]={0};
 if(boot_override) {
  if(!uuidok(boot_override)){resp.reason_code=encode_reason("KERNEL_BOOT_INVALID");goto send_and_close;}
  memcpy(comp_boot,boot_override,37);
 } else if(!current_boot(comp_boot)) {
  resp.reason_code=encode_reason("KERNEL_BOOT_INVALID");
  goto send_and_close;
 }
 memcpy(resp.boot,comp_boot,37);
 if(strcmp(req.boot,comp_boot)!=0) {
  resp.reason_code=encode_reason("CURRENT_BOOT_MISMATCH");
  goto send_and_close;
 }

 struct GuardGate g;
 memset(&g,0,sizeof(g));
#if GUARD_BYPASS_SCENARIO_TEST
 (void)state_dir;
 memcpy(g.boot,comp_boot,37);
 g.reason="GUARD_DISABLED_TEST_ONLY";
 g.allowed=1;
#else
 if(!guard_read_at(state_dir,comp_boot,&g)) {
  resp.generation=g.generation;
  resp.pending=g.pending;
  resp.pending_count=g.pending_count;
  resp.reason_code=encode_reason(g.reason);
  resp.dir_op_code=encode_dirop(g.directory_operation);
  resp.dir_errno=g.directory_errno;
  goto send_and_close;
 }
#endif
 resp.generation=g.generation;
 resp.pending=g.pending;
 resp.pending_count=g.pending_count;

 struct GuardGate mod_diag;
 memset(&mod_diag,0,sizeof(mod_diag));
 int mdir=open_dir_nofollow(module_dir,0,&mod_diag);
 if(mdir<0) {
  resp.reason_code=encode_reason("MODULE_DIRECTORY_INVALID");
  resp.dir_op_code=encode_dirop(mod_diag.directory_operation);
  resp.dir_errno=mod_diag.directory_errno;
  goto send_and_close;
 }
 int ok_prop=read_module_file(mdir,"module.prop",INTENT_PROP_CAP,0,&prop_buf,&prop_len,resp.prop_sha256);
 int ok_dex=ok_prop==0 ? read_module_file(mdir,"classes.dex",INTENT_DEX_CAP,1,&dex_buf,&dex_len,resp.dex_sha256) : -1;
 close(mdir);
 if(ok_prop!=0 || ok_dex!=0) {
  resp.reason_code=encode_reason("MODULE_RESOURCE_INVALID");
  goto send_and_close;
 }

 resp.allowed=1;
 resp.reason_code=encode_reason(g.reason);
 resp.dir_op_code=encode_dirop("OK");
 resp.dir_errno=0;
 resp.prop_len=(uint32_t)prop_len;
 resp.dex_len=(uint32_t)dex_len;

 if(write_exact(client_fd,&resp,sizeof(resp))==0 &&
    write_exact(client_fd,prop_buf,prop_len)==0) {
  (void)write_exact(client_fd,dex_buf,dex_len);
 }
 goto cleanup;

send_and_close:
 (void)write_exact(client_fd,&resp,sizeof(resp));
cleanup:
 if(prop_buf)munmap(prop_buf,prop_len);
 if(dex_buf)munmap(dex_buf,dex_len);
 close(client_fd);
}

void guard_companion_serve(int client_fd) {
 guard_companion_serve_at(client_fd,DEFAULT_DIR,INTENT_MODULE_DIR,NULL);
}

static int fill_nonce(unsigned char out[16]) {
 int fd=open("/dev/urandom",O_RDONLY|O_CLOEXEC);
 if(fd<0)return -1;
 size_t off=0;
 while(off<16) {
  ssize_t n=read(fd,out+off,16-off);
  if(n<0){if(errno==EINTR)continue;close(fd);return -1;}
  if(n==0){close(fd);return -1;}
  off+=(size_t)n;
 }
 close(fd);
 return 0;
}

static int guard_companion_fetch_with_boot(int sock_fd,const char *boot_override,struct GuardGate *g,
                                           void **prop_base,size_t *prop_len,
                                           void **dex_base,size_t *dex_len) {
 memset(&approved,0,sizeof(approved));
 memset(g,0,sizeof(*g));
 *prop_base=NULL;*prop_len=0;*dex_base=NULL;*dex_len=0;
 g->reason="PRE_ROOT_REQUIRED";
 if(geteuid()!=0){if(sock_fd>=0)close(sock_fd);return 0;}
 if(sock_fd<0){g->reason="COMPANION_CONNECT_FAILED";return 0;}

 char local_boot[37]={0};
 g->reason="KERNEL_BOOT_INVALID";
 if(boot_override) {
  if(!uuidok(boot_override)){close(sock_fd);return 0;}
  memcpy(local_boot,boot_override,37);
 } else if(!current_boot(local_boot)) {
  close(sock_fd);return 0;
 }

 (void)set_sock_timeouts(sock_fd);
 struct CompanionReq req;
 memset(&req,0,sizeof(req));
 req.magic=INTENT_COMPANION_MAGIC_REQ;
 req.version=INTENT_COMPANION_VERSION;
 req.variant=GUARD_BYPASS_SCENARIO_TEST;
 memcpy(req.boot,local_boot,37);
 if(fill_nonce(req.nonce)!=0) {
  g->reason="COMPANION_PROTOCOL_ERROR";
  close(sock_fd);return 0;
 }

 g->reason="COMPANION_PROTOCOL_ERROR";
 if(write_exact(sock_fd,&req,sizeof(req))!=0) {close(sock_fd);return 0;}

 struct CompanionResp resp;
 if(read_exact(sock_fd,&resp,sizeof(resp))!=0 ||
    resp.magic!=INTENT_COMPANION_MAGIC_RESP ||
    resp.version!=INTENT_COMPANION_VERSION ||
    resp.variant!=GUARD_BYPASS_SCENARIO_TEST ||
    resp.reserved!=0 ||
    memcmp(resp.nonce,req.nonce,sizeof(req.nonce))!=0) {
  close(sock_fd);return 0;
 }
 g->generation=resp.generation;
 g->pending=resp.pending;
 g->pending_count=resp.pending_count;
 g->directory_errno=resp.dir_errno;
 g->directory_operation=decode_dirop(resp.dir_op_code);
 g->reason=decode_reason(resp.reason_code);

 if(!uuidok(resp.boot) || strcmp(resp.boot,local_boot)!=0) {
  if(resp.allowed)g->reason="CURRENT_BOOT_MISMATCH";
  close(sock_fd);return 0;
 }
 memcpy(g->boot,resp.boot,37);
 if(resp.allowed!=1) {
  close(sock_fd);return 0;
 }
 if(resp.prop_len==0 || resp.prop_len>INTENT_PROP_CAP ||
    resp.dex_len<8 || resp.dex_len>INTENT_DEX_CAP) {
  g->reason="MODULE_RESOURCE_INVALID";
  close(sock_fd);return 0;
 }

 void *pbuf=mmap(NULL,resp.prop_len,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
 void *dbuf=mmap(NULL,resp.dex_len,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
 if(pbuf==MAP_FAILED || dbuf==MAP_FAILED) {
  if(pbuf!=MAP_FAILED)munmap(pbuf,resp.prop_len);
  if(dbuf!=MAP_FAILED)munmap(dbuf,resp.dex_len);
  g->reason="MODULE_RESOURCE_INVALID";
  close(sock_fd);return 0;
 }
 int ok_io=read_exact(sock_fd,pbuf,resp.prop_len)==0 && read_exact(sock_fd,dbuf,resp.dex_len)==0;
 close(sock_fd);
 if(!ok_io) {
  munmap(pbuf,resp.prop_len);munmap(dbuf,resp.dex_len);
  g->reason="COMPANION_PROTOCOL_ERROR";
  return 0;
 }
 unsigned char ph[32],dh[32];
 sha(pbuf,resp.prop_len,ph);
 sha(dbuf,resp.dex_len,dh);
 if(memcmp(ph,resp.prop_sha256,32)!=0 || memcmp(dh,resp.dex_sha256,32)!=0 || memcmp(dbuf,"dex\n",4)!=0) {
  munmap(pbuf,resp.prop_len);munmap(dbuf,resp.dex_len);
  g->reason="MODULE_RESOURCE_HASH_MISMATCH";
  return 0;
 }
 if(mprotect(pbuf,resp.prop_len,PROT_READ)!=0 || mprotect(dbuf,resp.dex_len,PROT_READ)!=0) {
  munmap(pbuf,resp.prop_len);munmap(dbuf,resp.dex_len);
  g->reason="MODULE_RESOURCE_INVALID";
  return 0;
 }
 g->checked_ns=guard_now_ns();
 if(!g->checked_ns) {
  munmap(pbuf,resp.prop_len);munmap(dbuf,resp.dex_len);
  g->reason="CLOCK_FAILED";
  return 0;
 }
 g->allowed=1;
 approved=*g;
 *prop_base=pbuf;*prop_len=resp.prop_len;
 *dex_base=dbuf;*dex_len=resp.dex_len;
 return 1;
}

int guard_companion_fetch(int sock_fd,struct GuardGate *g,
                          void **prop_base,size_t *prop_len,
                          void **dex_base,size_t *dex_len) {
 return guard_companion_fetch_with_boot(sock_fd,NULL,g,prop_base,prop_len,dex_base,dex_len);
}
