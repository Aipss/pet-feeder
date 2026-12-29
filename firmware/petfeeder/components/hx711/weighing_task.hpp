#pragma once

#include "weight_channel.hpp"

#include "esp_err.h"

namespace petfeeder::hx711 {

esp_err_t start();

#if !CONFIG_PETFEEDER_HX_CAL
enum class Operation : uint8_t { Tare, Calibrate };

// Start once from app_main. Nonblocking requests are accepted from task context after start.
// Each accepted request captures a new stable window and logs its final result.
esp_err_t request(Channel channel, Operation operation, double reference_g = 0.0);
esp_err_t register_console_command();
#endif

}
