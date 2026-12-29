#pragma once

#include "gate.hpp"
#include "esp_err.h"
#include "sdkconfig.h"

namespace petfeeder::servo {

esp_err_t start();

#if CONFIG_PETFEEDER_SERVO_CONSOLE
// Local UART0 maintenance only. The public servo.hpp exposes logical commands.
Result submit_maintenance(const Action &action);
esp_err_t register_console_command();
#endif

}
