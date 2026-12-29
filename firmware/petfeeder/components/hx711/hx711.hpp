#pragma once

#include "protocol.hpp"

#include "driver/gpio.h"
#include "freertos/FreeRTOS.h"

namespace petfeeder::hx711 {

// Owned by a single task. Readiness polling yields to the owner between calls.
class Hx711 {
public:
    Hx711(int sck, int dout, Mode mode = Mode::A128, int64_t ready_timeout_ms = 500);
    esp_err_t init(int64_t now_ms);
    // Call only after successful init. Only Sample supplies a usable ADC code.
    ReadResult poll(int64_t now_ms, int32_t &adc);

private:
    void reset(int64_t now_ms);
    ReadResult clock_sample(int32_t &adc);

    gpio_num_t sck_;
    gpio_num_t dout_;
    Mode mode_;
    int64_t ready_timeout_ms_;
    int64_t wait_since_ms_ = 0;
    int64_t settle_until_ms_ = 0;
    bool needs_mode_selection_ = false;
    portMUX_TYPE pulse_lock_ = portMUX_INITIALIZER_UNLOCKED;
};

}
