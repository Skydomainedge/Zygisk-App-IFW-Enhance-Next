// SPDX-License-Identifier: ISC
#include "adapter.hpp"
#include <errno.h>
#include <poll.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>
#include <string.h>
namespace production_adapter {
namespace {
long long now() noexcept {
    timespec t{};
    if (clock_gettime(CLOCK_MONOTONIC, &t) != 0) return -1;
    return static_cast<long long>(t.tv_sec)*1000 + t.tv_nsec/1000000;
}
bool transfer(int fd, uint8_t* p, unsigned n, bool sending, long long end) noexcept {
    while (n) {
        const auto t=now();
        if (t<0 || t>=end) return false;
        pollfd f{fd, static_cast<short>(sending ? POLLOUT : POLLIN), 0};
        int ready=poll(&f,1,static_cast<int>(end-t));
        if (ready<0 && errno==EINTR) continue;
        if (ready<=0 || !(f.revents & f.events)) return false;
        auto r=sending ? send(fd,p,n,MSG_DONTWAIT|MSG_NOSIGNAL) : recv(fd,p,n,MSG_DONTWAIT);
        if (r<0 && (errno==EINTR || errno==EAGAIN || errno==EWOULDBLOCK)) continue;
        if (r<=0) return false;
        p+=r; n-=static_cast<unsigned>(r);
    }
    return true;
}
}
bool query_companion(int fd) noexcept {
    if (fd<0) return false;
    const auto t=now(); uint8_t q[8],r[8]{}; memcpy(q,query,8);
    bool ok=t>=0 && transfer(fd,q,8,true,t+100) && transfer(fd,r,8,false,t+100)
        && memcmp(r,blocked,8)==0;
    close(fd); return ok;
}
void serve_companion(int fd) noexcept {
    if (fd<0) return;
    const auto t=now(); uint8_t q[8]{},r[8]; memcpy(r,blocked,8);
    if (t>=0 && transfer(fd,q,8,false,t+100) && memcmp(q,query,8)==0)
        (void)transfer(fd,r,8,true,t+100);
    close(fd);
}
}
