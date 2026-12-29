#pragma once
#include <cstdint>
#include <cstring>

namespace petfeeder::bench::power {
enum class Op { invalid, status, off, arm, confirm, beat, simulate };
struct Request { Op op{}; uint32_t value{}, seq{}; };

inline Request parse(const char *s) {
    if (!s) return {};
    if (!std::strcmp(s,"servo power status")) return {Op::status};
    if (!std::strcmp(s,"servo power off") || !std::strcmp(s,"servo stop")) return {Op::off};
    if (std::strncmp(s,"servo power ",12)) return {};
    s += 12;
    Op op;
    if (!std::strncmp(s,"on ",3)) { op = Op::arm; s += 3; }
    else if (!std::strncmp(s,"GO ",3)) { op = Op::confirm; s += 3; }
    else if (!std::strncmp(s,"beat ",5)) { op = Op::beat; s += 5; }
    else return {};
    if (*s < '1' || *s > '9') return {};
    uint32_t value = 0;
    for (; *s; ++s) {
        if (*s < '0' || *s > '9') return {};
        const unsigned digit = *s - '0';
        if (value > (UINT32_MAX - digit) / 10) return {};
        value = value * 10 + digit;
    }
    return {op,value};
}

enum class Phase { off, armed, on, fault };
enum class Cause { idle, manual, done, expired, lost, rejected, hardware, reboot, disconnected, internal };

// All deadlines are absolute monotonic microseconds. No ISR logging or allocation.
template<class Pins, bool Dry = false, bool Sequenced = false>
struct Guard {
    Pins &pins;
    Phase phase = Phase::off;
    Cause cause = Cause::idle;
    uint32_t token = 0, previous = 0, ms = 0;
    int64_t deadline = 0, lease = 0, cooldown = 0;
    int64_t started = 0, stopped = 0;
    bool high_seen = false, low_seen = false;
    unsigned events = 0;
    uint32_t received{}, valid{}, invalid{}, last_seq{}, missing{};
    int64_t last_rx{}, max_gap{};

    void reset_stats() {
        received = valid = invalid = last_seq = missing = 0;
        last_rx = max_gap = 0;
    }

    [[gnu::always_inline]] bool busy() const {
        return phase == Phase::armed || phase == Phase::on;
    }
#if CONFIG_PF_R3_DIAG
    struct Trace {
        Cause trigger{};
        unsigned samples{}, input_bits{}, latch_bits{}, first_low_n{}, retries{}, extra_off{}, inject{};
        int64_t first_us{}, anomaly_us{}, first_low_us{}, last_us{};
        bool bad_config{}, rebound{}, first_physical{}, pre_fault{};
        [[gnu::always_inline]] bool pending() const { return samples && samples < 5; }
        const char *result() const {
            if (bad_config) return "config_fault";
            if (!samples) return "none";
            if (latch_bits) return "latch_fault";
            if (rebound) return "rebound";
            if (!first_low_n) return pending() ? "high_pending" : "persistent_high";
            return first_low_n == 1 ? "immediate_low" : "delayed_low";
        }
    } trace{};

