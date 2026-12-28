#pragma once
// Standalone policy only: no JNI, Binder, Parcel, Zygisk or Android calls.
namespace intent_policy {
using U32 = unsigned int;
using U64 = unsigned long long;
static_assert(sizeof(U32) == 4 && sizeof(U64) == 8, "integer ABI");
constexpr U32 max_codes = 16, max_flags = 8, max_entries = 16;
struct Registration {
  U64 binder = 0, proxy = 0; // adapter-owned identity tokens, NOT jobject addresses
  U32 codes[max_codes] = {}, code_count = 0;
  U32 flags[max_flags] = {}, flag_count = 0; // exact verified flag values
  bool package_binder_verified = false;
  bool abi_verified = false;
};
struct Transaction {
  U64 binder;
  U32 code, flags;
  bool exec_transact_verified, synchronous, pending_exception;
  bool reentrant;
};
enum class Reason { eligible, unverified_call, oneway, flags, code, no_registration };
struct Decision { U64 receiver; bool proxy; Reason reason; };
class Snapshot {
  Registration entries_[max_entries] = {};
  U32 count_ = 0;
  U64 epoch_ = 0;
  friend class Registry;
public:
  U64 epoch() const noexcept { return epoch_; }
  Decision decide(const Transaction& t) const noexcept;
};
class Registry {
  Snapshot next_;
public:
  explicit Registry(U64 epoch) noexcept { next_.epoch_ = epoch; }
  bool add(const Registration& r) noexcept;
  Snapshot freeze() const noexcept { return next_; } // owned copy, no mutable alias
};
// Exactly one endpoint is invoked; no catch/retry, no replacement of return/exception.
// Endpoint callbacks must use untouched original arguments, not decoded/rebuilt Parcels.
template<class Original, class Proxy>
decltype(auto) dispatch(const Decision& d, Original&& original, Proxy&& proxy) {
  if (d.proxy) return proxy(d.receiver);
  return original(d.receiver);
}
} // namespace intent_policy
