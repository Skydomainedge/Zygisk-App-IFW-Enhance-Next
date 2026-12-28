#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/file.h>
#include <errno.h>

/* No hooks, JNI, IFW, binder, activation, or table writes exist in this executable. */
#define MAX_BOOTS 128
#define POLICY 0x50424c4bu
#define DEFAULT_DIR "/data/adb/intent-tools-boot-guard/state"
typedef struct { uint32_t magic,version,policy,safe,pending,count,n,reason; uint64_t generation; char boot[37],history[MAX_BOOTS][37],evidence[65]; } State;
typedef struct { State state; unsigned char hash[32]; } Envelope;
static const uint32_t K[64]={0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2};
static uint32_t rr(uint32_t x,unsigned n){return(x>>n)|(x<<(32-n));}
static void sha(const void *data,size_t len,unsigned char out[32]){
 uint32_t h[8]={0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
 size_t total=(len+9+63)/64*64; unsigned char *p=calloc(1,total); if(!p)exit(21); memcpy(p,data,len);p[len]=128;
 for(int i=0;i<8;i++)p[total-1-i]=(unsigned char)(((uint64_t)len*8)>>(8*i));
 for(size_t off=0;off<total;off+=64){uint32_t w[64];for(int i=0;i<16;i++){size_t j=off+4*i;w[i]=((uint32_t)p[j]<<24)|((uint32_t)p[j+1]<<16)|((uint32_t)p[j+2]<<8)|p[j+3];}
 for(int i=16;i<64;i++){uint32_t a=w[i-15],b=w[i-2];w[i]=w[i-16]+(rr(a,7)^rr(a,18)^(a>>3))+w[i-7]+(rr(b,17)^rr(b,19)^(b>>10));}
 uint32_t a=h[0],b=h[1],c=h[2],d=h[3],e=h[4],f=h[5],g=h[6],z=h[7];
 for(int i=0;i<64;i++){uint32_t t=z+(rr(e,6)^rr(e,11)^rr(e,25))+((e&f)^(~e&g))+K[i]+w[i];uint32_t u=(rr(a,2)^rr(a,13)^rr(a,22))+((a&b)^(a&c)^(b&c));z=g;g=f;f=e;e=d+t;d=c;c=b;b=a;a=t+u;}
 h[0]+=a;h[1]+=b;h[2]+=c;h[3]+=d;h[4]+=e;h[5]+=f;h[6]+=g;h[7]+=z;}
 free(p);for(int i=0;i<32;i++)out[i]=(unsigned char)(h[i/4]>>(24-8*(i%4)));
}
static void hex(const unsigned char *b,char out[65]){for(int i=0;i<32;i++)sprintf(out+2*i,"%02x",b[i]);out[64]=0;}
static int fail(const char *r){printf("{\"protocol\":1,\"guard_verified\":false,\"state\":\"READ_ONLY_SAFE\",\"reason\":\"%s\",\"production_writes\":false,\"hook_active\":false,\"table_writes\":false,\"capability_scope\":\"THIS_EXECUTABLE_ONLY_NOT_SYSTEM_GLOBAL\"}\n",r);return 21;}
static int uuidok(const char b[37]){if(b[36])return 0;for(int i=0;i<36;i++){if(i==8||i==13||i==18||i==23){if(b[i]!='-')return 0;}else if(!((b[i]>='0'&&b[i]<='9')||(b[i]>='a'&&b[i]<='f')))return 0;}return 1;}
static int boot(char b[37]){
#ifdef HOST_FIXTURE
 const char *fixture=getenv("BG_FIXTURE_BOOT");if(fixture){if(strlen(fixture)!=36)return -1;memcpy(b,fixture,37);return uuidok(b)?0:-1;}
#endif
 int fd=open("/proc/sys/kernel/random/boot_id",O_RDONLY|O_CLOEXEC);char raw[38]={0};if(fd<0)return -1;ssize_t n=read(fd,raw,38);close(fd);if(n!=37||raw[36]!='\n')return -1;memcpy(b,raw,36);b[36]=0;return uuidok(b)?0:-1;
}
static int valid(const State *s){
 if(s->magic!=0x42473143||s->version!=1||s->policy!=POLICY||s->safe>1||s->pending>1||s->n<1||s->n>MAX_BOOTS||!s->generation||s->generation<s->n||s->reason>4||!uuidok(s->boot)||s->pending!=(s->count>0)||s->count>s->n||(!s->safe&&s->count>=3)||s->evidence[64])return 0;
 if(strcmp(s->boot,s->history[s->n-1]))return 0;
 for(unsigned i=0;i<s->n;i++){if(!uuidok(s->history[i]))return 0;for(unsigned j=0;j<i;j++)if(!strcmp(s->history[i],s->history[j]))return 0;}return 1;
}
static void init(State *s,const char *b){memset(s,0,sizeof(*s));s->magic=0x42473143;s->version=1;s->policy=POLICY;s->pending=s->count=s->n=1;s->generation=1;memcpy(s->boot,b,37);memcpy(s->history[0],b,37);}
/* Return 1 changed, 0 same-boot, -1 replay, -2 capacity exhausted. */
static int begin(State *s,const char *b){if(!strcmp(s->boot,b))return 0;for(unsigned i=0;i<s->n;i++)if(!strcmp(s->history[i],b))return -1;if(s->n==MAX_BOOTS||s->generation==UINT64_MAX)return -2;
 if(s->count>=2){s->safe=1;s->reason=2;}else if(!s->safe)s->reason=1;s->pending=1;s->count++;s->generation++;memcpy(s->boot,b,37);memcpy(s->history[s->n++],b,37);memset(s->evidence,0,65);return 1;}
static int privatefile(int fd){struct stat st;return fstat(fd,&st)==0&&S_ISREG(st.st_mode)&&st.st_uid==0&&(st.st_mode&0777)==0600&&st.st_nlink==1;}
static int directory(const char *path){if(path[0]!='/')return -1;char copy[4096];if(strlen(path)>=sizeof(copy))return -1;strcpy(copy,path);int fd=open("/",O_RDONLY|O_DIRECTORY|O_CLOEXEC);char *save=NULL;for(char *p=strtok_r(copy,"/",&save);p;p=strtok_r(NULL,"/",&save)){if(!strcmp(p,".")||!strcmp(p,"..")){close(fd);return -1;}int n=openat(fd,p,O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);close(fd);if(n<0)return -1;fd=n;}struct stat st;if(fstat(fd,&st)||st.st_uid||(st.st_mode&0777)!=0700){close(fd);return -1;}return fd;}
static int load(int dir,State *s){int fd=openat(dir,"state.bin",O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);if(fd<0)return errno==ENOENT?-2:-1;Envelope e;struct stat st;int ok=privatefile(fd)&&fstat(fd,&st)==0&&st.st_size==(off_t)sizeof(e);ssize_t n=ok?read(fd,&e,sizeof(e)):-1;close(fd);unsigned char hash[32];if(n!=(ssize_t)sizeof(e))return -1;sha(&e.state,sizeof(State),hash);if(memcmp(hash,e.hash,32)||!valid(&e.state))return -1;memcpy(s,&e.state,sizeof(*s));return 0;}
static int save(int dir,const State *s){Envelope e;memset(&e,0,sizeof(e));memcpy(&e.state,s,sizeof(*s));sha(s,sizeof(*s),e.hash);char name[80];snprintf(name,sizeof(name),".state-%ld",(long)getpid());int fd=openat(dir,name,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);if(fd<0)return -1;int ok=write(fd,&e,sizeof(e))==(ssize_t)sizeof(e)&&fsync(fd)==0;close(fd);if(ok)ok=renameat(dir,name,dir,"state.bin")==0&&fsync(dir)==0;if(!ok)unlinkat(dir,name,0);return ok?0:-1;}
/* Durable authorization intent precedes state commit. A retained record alone is
 * NOT proof of commit: compare after_digest with the hash-covered state. */
static int audit_reset(int dir,const State *before,const State *after){
 unsigned char h[32];char old[65],next[65],name[80],record[640];
 sha(before,sizeof(*before),h);hex(h,old);sha(after,sizeof(*after),h);hex(h,next);
 snprintf(name,sizeof(name),"reset-%llu.json",(unsigned long long)after->generation);
 int n=snprintf(record,sizeof(record),"{\"schema\":1,\"action\":\"OPERATOR_CONFIRMED_RESET_INTENT\",\"boot_id\":\"%s\",\"uid\":%lu,\"euid\":%lu,\"before_generation\":%llu,\"generation\":%llu,\"before_digest\":\"%s\",\"after_digest\":\"%s\",\"production_writes\":false}\n",after->boot,(unsigned long)getuid(),(unsigned long)geteuid(),(unsigned long long)before->generation,(unsigned long long)after->generation,old,next);
 if(n<0||(size_t)n>=sizeof(record))return -1;
 int fd=openat(dir,name,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
 if(fd<0)return -1;
 int ok=privatefile(fd)&&write(fd,record,(size_t)n)==n&&fsync(fd)==0;
 if(close(fd))ok=0;
 /* Never erase failed or ambiguous audit records, and never overwrite them. */
 return ok&&fsync(dir)==0?0:-1;
}
static void status(const State *s){unsigned char h[32];char hash[65];sha(s,sizeof(*s),h);hex(h,hash);const char *reasons[]={"EXPLICIT_INITIALIZATION_NO_PRIOR_HISTORY","NEW_BOOT_PENDING_TRUSTED_OBSERVATION","TWO_PREVIOUS_BOOTS_PENDING_NOT_CLEARED","EXPLICIT_TRUSTED_OBSERVATION_ASSERTION_NOT_SYSTEM_PROOF","OPERATOR_CONFIRMED_RESET_PENDING_OBSERVATION"};
 printf("{\"protocol\":1,\"guard_verified\":true,\"verification_scope\":\"INPUT_STATE_HASH_SCHEMA_POLICY_AND_CURRENT_BOOT_ONLY_NOT_ATTESTATION\",\"state\":\"%s\",\"reason\":\"%s\",\"pending\":%s,\"pending_count\":%u,\"boot_id\":\"%s\",\"generation\":%llu,\"digest\":\"%s\",\"history_count\":%u,\"persisted_policy\":\"PRODUCTION_BLOCKED\",\"production_writes\":false,\"hook_active\":false,\"table_writes\":false,\"capability_scope\":\"THIS_EXECUTABLE_ONLY_NOT_SYSTEM_GLOBAL\",\"trusted_observation_digest\":\"%s\"}\n",s->safe?"READ_ONLY_SAFE":"READ_ONLY_PRODUCTION_BLOCKED",reasons[s->reason],s->pending?"true":"false",s->count,s->boot,(unsigned long long)s->generation,hash,s->n,s->evidence);
}
int main(int argc,char **argv){
 if(geteuid()!=0)return fail("ROOT_REQUIRED");umask(077);const char *dirpath=DEFAULT_DIR,*cmd=NULL,*evidence=NULL;int protocol=0,confirmed=0;char *base=strrchr(argv[0],'/');base=base?base+1:argv[0];if(!strcmp(base,"status"))cmd="current-status";
 for(int i=1;i<argc;i++){if(!strcmp(argv[i],"--protocol")&&i+1<argc){if(strcmp(argv[++i],"1"))return fail("UNSUPPORTED_PROTOCOL");protocol=1;}else if(!strcmp(argv[i],"--state-dir")&&i+1<argc){dirpath=argv[++i];}else if(!strcmp(argv[i],"--trusted-observation-sha256")&&i+1<argc){evidence=argv[++i];}else if(!strcmp(argv[i],"--confirm-operator")&&!confirmed){confirmed=1;}else if(!cmd)cmd=argv[i];else return fail("INVALID_ARGUMENT");}
 if(!cmd||!protocol)return fail("PROTOCOL_1_REQUIRED");
 if(strcmp(cmd,"init")&&strcmp(cmd,"begin")&&strcmp(cmd,"current-status")&&strcmp(cmd,"stable")&&strcmp(cmd,"write-guard")&&strcmp(cmd,"reset"))return fail("NO_SUCH_COMMAND_NO_ACTIVATION_API");
 if(confirmed&&strcmp(cmd,"reset"))return fail("CONFIRM_OPERATOR_ONLY_FOR_RESET");
 if(!strcmp(cmd,"reset")&&!confirmed)return fail("EXPLICIT_OPERATOR_CONFIRMATION_REQUIRED");
 char b[37];if(boot(b))return fail("INVALID_KERNEL_BOOT_ID");int dir=directory(dirpath);if(dir<0)return fail("INSECURE_STATE_DIRECTORY_OR_SYMLINK");int lock=openat(dir,"lock",O_RDWR|O_CREAT|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC,0600);if(lock<0||!privatefile(lock)||flock(lock,LOCK_EX|LOCK_NB)){if(lock>=0)close(lock);close(dir);return fail("LOCK_INVALID_OR_BUSY");}
 State s;int l=load(dir,&s),rc=0;const char *error=NULL;
 if(!strcmp(cmd,"init")){if(l!=-2)error=l?"CORRUPT_STATE_NO_REINITIALIZE":"STATE_ALREADY_INITIALIZED";else{init(&s,b);if(save(dir,&s))error="ATOMIC_SAVE_FAILED";}}
 else if(l)error=l==-2?"INITIAL_STATE_MISSING_EXPLICIT_INIT_REQUIRED":"CORRUPT_STATE_HASH_SCHEMA_OR_PERMISSIONS";
 else if(!strcmp(cmd,"begin")){int v=begin(&s,b);if(v<0)error=v==-1?"BOOT_ID_ROLLBACK_OR_REPLAY":"BOOT_HISTORY_CAPACITY_FAIL_CLOSED";else if(v&&save(dir,&s))error="ATOMIC_SAVE_FAILED";}
 else if(strcmp(s.boot,b))error="CURRENT_BOOT_MISMATCH_RUN_BEGIN";
 else if(!strcmp(cmd,"reset")){
  if(!s.safe)error="RESET_REQUIRES_SAFE_LATCH";
  else if(s.generation==UINT64_MAX)error="GENERATION_EXHAUSTED";
  else{State next=s;next.safe=0;next.pending=next.count=1;next.reason=4;next.generation++;memset(next.evidence,0,sizeof(next.evidence));
   if(audit_reset(dir,&s,&next))error="RESET_AUDIT_FAILED_NO_STATE_CHANGE";
   else if(save(dir,&next))error="ATOMIC_SAVE_FAILED_AUDIT_INTENT_RETAINED";
   else s=next;}
 }
 else if(!strcmp(cmd,"stable")){
  if(s.safe)error="SAFE_LATCH_EXPLICIT_OPERATOR_RESET_REQUIRED";
  else if(!evidence||strlen(evidence)!=64)error="EXPLICIT_TRUSTED_OBSERVATION_REQUIRED";
  else{for(int i=0;i<64;i++)if(!((evidence[i]>='0'&&evidence[i]<='9')||(evidence[i]>='a'&&evidence[i]<='f')))error="INVALID_OBSERVATION_DIGEST";
   if(!error){if(s.generation==UINT64_MAX)error="GENERATION_EXHAUSTED";else{s.pending=s.count=0;s.generation++;s.reason=3;memcpy(s.evidence,evidence,65);if(save(dir,&s))error="ATOMIC_SAVE_FAILED";}}}
 }
 if(error)rc=fail(error);else{status(&s);if(!strcmp(cmd,"write-guard"))rc=23;}
 close(lock);close(dir);return rc;
}