    [[gnu::always_inline]] void fault(int64_t t) {
        if (!trace.anomaly_us) trace.anomaly_us = t;
        if (phase != Phase::fault) {
            ++events;
            phase = Phase::fault;
            cause = Cause::hardware;
        }
    }
    [[gnu::always_inline]] void observe(bool physical, bool latch, int64_t t, bool config) {
        auto &d = trace;
        const unsigned i = d.samples++;
        bool input = physical;
        if constexpr (Dry) { // Synthetic observations never change the real registers.
            input |= d.inject == 2 || (d.inject == 1 && !i) || (d.inject == 3 && i == 2);
        }
        if (!i) {
            d.first_us = t;
            d.first_physical = physical;
            low_seen = !input;
        }
        d.last_us = t;
        d.input_bits |= unsigned(input) << i;
        d.latch_bits |= unsigned(latch) << i;
        d.bad_config |= !config;
        if (input && d.first_low_n) d.rebound = true;
        if (!input && !d.first_low_n) {
            d.first_low_us = t;
            d.first_low_n = i+1;
        }
        if (input || latch || !config) fault(t);
    }
    [[gnu::always_inline]] void retry_low() {
        pins.write(false);
        ++trace.retries;
    }
    [[gnu::always_inline]] void off(int64_t now, Cause why) {
        const bool wrote = pins.write(false);
        const bool physical = pins.read();
        const bool latch = pins.latch();
        const auto t = pins.time();
        const bool active = busy();
        const bool config = pins.registers().configured();
        const bool unsafe = !wrote || physical || latch || !config || !pins.input_only();
        if (phase == Phase::on) {
            stopped = t;
            if (stopped - last_rx > max_gap) max_gap = stopped - last_rx;
            if (!Dry) cooldown = stopped + 2000000;
        }
        token = 0;
        deadline = lease = 0;
        if (active) {
            ++events;
            phase = Phase::off;
            cause = why;
        }
        // Never replace a captured stop, including on a second STOP or shutdown.
        if (!trace.samples && (active || unsafe || why != Cause::idle)) {
            trace.trigger = why;
            trace.pre_fault = why == Cause::hardware;
            if (trace.pre_fault) fault(now);
            observe(physical,latch,t,config);
        } else if (trace.samples) {
            ++trace.extra_off;
            trace.rebound |= physical && trace.first_low_n;
        } else low_seen = !physical;
        if (unsafe || why == Cause::hardware) fault(t);
        if (why == Cause::internal && phase != Phase::fault) {
            fault(t);
            cause = Cause::internal;
        }
        if (physical || latch) retry_low();
    }
    [[gnu::always_inline]] void check(int64_t now, bool tick_sample = false) {
        // Deadline path begins with W1TC. No diagnostic scan or retry before it.
        if (phase == Phase::on && (now >= deadline || now >= lease)) {
            off(now,deadline <= lease ? Cause::done : Cause::lost);
            return;
        }
        if (phase == Phase::armed && now >= deadline) {
            off(now,Cause::expired);
            return;
        }
        const auto r = pins.registers();
        const bool high = r.in & 2, latch = r.out & 2, expected = !Dry && phase == Phase::on;
        const bool bad = high != expected || latch != expected || !r.configured() || (r.in & 4);
        if (tick_sample && trace.pending()) observe(high,latch,pins.time(),r.configured());
        if (!bad) return;
        if (busy() || !trace.samples) {
            off(now,Cause::hardware);
        } else {
            trace.bad_config |= !r.configured();
            trace.rebound |= high && trace.first_low_n;
            fault(now);
            if (high || latch) retry_low();
        }
    }
#else
    [[gnu::always_inline]] void off(int64_t, Cause why) {
        const bool was_busy = busy();
        const bool wrote = pins.write(false);
        low_seen = !pins.read();
        if (phase == Phase::on) {
            stopped = pins.time();
            if (stopped - last_rx > max_gap) max_gap = stopped - last_rx;
            if (!Dry) cooldown = stopped + 2000000;
        }
        if (was_busy || (phase != Phase::fault && (!wrote || !low_seen || why == Cause::hardware || why == Cause::internal))) ++events;
        token = 0;
        deadline = lease = 0;
        if (!wrote || !low_seen || phase == Phase::fault || why == Cause::hardware || why == Cause::internal) {
            phase = Phase::fault;
            if (was_busy || cause == Cause::idle)
                cause = why == Cause::internal ? why : Cause::hardware;
        } else {
            phase = Phase::off;
            if (was_busy || cause == Cause::idle) cause = why;
        }
    }
    [[gnu::always_inline]] void check(int64_t now) {
        if (pins.read() != (!Dry && phase == Phase::on) || !pins.input_only()) {
            off(now,Cause::hardware);
        } else if (phase == Phase::armed && now >= deadline) {
            off(now,Cause::expired);
        } else if (phase == Phase::on) {
            if (now >= deadline && deadline <= lease) off(now,Cause::done);
            else if (now >= lease) off(now,Cause::lost);
        }
    }
#endif
    void link(bool connected, int64_t now) {
        check(now);
        if (!connected && busy()) off(now,Sequenced ? Cause::disconnected : Cause::lost);
    }
    bool request(Request r, uint32_t nonce, bool connected, int64_t now) {
        if (r.op == Op::beat) { ++received; ++invalid; }
        if (r.op == Op::off) {
            check(now);
            const bool mismatch = pins.read() != (!Dry && phase == Phase::on);
            off(now,mismatch ? Cause::hardware : Cause::manual);
#if CONFIG_PF_R3_DIAG
            return true; // off executed, independent of the latched fault
#else
            return phase != Phase::fault;
#endif
        }
        link(connected,now);
        if (r.op == Op::status) return true;
#if CONFIG_PF_R3_DIAG
        if (trace.pending()) return false;
#endif
        if (!connected || phase == Phase::fault) return false;
        if (Dry && r.op == Op::simulate && phase == Phase::off && r.value >= 100 &&
            r.value <= 60000 && nonce && nonce != previous) {
#if CONFIG_PF_R3_DIAG
            trace = {};
            low_seen = false;
#endif
            reset_stats();
            previous = token = nonce;
            ms = r.value;
            started = last_rx = now;
            stopped = 0;
            deadline = now + ms * 1000;
            lease = now + 130000;
            cause = Cause::idle;
            phase = Phase::on;
            return true;
        }
        if (!Dry && r.op == Op::arm && phase == Phase::off && now >= cooldown &&
            r.value >= 100 && r.value <= 2000 && nonce && nonce != previous) {
#if CONFIG_PF_R3_DIAG
            trace = {};
            low_seen = false;
#endif
            reset_stats();
            previous = token = nonce;
            ms = r.value;
            started = stopped = 0;
            high_seen = false;
            phase = Phase::armed;
            cause = Cause::idle;
            deadline = now + 15000000;
            return true;
        }
        if (!Dry && r.op == Op::confirm && phase == Phase::armed && r.value == token) {
            // Reserve two 100 Hz ticks at the absolute 2 s / 150 ms limits.
            deadline = now + (ms > 1980 ? 1980 : ms) * 1000;
            lease = now + 130000;
            phase = Phase::on;
            started = last_rx = pins.time();
            const bool wrote = pins.write(true);
            high_seen = pins.read();
            if (!wrote || !high_seen) off(now,Cause::hardware);
            return phase == Phase::on;
        }
        if (r.op == Op::beat && phase == Phase::on && r.value == token &&
            (!Sequenced || r.seq > last_seq)) {
            if (Sequenced) missing += r.seq - last_seq - 1;
            last_seq = r.seq;
            ++valid;
            --invalid;
            if (now - last_rx > max_gap) max_gap = now - last_rx;
            last_rx = now;
            lease = now + 130000;
            return true;
        }
        if (busy()) off(now,Cause::rejected);
        return false;
    }
};
}
