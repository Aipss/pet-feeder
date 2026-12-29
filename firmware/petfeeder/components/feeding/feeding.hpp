#pragma once

#include "feeding_state.hpp"
#include "sdkconfig.h"

namespace petfeeder::feeding {

// A trusted provider must handle source validity and synchronization age.
using ClockProvider = bool (*)(int64_t &utc_seconds);
enum class Admin : uint8_t { ConfirmHardware, RevokeHardware, AutoOn, AutoOff, Commission, Recover };

#if CONFIG_PETFEEDER_FEEDING
Submit request(Request request);
Submit cancel(uint64_t request_id);
Submit administer(Admin action, uint32_t count = 0, uint32_t audited_mg = 0);
void install_clock(ClockProvider provider);
#else
inline Submit request(Request) { return Submit::Disabled; }
inline Submit cancel(uint64_t) { return Submit::Disabled; }
inline Submit administer(Admin, uint32_t = 0, uint32_t = 0) { return Submit::Disabled; }
inline void install_clock(ClockProvider) {}
#endif
}
