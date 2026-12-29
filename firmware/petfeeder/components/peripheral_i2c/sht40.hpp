#pragma once

#include "bus.hpp"
#include "environment_state.hpp"

#include <algorithm>

namespace petfeeder::peripheral {

constexpr uint8_t crc8(uint8_t first, uint8_t second)
{
    uint8_t crc = 0xff;
    for (uint8_t value : {first, second}) {
        crc ^= value;
        for (int bit = 0; bit < 8; ++bit) {
            crc = static_cast<uint8_t>((crc << 1) ^ ((crc & 0x80) ? 0x31 : 0));
        }
    }
    return crc;
}

inline Result decode_sht40(const std::array<uint8_t, 6> &frame, int64_t captured_ms,
                           system_state::EnvironmentState &state)
{
    if (crc8(frame[0], frame[1]) != frame[2] || crc8(frame[3], frame[4]) != frame[5]) {
        return Result::Crc;
    }
    const auto temperature = static_cast<uint16_t>((frame[0] << 8) | frame[1]);
    const auto humidity = static_cast<uint16_t>((frame[3] << 8) | frame[4]);
    state = {true, -45.0f + 175.0f * temperature / 65535.0f,
             std::clamp(-6.0f + 125.0f * humidity / 65535.0f, 0.0f, 100.0f),
             temperature, humidity, captured_ms, 0, system_state::EnvironmentError::None};
    return Result::Ok;
}

inline void record_sensor_failure(Result result, system_state::EnvironmentState &state)
{
    using Error = system_state::EnvironmentError;
    state.valid = false;
    if (state.consecutive_errors != UINT32_MAX) {
        ++state.consecutive_errors;
    }
    switch (result) {
    case Result::Crc: state.error = Error::Crc; break;
    case Result::NoDevice: state.error = Error::NoDevice; break;
    case Result::Timeout: state.error = Error::Timeout; break;
    default: state.error = Error::Bus; break;
    }
}

template <class BusType>
Result start_measurement(BusType &bus)
{
    constexpr uint8_t high_precision = 0xfd;
    return bus.write(Slot::Sensor, &high_precision, 1);
}

template <class BusType>
Result finish_measurement(BusType &bus, int64_t captured_ms, system_state::EnvironmentState &state)
{
    std::array<uint8_t, 6> frame{};
    auto result = bus.read(Slot::Sensor, frame.data(), frame.size());
    if (result == Result::Ok) {
        result = decode_sht40(frame, captured_ms, state);
    }
    if (result != Result::Ok) {
        record_sensor_failure(result, state);
    }
    return result;
}
}
