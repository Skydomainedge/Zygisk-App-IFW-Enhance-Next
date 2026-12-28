// Host-only transport experiment. No Zygisk lifecycle or SELinux assertions.
#include <sys/socket.h>
#include <sys/wait.h>
#include <poll.h>
#include <unistd.h>
#include <fcntl.h>
#include <dirent.h>
#include <arpa/inet.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <signal.h>

static const size_t MAX_FRAME=16384;
static size_t chunk=SIZE_MAX;
static int inject_intr=0,inject_again=0;
static unsigned long calls=0,short_ops=0,intrs=0,agains=0;
static int64_t now_ms(){timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1000LL+t.tv_nsec/1000000;}
static int ready(int fd,short events,int64_t end){
 for(;;){int64_t left=end-now_ms();if(left<=0){errno=ETIMEDOUT;return -1;}pollfd p={fd,events,0};int r=poll(&p,1,(int)left);if(r>0)return 0;if(r==0){errno=ETIMEDOUT;return -1;}if(errno!=EINTR)return -1;}
}
static ssize_t sysio(int fd,void *p,size_t n,bool send_it){
 ++calls;if(inject_intr>0){--inject_intr;++intrs;errno=EINTR;return -1;}if(inject_again>0){--inject_again;++agains;errno=EAGAIN;return -1;}
 size_t k=n<chunk?n:chunk;if(k<n)++short_ops;
 return send_it?send(fd,p,k,MSG_DONTWAIT|MSG_NOSIGNAL):recv(fd,p,k,MSG_DONTWAIT);
}
static int exact(int fd,void *p,size_t n,bool send_it,int64_t end){
 size_t off=0;while(off<n){if(now_ms()>=end){errno=ETIMEDOUT;return -1;}ssize_t r=sysio(fd,(char*)p+off,n-off,send_it);if(r>0){off+=(size_t)r;continue;}if(r==0){errno=ECONNRESET;return -1;}if(errno==EINTR)continue;if(errno==EAGAIN||errno==EWOULDBLOCK){if(ready(fd,send_it?POLLOUT:POLLIN,end)<0)return -1;continue;}return -1;}return 0;
}
static int put(int fd,const void *p,size_t n,int64_t end){if(n>MAX_FRAME){errno=EMSGSIZE;return -1;}uint32_t h=htonl((uint32_t)n);if(exact(fd,&h,4,true,end)<0)return -1;return exact(fd,(void*)p,n,true,end);}
static int get(int fd,void *p,size_t *n,int64_t end){uint32_t h;if(exact(fd,&h,4,false,end)<0)return -1;size_t len=ntohl(h);if(len>MAX_FRAME||len>*n){errno=EMSGSIZE;return -1;}*n=len;return exact(fd,p,len,false,end);}
// Single packet on an ephemeral bootstrap only. Receiver takes ownership of all
// received rights immediately, closes every fd on rejection, and returns one fd.
static int parse_rights(msghdr *m){
 int fds[32],count=0;bool bad=(m->msg_flags&(MSG_CTRUNC|MSG_TRUNC))!=0;size_t off=0;
 while(off<m->msg_controllen){
  if(m->msg_controllen-off<sizeof(cmsghdr)){bad=true;break;}
  cmsghdr *c=(cmsghdr*)((char*)m->msg_control+off);
  if(c->cmsg_len<CMSG_LEN(0)||c->cmsg_len>m->msg_controllen-off){bad=true;break;}
  size_t n=c->cmsg_len-CMSG_LEN(0);
  if(c->cmsg_level!=SOL_SOCKET||c->cmsg_type!=SCM_RIGHTS)bad=true;
  else {if(n%sizeof(int))bad=true;for(size_t i=0;i+sizeof(int)<=n;i+=sizeof(int)){int fd;memcpy(&fd,(char*)CMSG_DATA(c)+i,sizeof(fd));if(count<32)fds[count++]=fd;else {close(fd);bad=true;}}}
  size_t step=CMSG_ALIGN(c->cmsg_len);if(step>m->msg_controllen-off){if(c->cmsg_len!=m->msg_controllen-off)bad=true;break;}off+=step;
 }
 if(bad||count!=1){for(int i=0;i<count;++i)close(fds[i]);errno=EPROTO;return -1;}return fds[0];
}
static int pass(int boot,int *fds,size_t count){
 char data='F';iovec iov={&data,1};alignas(cmsghdr) char control[CMSG_SPACE(sizeof(int)*4)]={};msghdr m={};m.msg_iov=&iov;m.msg_iovlen=1;m.msg_control=control;m.msg_controllen=CMSG_SPACE(sizeof(int)*count);cmsghdr *c=CMSG_FIRSTHDR(&m);c->cmsg_level=SOL_SOCKET;c->cmsg_type=SCM_RIGHTS;c->cmsg_len=CMSG_LEN(sizeof(int)*count);memcpy(CMSG_DATA(c),fds,sizeof(int)*count);
 return sendmsg(boot,&m,MSG_NOSIGNAL)==1?0:-1;
}
static int take(int boot,size_t cap=4){char data=0;iovec iov={&data,1};alignas(cmsghdr) char control[CMSG_SPACE(sizeof(int)*4)]={};msghdr m={};m.msg_iov=&iov;m.msg_iovlen=1;m.msg_control=control;m.msg_controllen=cap==0?0:CMSG_SPACE(sizeof(int)*cap);ssize_t r=recvmsg(boot,&m,MSG_CMSG_CLOEXEC);if(r!=1||data!='F')m.msg_flags|=MSG_TRUNC;return parse_rights(&m);}
static int fdcount(){DIR *d=opendir("/proc/self/fd");if(!d)return -1;int n=0;while(dirent *e=readdir(d))if(strcmp(e->d_name,".")&&strcmp(e->d_name,".."))++n;closedir(d);return n;}
static void pair(int *s,int type=SOCK_STREAM){if(socketpair(AF_UNIX,type|SOCK_CLOEXEC,0,s))abort();int tiny=512;setsockopt(s[0],SOL_SOCKET,SO_SNDBUF,&tiny,sizeof(tiny));setsockopt(s[1],SOL_SOCKET,SO_SNDBUF,&tiny,sizeof(tiny));}
static int failures=0,tests=0;
static void check(bool b,const char *name){++tests;printf("%s %s\n",b?"PASS":"FAIL",name);if(!b)++failures;}
static bool ack(const char *s,size_t n,const char *boot,const char *token,const char *phase){char expected[128];int l=snprintf(expected,sizeof(expected),"ACK|%s|%s|%s",boot,token,phase);return l>=0&&(size_t)l==n&&!memcmp(s,expected,n);}
static void integration(){
 int b[2];pair(b,SOCK_SEQPACKET);pid_t child=fork();if(child==0){close(b[0]);int child_base=fdcount();int business=take(b[1]);close(b[1]);if(business<0)_exit(10);if(!(fcntl(business,F_GETFD)&FD_CLOEXEC))_exit(11);char data[MAX_FRAME];const char *a="ACK|synthetic-boot|synthetic-token|pre";if(put(business,a,strlen(a),now_ms()+2000))_exit(12);
 for(int j=0;j<2;++j){size_t n=sizeof(data);if(get(business,data,&n,now_ms()+3000)||n!=MAX_FRAME)_exit(13);for(size_t i=0;i<n;++i)if(data[i]!=(char)(i+j))_exit(14);if(put(business,data,n,now_ms()+3000))_exit(15);}close(business);if(fdcount()!=child_base-1)_exit(16);_exit(0);}
 close(b[1]);int s[2];pair(s);check(pass(b[0],&s[1],1)==0,"SCM_RIGHTS independent business fd");close(s[1]);close(b[0]); // bootstrap is gone BEFORE any business I/O
 char data[MAX_FRAME];size_t n=sizeof(data);int r=get(s[0],data,&n,now_ms()+2000);check(!r&&ack(data,n,"synthetic-boot","synthetic-token","pre"),"ACK bound to boot token phase after bootstrap close");
 for(int j=0;j<2;++j){for(size_t i=0;i<sizeof(data);++i)data[i]=(char)(i+j);r=put(s[0],data,sizeof(data),now_ms()+3000);n=sizeof(data);r|=get(s[0],data,&n,now_ms()+3000);bool valid=!r&&n==MAX_FRAME;for(size_t i=0;i<n&&valid;++i)valid=data[i]==(char)(i+j);check(valid,j?"second 16KiB roundtrip":"first 16KiB roundtrip");}close(s[0]);int status=0;waitpid(child,&status,0);check(WIFEXITED(status)&&WEXITSTATUS(status)==0,"peer validates both frames; received fd CLOEXEC");
}
int main(){
 signal(SIGPIPE,SIG_IGN);int baseline=fdcount();chunk=37;inject_intr=3;inject_again=3;integration();check(short_ops>0&&intrs==3&&agains==3,"partial + injected EINTR/EAGAIN retry paths");
 const char *a="ACK|b|t|pre";check(ack(a,strlen(a),"b","t","pre"),"valid ACK");check(!ack(a,strlen(a),"other","t","pre"),"reject wrong boot");check(!ack(a,strlen(a),"b","wrong","pre"),"reject wrong token");check(!ack(a,strlen(a),"b","t","post"),"reject wrong phase");
 int s[2];char data[MAX_FRAME];size_t n;pair(s);close(s[1]);n=sizeof(data);check(get(s[0],data,&n,now_ms()+100)<0&&errno==ECONNRESET,"EOF header");close(s[0]);
 pair(s);uint32_t h=htonl(100);send(s[1],&h,4,0);send(s[1],"abc",3,0);close(s[1]);n=sizeof(data);check(get(s[0],data,&n,now_ms()+100)<0&&errno==ECONNRESET,"truncated payload EOF");close(s[0]);
 pair(s);send(s[1],"a",1,0);close(s[1]);n=sizeof(data);check(get(s[0],data,&n,now_ms()+100)<0,"truncated header");close(s[0]);
 pair(s);n=sizeof(data);int64_t start=now_ms();check(get(s[0],data,&n,start+40)<0&&errno==ETIMEDOUT&&now_ms()-start<500,"absolute monotonic receive deadline");close(s[0]);close(s[1]);
 pair(s);memset(data,0,sizeof(data));start=now_ms();check(put(s[0],data,sizeof(data),start+40)<0&&errno==ETIMEDOUT&&now_ms()-start<500,"backpressure send deadline EAGAIN");close(s[0]);close(s[1]);
 pair(s);h=htonl(MAX_FRAME+1);send(s[1],&h,4,0);n=sizeof(data);check(get(s[0],data,&n,now_ms()+100)<0&&errno==EMSGSIZE,"oversize receive rejected before allocation");check(put(s[0],data,MAX_FRAME+1,now_ms()+100)<0&&errno==EMSGSIZE,"oversize send rejected");close(s[0]);close(s[1]);
 for(int mode=0;mode<3;++mode){int b[2],p[2];pair(b,SOCK_SEQPACKET);pair(p);int fds[4]={p[0],p[1],p[0],p[1]};int before=fdcount();pass(b[0],fds,mode==0?2:4);int got=take(b[1],mode==0?4:(mode==1?1:0));check(got<0,mode==0?"reject multiple received FDs":"reject real MSG_CTRUNC rights packet");if(got>=0)close(got);check(fdcount()==before,"rejected ancillary rights do not leak");close(b[0]);close(b[1]);close(p[0]);close(p[1]);}
 alignas(cmsghdr) char cbuf[CMSG_SPACE(sizeof(int))]={};msghdr m={};m.msg_control=cbuf;m.msg_controllen=sizeof(cbuf);cmsghdr *c=(cmsghdr*)cbuf;c->cmsg_len=sizeof(cmsghdr)-1;check(parse_rights(&m)<0,"synthetic malformed cmsg length");c->cmsg_len=CMSG_LEN(0);c->cmsg_level=0;c->cmsg_type=0;m.msg_controllen=CMSG_LEN(0);check(parse_rights(&m)<0,"synthetic wrong cmsg type");
 int end=fdcount();check(end==baseline,"final process FD baseline restored");printf("SUMMARY tests=%d failures=%d fd_before=%d fd_after=%d calls=%lu partial=%lu injected_eintr=%lu injected_eagain=%lu\n",tests,failures,baseline,end,calls,short_ops,intrs,agains);return failures?1:0;
}
