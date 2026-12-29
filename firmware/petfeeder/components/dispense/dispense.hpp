#pragma once

#include "dispense_state.hpp"
#include "sdkconfig.h"

namespace petfeeder::dispense {

// Task context. Queued reserves the single transaction slot; inspect read_dispense().
#if CONFIG_PETFEEDER_DISPENSE
#if !CONFIG_PETFEEDER_FEEDING
Submission request(Request request);
#endif
Submission cancel(uint32_t request_id);
Submission clear_fault();
#else
inline Submission request(Request) { return Submission::Disabled; }
inline Submission cancel(uint32_t) { return Submission::Disabled; }
inline Submission clear_fault() { return Submission::Disabled; }
#endif

}
