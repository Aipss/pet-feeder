#pragma once

#include "servo_state.hpp"
#include "sdkconfig.h"

namespace petfeeder::servo {

// Nonblocking task-context submission. Ok means queued, not motion completed.
#if CONFIG_PETFEEDER_SERVO
Result request(Command command);
#else
inline Result request(Command) { return Result::Disabled; }
#endif

}
