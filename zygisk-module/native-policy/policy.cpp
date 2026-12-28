#include "policy.hpp"
namespace intent_policy {
bool Registry::add(const Registration& r) noexcept {
  if (!r.binder || !r.proxy || r.proxy == r.binder || !r.package_binder_verified ||
      !r.abi_verified || !r.code_count || r.code_count > max_codes ||
      !r.flag_count || r.flag_count > max_flags || next_.count_ == max_entries) return false;
  for (U32 i = 0; i < next_.count_; ++i)
    if (next_.entries_[i].binder == r.binder || next_.entries_[i].proxy == r.binder ||
        next_.entries_[i].binder == r.proxy || next_.entries_[i].proxy == r.proxy) return false;
  for (U32 i = 0; i < r.code_count; ++i) {
    if (!r.codes[i] || r.codes[i] > 0x00ffffffU) return false;
    for (U32 j = 0; j < i; ++j) if (r.codes[i] == r.codes[j]) return false;
  }
  for (U32 i = 0; i < r.flag_count; ++i) {
    if (r.flags[i] & 1U) return false;
    for (U32 j = 0; j < i; ++j) if (r.flags[i] == r.flags[j]) return false;
  }
  next_.entries_[next_.count_++] = r;
  return true;
}
Decision Snapshot::decide(const Transaction& t) const noexcept {
  const auto original = [&](Reason why) { return Decision{t.binder, false, why}; };
  if (!t.exec_transact_verified || t.pending_exception || t.reentrant)
    return original(Reason::unverified_call);
  if (!t.synchronous || (t.flags & 1U)) return original(Reason::oneway);
  if (!t.code || t.code > 0x00ffffffU) return original(Reason::code);
  for (U32 i = 0; i < count_; ++i) {
    const auto& r = entries_[i];
    if (r.binder != t.binder) continue;
    bool flag = false, code = false;
    for (U32 j = 0; j < r.flag_count; ++j) flag |= r.flags[j] == t.flags;
    for (U32 j = 0; j < r.code_count; ++j) code |= r.codes[j] == t.code;
    if (!flag) return original(Reason::flags);
    if (!code) return original(Reason::code);
    return {r.proxy, true, Reason::eligible};
  }
  return original(Reason::no_registration);
}
} // namespace intent_policy
