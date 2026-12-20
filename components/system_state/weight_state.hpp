#pragma once

#include <cstdint>
#include <limits>

namespace petfeeder::system_state {

enum class WeightError : uint8_t {
    Disabled, Waiting, None, Timeout, Protocol, Gpio, InvalidSample, Stale, TaskUnavailable
};

enum class CalibrationStatus : uint8_t {
    Missing, Invalid, StorageError, TareOnly, Calibrated
};

struct WeightChannelState {
    bool raw_valid = false;
    bool calibrated = false;
    bool weight_valid = false;
    bool stable = false;
    int32_t raw_adc = 0;
    float weight_g = std::numeric_limits<float>::quiet_NaN();
    int64_t sample_time_ms = -1;
    uint32_t consecutive_errors = 0;
    uint32_t calibration_revision = 0;
    WeightError error = WeightError::Disabled;
    CalibrationStatus calibration = CalibrationStatus::Missing;
    double filtered_raw = 0;
};

struct WeightState {
    WeightChannelState bowl;
    WeightChannelState hopper;
};

inline constexpr int64_t weight_stale_ms = 750;

inline void invalidate_weight_sample(WeightChannelState &state, WeightError error)
{
    state.raw_valid = false;
    state.weight_valid = false;
    state.stable = false;
    state.weight_g = std::numeric_limits<float>::quiet_NaN();
    state.error = error;
}

inline void expire_weight_sample(WeightChannelState &state, int64_t now_ms)
{
    if (state.raw_valid && (state.sample_time_ms < 0 || now_ms < state.sample_time_ms ||
                           now_ms - state.sample_time_ms >= weight_stale_ms)) {
        invalidate_weight_sample(state, WeightError::Stale);
    }
}

}
