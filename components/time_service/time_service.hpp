#pragma once

#include "esp_err.h"
#include "sdkconfig.h"

#include <cstdint>

namespace petfeeder::time_service {
#if CONFIG_PETFEEDER_TIME_SERVICE
esp_err_t start();
bool trusted_utc(int64_t &utc_seconds);
#else
inline bool trusted_utc(int64_t &) { return false; }
#endif
}
