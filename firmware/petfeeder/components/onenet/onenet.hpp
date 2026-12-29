#pragma once
#include "esp_err.h"
#include "sdkconfig.h"

namespace petfeeder::onenet {
#if CONFIG_PETFEEDER_ONENET
esp_err_t start();
void stop();
#else
inline void stop() {}
#endif
}
