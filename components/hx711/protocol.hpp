#pragma once

#include <cstdint>

namespace petfeeder::hx711 {

enum class Mode : uint8_t { A128 = 25, B32 = 26, A64 = 27 };
enum class ReadResult : uint8_t { Waiting, Sample, Timeout, ProtocolError };

inline constexpr int32_t adc_min = -8388608;
inline constexpr int32_t adc_max = 8388607;

constexpr int32_t decode_adc(uint32_t bits)
{
    bits &= 0xffffff;
    return static_cast<int32_t>(bits) - ((bits & 0x800000) ? 0x1000000 : 0);
}

constexpr ReadResult ready_status(bool dout_high, int64_t elapsed_ms, int64_t timeout_ms)
{
    // A conversion held during a scheduler stall has unknown age.
    if (elapsed_ms >= timeout_ms) {
        return ReadResult::Timeout;
    }
    return dout_high ? ReadResult::Waiting : ReadResult::Sample;
}

// The board backend calls this inside a short critical section. Pulse returns
// the DOUT bit sampled while PD_SCK is high and leaves PD_SCK low.
template <class Bus>
[[gnu::always_inline]] inline ReadResult transfer(Bus &bus, Mode mode, int32_t &adc)
{
    if (bus.dout_high()) {
        return ReadResult::Waiting;
    }

    bus.delay_us(1);  // DOUT falling edge to first PD_SCK rising edge
    uint32_t bits = 0;
    for (unsigned pulse = 0; pulse < static_cast<unsigned>(mode); ++pulse) {
        const bool bit = bus.pulse();
        if (pulse < 24) {
            bits = (bits << 1) | bit;
        }
    }
    if (!bus.dout_high()) {
        return ReadResult::ProtocolError;
    }
    adc = decode_adc(bits);
    return ReadResult::Sample;
}

}
