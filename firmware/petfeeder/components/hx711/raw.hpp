#pragma once
#include "protocol.hpp"

namespace petfeeder::hx711 {
struct RawStats {
    int64_t stamp = 0, interval = 0, elapsed = 0;
    int32_t raw = 0, low = 0, high = 0;
    unsigned count = 0, timeouts = 0, faults = 0, window = 0, periods = 0;
    bool valid = false;

    void update(ReadResult result, int32_t value, int64_t us)
    {
        if (result == ReadResult::Waiting) return;
        if (result != ReadResult::Sample || value == adc_min || value == adc_max) {
            valid = false;
            if (result == ReadResult::Timeout) ++timeouts;
            else ++faults;
            interval = 0;
            return;
        }
        if (valid) {
            interval = us - stamp;
            elapsed += interval;
            ++periods;
        }
        valid = true;
        stamp = us;
        raw = value;
        if (!window || value < low) low = value;
        if (!window || value > high) high = value;
        ++window;
        ++count;
    }
    unsigned milli_sps() const { return elapsed ? periods * 1000000000ULL / elapsed : 0; }
    void clear_window() { window = periods = 0; elapsed = low = high = 0; }
};
}
