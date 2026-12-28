#include "policy.hpp"
#include <cassert>
#include <iostream>
#include <thread>
#include <atomic>
using namespace intent_policy;
int main() {
  Registration r; r.binder=10; r.proxy=20; r.codes[0]=42; r.code_count=1;
  r.flag_count=1; r.package_binder_verified=true; r.abi_verified=true;
  Registry registry(7); auto empty=registry.freeze(); assert(registry.add(r));
  const auto snapshot=registry.freeze(); Transaction t{10,42,0,true,true,false,false};
  assert(!empty.decide(t).proxy && snapshot.epoch()==7 && snapshot.decide(t).proxy);
  assert(!registry.add(r));
  r.binder=30; r.proxy=40;
  auto bad=r; bad.package_binder_verified=false; assert(!registry.add(bad));
  bad=r; bad.abi_verified=false; assert(!registry.add(bad));
  bad=r; bad.flags[0]=1; assert(!registry.add(bad));
  bad=r; bad.codes[0]=0x5f434d44; assert(!registry.add(bad));
  bad=r; bad.code_count=max_codes+1; assert(!registry.add(bad));
  bad=r; bad.flag_count=max_flags+1; assert(!registry.add(bad));
  bad=r; bad.code_count=2; bad.codes[1]=42; assert(!registry.add(bad));
  bad=r; bad.flag_count=2; assert(!registry.add(bad));
  bad=r; bad.proxy=10; assert(!registry.add(bad));
  assert(registry.add(r)); assert(!snapshot.decide({30,42,0,true,true,false,false}).proxy);
  for (auto code : {0U,41U,43U,0x5f434d44U,0x5f444d50U,0x5f4e5446U,0xffffffffU}) {
    auto x=t; x.code=code; assert(!snapshot.decide(x).proxy);
  }
  for (U32 f=1; f<65536; ++f) { auto x=t; x.flags=f; assert(!snapshot.decide(x).proxy); }
  for (int k=0;k<6;++k) {
    auto x=t;
    if(k==0)x.binder=99; if(k==1)x.exec_transact_verified=false;
    if(k==2)x.synchronous=false; if(k==3)x.pending_exception=true;
    if(k==4)x.reentrant=true; if(k==5)x.binder=0;
    assert(!snapshot.decide(x).proxy);
  }
  int originals=0,proxies=0;
  auto original=[&](U64 receiver){++originals; assert(receiver==10); return false;};
  auto proxy=[&](U64 receiver){++proxies; assert(receiver==20); return false;};
  assert(!dispatch(snapshot.decide(t),original,proxy)); assert(originals==0 && proxies==1);
  auto x=t; x.code=43; assert(!dispatch(snapshot.decide(x),original,proxy));
  assert(originals==1 && proxies==1);
  try { dispatch(snapshot.decide(t),original,[&](U64)->bool{++proxies; throw 123;}); assert(false); }
  catch(int value) { assert(value==123 && originals==1 && proxies==2); }
  try { dispatch(snapshot.decide(x),[&](U64)->bool{++originals;throw 456;},proxy);assert(false); }
  catch(int value) { assert(value==456 && originals==2 && proxies==2); }
  std::atomic<int> hits{0}; auto read=[&]{for(int n=0;n<10000;++n) if(snapshot.decide(t).proxy)++hits;};
  std::thread a(read), b(read); a.join(); b.join(); assert(hits==20000);
  Registry full(8); for(U32 i=0;i<max_entries;++i){r.binder=100+i*2;r.proxy=r.binder+1;assert(full.add(r));}
  r.binder=999;r.proxy=1000;assert(!full.add(r));
  std::cout << "PASS: registration validation, owned snapshots, 65535 flag negatives, reserved/unknown codes, bypass, exactly-once false/exception, 20000 concurrent reads, capacity\n";
}
