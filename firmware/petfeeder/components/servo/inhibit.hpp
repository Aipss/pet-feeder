#pragma once

namespace petfeeder::servo {
void initialize_inhibit();

enum class Result { ok, locked, invalid, fault };
struct Timing {
    unsigned hz;
    unsigned bits;
    constexpr bool valid() const {
        // Timer-only test envelope. No servo pulse limits have been approved.
        return hz >= 50 && hz <= 100 && bits >= 12 && bits <= 14;
    }
};

// Single startup owner. The backend has no high-level or channel routing primitive.
template<class Hardware>
class Inhibit {
    Hardware &hw;
    bool configured = false;
    bool failed = false;

public:
    explicit Inhibit(Hardware &hardware) : hw(hardware) {}
    bool fault() const { return failed; }
    bool enabled() const { return false; }

    Result off() {
        const bool low = hw.low();
        failed |= !low;
        return low ? Result::ok : Result::fault;
    }
    Result stop() {
        const bool paused = !configured || hw.pause();
        failed |= !paused;
        const auto power = off();
        return paused ? power : Result::fault;
    }
    Result init(Timing timing) {
        if (failed || off() != Result::ok || !timing.valid() || configured) {
            failed = true;
        } else {
            period_us = 1000000U / timing.hz;
            configured = hw.timer(timing);
            failed = !configured;
        }
        stop();
        return failed ? Result::fault : Result::ok;
    }
    Result enable() const { return hw.reject("EN", failed ? Result::fault : Result::locked); }
    Result output(unsigned pulse_us) {
        if (failed) return hw.reject("PWM", Result::fault);
        if (!pulse_us || !configured || pulse_us >= period_us) {
            failed = true;
            stop();
            return hw.reject("PWM", Result::invalid);
        }
        return hw.reject("PWM", Result::locked);
    }
private:
    unsigned period_us = 0;
};
}
