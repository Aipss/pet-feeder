#pragma once

#include <cstdint>
#include <limits>

namespace petfeeder::system_state {

enum class EnvironmentError : uint8_t {
    Disabled, Waiting, None, NoDevice, Timeout, Bus, Crc, Stale, TaskUnavailable, InvalidFrame, Overflow
};

struct EnvironmentState {
    bool valid = false;
    float temperature_c = std::numeric_limits<float>::quiet_NaN();
    float humidity_rh = std::numeric_limits<float>::quiet_NaN();
    uint16_t raw_temperature = 0;
    uint16_t raw_humidity = 0;
    int64_t sample_time_ms = -1;
    uint32_t consecutive_errors = 0;
    EnvironmentError error = EnvironmentError::Disabled;
};

struct EnvironmentPairState {
    EnvironmentState room;
    EnvironmentState tank;
};

inline void expire_environment(EnvironmentState &state, int64_t now_ms, int64_t stale_ms)
{
    if (state.valid && (state.sample_time_ms < 0 || now_ms < state.sample_time_ms ||
                        now_ms - state.sample_time_ms >= stale_ms)) {
        state.valid = false;
        state.error = EnvironmentError::Stale;
    }
}
}
