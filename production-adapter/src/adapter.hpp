// SPDX-License-Identifier: ISC
#pragma once
#include <stdint.h>
namespace production_adapter {
// Fixed byte protocol, not native-struct serialization. Status is never READY.
constexpr uint8_t query[8] = {'I','T','A','Q',1,0,0,0};
constexpr uint8_t blocked[8] = {'I','T','A','R',1,1,0,0};
enum class Status : uint32_t { unloaded, loaded, unsupported_process,
    blocked_missing_transaction_and_loader_api, companion_unavailable };
// Owns and closes fd; bounded total I/O deadline; no command execution or policy mutation.
bool query_companion(int fd) noexcept;
void serve_companion(int fd) noexcept;
Status status() noexcept;
}
