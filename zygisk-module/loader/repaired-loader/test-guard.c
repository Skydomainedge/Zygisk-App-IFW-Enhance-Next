/* Host-only fixtures in mkdtemp; never access the installed guard state. */
#include "cpp/guard_gate.c"
#include <assert.h>
#include <pthread.h>
static const char boot_a[]="11111111-1111-1111-1111-111111111111";
static const char boot_b[]="22222222-2222-2222-2222-222222222222";
static void put(int dir,const State *s,int corrupt) {
 Envelope e={0};e.state=*s;sha(s,sizeof(*s),e.hash);if(corrupt)e.hash[0]^=1;
 unlinkat(dir,"state.bin",0);
 int f=openat(dir,"state.bin",O_WRONLY|O_CREAT|O_EXCL,0600);assert(f>=0);
 assert(write(f,&e,sizeof(e))==(ssize_t)sizeof(e));assert(!close(f));
}
static void write_file_at(int dir,const char *name,const void *data,size_t len,mode_t mode) {
 unlinkat(dir,name,0);
 int f=openat(dir,name,O_WRONLY|O_CREAT|O_EXCL,mode);assert(f>=0);
 assert(write(f,data,len)==(ssize_t)len);assert(!close(f));
}
struct ServeArgs { int fd; const char *state_dir; const char *mod_dir; const char *boot; };
static void *serve_thread(void *arg) {
 struct ServeArgs *a=(struct ServeArgs *)arg;
 guard_companion_serve_at(a->fd,a->state_dir,a->mod_dir,a->boot);
 return NULL;
}
struct BadRespArgs { int fd; int mode; };
static void *bad_resp_thread(void *arg) {
 struct BadRespArgs *a=(struct BadRespArgs *)arg;
 struct CompanionReq req;
 assert(read_exact(a->fd,&req,sizeof(req))==0);
 struct CompanionResp resp;
 memset(&resp,0,sizeof(resp));
 resp.magic=INTENT_COMPANION_MAGIC_RESP;resp.version=INTENT_COMPANION_VERSION;
 resp.variant=GUARD_BYPASS_SCENARIO_TEST;resp.allowed=1;
 resp.reason_code=encode_reason("OPERATOR_APPROVED_LEGACY_POLICY_CURRENT_BOOT_NON_SAFE");
 memcpy(resp.nonce,req.nonce,16);memcpy(resp.boot,req.boot,37);
 const char prop[]="id=test\n";const char dex[]="dex\n039\0payload";
 resp.prop_len=sizeof(prop)-1;resp.dex_len=sizeof(dex)-1;
 sha(prop,resp.prop_len,resp.prop_sha256);sha(dex,resp.dex_len,resp.dex_sha256);
 if(a->mode==1)resp.dex_sha256[0]^=1;          // tampered dex hash
 else if(a->mode==2)resp.nonce[0]^=1;          // wrong nonce
 else if(a->mode==3)resp.variant^=1;           // wrong variant
 else if(a->mode==4)memcpy(resp.boot,boot_b,37); // wrong boot
 (void)write_exact(a->fd,&resp,sizeof(resp));
 if(a->mode!=5) {
  (void)write_exact(a->fd,prop,resp.prop_len);
  (void)write_exact(a->fd,dex,resp.dex_len);
 } else {
  (void)write_exact(a->fd,prop,resp.prop_len); // truncated: omit dex
 }
 close(a->fd);
 return NULL;
}
int main(void) {
 char path[]="/tmp/intent-guard-test-XXXXXX";assert(mkdtemp(path));assert(geteuid()==0);
 int d=open(path,O_RDONLY|O_DIRECTORY);assert(d>=0);
 int lock=openat(d,"lock",O_RDWR|O_CREAT|O_EXCL,0600);assert(lock>=0);
 State s={0};s.magic=0x42473143;s.version=1;s.policy=POLICY;s.pending=s.count=s.n=1;
 s.generation=6;s.reason=4;memcpy(s.boot,boot_a,37);memcpy(s.history[0],boot_a,37);
 struct GuardGate g;
 assert(!guard_read_at("relative",boot_a,&g));
 assert(!g.allowed&&g.directory_errno==0&&!strcmp(g.directory_operation,"PATH_VALIDATION"));
 char missing[sizeof(path)+16];snprintf(missing,sizeof(missing),"%s/missing",path);
 assert(!guard_read_at(missing,boot_a,&g));
 assert(!g.allowed&&g.directory_errno==ENOENT&&!strcmp(g.directory_operation,"OPENAT_COMPONENT"));
 assert(!strcmp(g.reason,"STATE_DIRECTORY"));
 assert(!symlinkat(path,d,"directory-link"));
 char linked[sizeof(path)+32];snprintf(linked,sizeof(linked),"%s/directory-link",path);
 assert(!guard_read_at(linked,boot_a,&g));
 assert(!g.allowed&&g.directory_errno!=0&&!strcmp(g.directory_operation,"OPENAT_COMPONENT"));
 assert(!unlinkat(d,"directory-link",0));
 assert(!guard_read_at(path,boot_a,&g)); // missing
 assert(g.directory_errno==0&&!strcmp(g.directory_operation,"OK"));
 put(d,&s,0);assert(guard_read_at(path,boot_a,&g));assert(g.generation==6&&g.pending_count==1);
 assert(!guard_read_at(path,boot_b,&g)); // wrong current boot
 s.safe=1;put(d,&s,0);assert(!guard_read_at(path,boot_a,&g));assert(!strcmp(g.reason,"READ_ONLY_SAFE"));
 s.safe=0;put(d,&s,1);assert(!guard_read_at(path,boot_a,&g));
 put(d,&s,0);assert(!fchmodat(d,"state.bin",0644,0));assert(!guard_read_at(path,boot_a,&g));
 put(d,&s,0);assert(!flock(lock,LOCK_EX|LOCK_NB));assert(!guard_read_at(path,boot_a,&g));assert(!flock(lock,LOCK_UN));
 s.pending=0;put(d,&s,0);assert(!guard_read_at(path,boot_a,&g)); // inconsistent pending/count
 s.count=0;s.reason=3;put(d,&s,0);assert(guard_read_at(path,boot_a,&g)); // stable accepted
 s.policy=0;put(d,&s,0);assert(!guard_read_at(path,boot_a,&g));
 s.policy=POLICY;s.generation=0;put(d,&s,0);assert(!guard_read_at(path,boot_a,&g));
 s.generation=6;put(d,&s,0);assert(!linkat(d,"state.bin",d,"hardlink",0));assert(!guard_read_at(path,boot_a,&g));assert(!unlinkat(d,"hardlink",0));
 assert(!unlinkat(d,"state.bin",0));assert(!symlinkat("lock",d,"state.bin"));assert(!guard_read_at(path,boot_a,&g));
 assert(!unlinkat(d,"state.bin",0));put(d,&s,0);assert(!chmod(path,0755));assert(!guard_read_at(path,boot_a,&g));assert(g.directory_errno==0&&!strcmp(g.directory_operation,"OWNER_MODE_VALIDATION"));assert(!chmod(path,0700));
 assert(!guard_gate_post()); // no successful production pre
 memset(&approved,0,sizeof(approved));approved.allowed=1;approved.checked_ns=guard_now_ns();memcpy(approved.boot,boot_a,37);
 assert(!guard_gate_post()); // snapshot boot differs from actual kernel boot
 assert(current_boot(approved.boot));assert(guard_gate_post());
 approved.checked_ns=guard_now_ns()-30000000001ull;assert(!guard_gate_post());
 approved.checked_ns=guard_now_ns()+1000000000ull;assert(!guard_gate_post());

 /* Companion end-to-end tests over real AF_UNIX socketpair with SO_PEERCRED + SHA-256 */
 char mpath[]="/tmp/intent-mod-test-XXXXXX";assert(mkdtemp(mpath));assert(!chmod(mpath,0755));
 int md=open(mpath,O_RDONLY|O_DIRECTORY);assert(md>=0);
 const char sample_prop[]="id=intent_startup_observer\nentrypoint=com.github.kr328.ifw.Main\n";
 const char sample_dex[]="dex\n039\0HOST_FIXTURE_DEX_BYTES";
 write_file_at(md,"module.prop",sample_prop,sizeof(sample_prop)-1,0644);
 write_file_at(md,"classes.dex",sample_dex,sizeof(sample_dex)-1,0644);
 char real_boot[37];assert(current_boot(real_boot));
 memcpy(s.boot,real_boot,37);memcpy(s.history[0],real_boot,37);s.safe=0;s.pending=0;s.count=0;s.n=1;s.generation=6;s.reason=3;
 put(d,&s,0);

 int sv[2];void *pb=NULL,*db=NULL;size_t pl=0,dl=0;
 assert(!guard_companion_fetch(-1,&g,&pb,&pl,&db,&dl) && !strcmp(g.reason,"COMPANION_CONNECT_FAILED"));
 assert(!socketpair(AF_UNIX,SOCK_STREAM,0,sv));
 struct ServeArgs sa={sv[1],path,mpath,NULL};pthread_t th;
 assert(!pthread_create(&th,NULL,serve_thread,&sa));
 assert(guard_companion_fetch(sv[0],&g,&pb,&pl,&db,&dl));
 pthread_join(th,NULL);
 assert(g.allowed && pl==sizeof(sample_prop)-1 && dl==sizeof(sample_dex)-1);
 assert(memcmp(pb,sample_prop,pl)==0 && memcmp(db,sample_dex,dl)==0);
 assert(guard_gate_post());
 munmap(pb,pl);munmap(db,dl);

#if !GUARD_BYPASS_SCENARIO_TEST
 // Production companion MUST reject SAFE latch and return no resources
 s.safe=1;s.pending=1;s.count=3;s.n=3;memcpy(s.history[0],boot_a,37);memcpy(s.history[1],boot_b,37);memcpy(s.history[2],real_boot,37);s.reason=2;
 put(d,&s,0);
 assert(!socketpair(AF_UNIX,SOCK_STREAM,0,sv));
 sa=(struct ServeArgs){sv[1],path,mpath,NULL};
 assert(!pthread_create(&th,NULL,serve_thread,&sa));
 assert(!guard_companion_fetch(sv[0],&g,&pb,&pl,&db,&dl));
 pthread_join(th,NULL);
 assert(!g.allowed && !strcmp(g.reason,"READ_ONLY_SAFE") && !pb && !db && !guard_gate_post());
 s.safe=0;s.pending=0;s.count=0;s.n=1;memcpy(s.history[0],real_boot,37);s.reason=3;put(d,&s,0);
#endif

 // Symlinked classes.dex rejected by companion
 assert(!unlinkat(md,"classes.dex",0));assert(!symlinkat("module.prop",md,"classes.dex"));
 assert(!socketpair(AF_UNIX,SOCK_STREAM,0,sv));
 sa=(struct ServeArgs){sv[1],path,mpath,NULL};
 assert(!pthread_create(&th,NULL,serve_thread,&sa));
 assert(!guard_companion_fetch(sv[0],&g,&pb,&pl,&db,&dl));
 pthread_join(th,NULL);
 assert(!g.allowed && !strcmp(g.reason,"MODULE_RESOURCE_INVALID") && !pb && !db);
 write_file_at(md,"classes.dex",sample_dex,sizeof(sample_dex)-1,0644);

 // Client rejects tampered hash, wrong nonce, wrong variant, wrong boot, truncated stream
 for(int mode=1;mode<=5;mode++) {
  assert(!socketpair(AF_UNIX,SOCK_STREAM,0,sv));
  struct BadRespArgs ba={sv[1],mode};
  assert(!pthread_create(&th,NULL,bad_resp_thread,&ba));
  assert(!guard_companion_fetch(sv[0],&g,&pb,&pl,&db,&dl));
  pthread_join(th,NULL);
  assert(!g.allowed && !pb && !db && !guard_gate_post());
 }

 assert(!unlinkat(md,"module.prop",0));assert(!unlinkat(md,"classes.dex",0));close(md);assert(!rmdir(mpath));
 close(lock);assert(!unlinkat(d,"state.bin",0));assert(!unlinkat(d,"lock",0));close(d);assert(!rmdir(path));
#if GUARD_BYPASS_SCENARIO_TEST
 assert(guard_gate_pre(&g));assert(g.allowed&&!strcmp(g.reason,"GUARD_DISABLED_TEST_ONLY"));
 assert(guard_gate_post());
 approved.checked_ns=guard_now_ns()-30000000001ull;assert(!guard_gate_post());
 assert(guard_gate_pre(&g));memcpy(approved.boot,boot_a,37);assert(!guard_gate_post());
 puts("GUARD_DISABLED_TEST_ONLY explicit pre bypass without persistent state; companion verified; post fresh/same-boot enforced; SAFE fixture reader still rejects");
#else
 puts("PRODUCTION guard SAFE fixture rejected; companion SO_PEERCRED/SHA256/SAFE verified; bypass disabled by default");
#endif
 puts("PASS companion protocol (SO_PEERCRED/nonce/variant/boot/SHA256/symlink/truncation/SAFE) + directory diagnostics + guard v1 host fixtures. No device latency claim.");
}
