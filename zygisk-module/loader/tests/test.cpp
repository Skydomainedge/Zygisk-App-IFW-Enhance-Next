// SPDX-License-Identifier: ISC
#include <sys/types.h>
#include <stdint.h>
#include "zygisk.hpp"
#include "adapter.hpp"
#include <cassert>
#include <chrono>
#include <cstring>
#include <sys/socket.h>
#include <thread>
#include <unistd.h>
using namespace production_adapter;
static zygisk::internal::module_abi* module;
static int connects=0,unloads=0,hooks=0;
static std::thread peer;
static bool reg(zygisk::internal::api_table*,zygisk::internal::module_abi* m){module=m;return true;}
static void option(void*,zygisk::Option o){assert(o==zygisk::DLCLOSE_MODULE_LIBRARY);++unloads;}
static int connection(void*) {
    ++connects; int s[2]; assert(socketpair(AF_UNIX,SOCK_STREAM,0,s)==0);
    peer=std::thread([fd=s[1]]{serve_companion(fd);});
    return s[0];
}
static void hook(JNIEnv*,const char*,JNINativeMethod*,int){++hooks;}
int main(){
    int s[2];
    assert(socketpair(AF_UNIX,SOCK_STREAM,0,s)==0);
    std::thread valid([&]{serve_companion(s[1]);});
    assert(query_companion(s[0]));valid.join();
    assert(!query_companion(-1));
    assert(socketpair(AF_UNIX,SOCK_STREAM,0,s)==0);
    std::thread malformed([&]{uint8_t q[8];assert(recv(s[1],q,8,MSG_WAITALL)==8);uint8_t r[8]{};assert(send(s[1],r,8,MSG_NOSIGNAL)==8);close(s[1]);});
    assert(!query_companion(s[0])); malformed.join();
    assert(socketpair(AF_UNIX,SOCK_STREAM,0,s)==0);
    const auto start=std::chrono::steady_clock::now();
    assert(!query_companion(s[0])); close(s[1]);
    assert(std::chrono::steady_clock::now()-start < std::chrono::seconds(1));
    assert(socketpair(AF_UNIX,SOCK_STREAM,0,s)==0);
    std::thread unknown([&]{serve_companion(s[1]);});
    uint8_t bad[8]{};assert(send(s[0],bad,8,MSG_NOSIGNAL)==8);assert(recv(s[0],bad,8,0)==0);close(s[0]);unknown.join();
    zygisk::internal::api_table table{};
    table.registerModule=reg;table.connectCompanion=connection;table.setOption=option;table.hookJniNativeMethods=hook;
    zygisk_module_entry(&table,nullptr);
    assert(module && module->api_version==5 && status()==Status::loaded);
    module->preAppSpecialize(module->impl,nullptr);
    assert(connects==0 && unloads==1 && status()==Status::unsupported_process);
    module->postAppSpecialize(module->impl,nullptr);
    zygisk_module_entry(&table,nullptr);
    module->preServerSpecialize(module->impl,nullptr);
    peer.join();
    assert(connects==1 && unloads==2 && status()==Status::blocked_missing_transaction_and_loader_api);
    module->postServerSpecialize(module->impl,nullptr);
    assert(hooks==0);
    table.connectCompanion=nullptr;zygisk_module_entry(&table,nullptr);
    module->preServerSpecialize(module->impl,nullptr);
    assert(status()==Status::companion_unavailable && unloads==3);
    // Production never reaches a READY state, even with a successful companion handshake.
    return 0;
}
