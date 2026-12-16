#pragma once

#include "esp_err.h"
#include "sdkconfig.h"

namespace petfeeder::network {
#if CONFIG_PETFEEDER_NETWORK
esp_err_t start();
// Task context. The owner stops and releases STA. A reboot starts a new session.
void stop();
#else
inline void stop() {}
#endif
}
