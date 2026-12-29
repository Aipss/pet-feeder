#pragma once
#include <cstdint>
#include <cstring>

namespace petfeeder::bench {
enum class Stage { none, power, waveform, neutral, forward, reverse };
struct Trial {
    Stage stage{};
    unsigned us{}, ms{};
    bool valid() const {
        if (ms < 60) return false;
        if (stage == Stage::power) return !us && ms <= 2000;
        if (us < 1300 || us > 1700) return false;
        if (stage == Stage::waveform) return ms <= 500;
        if (stage == Stage::neutral) return ms <= 350;
        return (stage == Stage::forward || stage == Stage::reverse) && ms <= 300;
    }
};
constexpr unsigned duty(unsigned us) { return (us * 16384U + 10000U) / 20000U; }

inline bool number(const char *&s, unsigned &n) {
    n = 0;
    if (*s < '1' || *s > '9') return false;
    while (*s >= '0' && *s <= '9') {
        const unsigned d = *s++ - '0';
        if (n > (UINT32_MAX - d) / 10) return false;
        n = n * 10 + d;
    }
    return true;
}
inline Trial parse(const char *s) {
    struct Prefix { const char *text; Stage stage; };
    constexpr Prefix options[] = {
        {"servo arm B1 DISCONNECTED ", Stage::power},
        {"servo arm B2 B1_OK_PIN2_CLEAR ", Stage::waveform},
        {"servo arm B3 B2_OK_UNLOADED ", Stage::neutral},
        {"servo arm B4 B3_OK_FORWARD ", Stage::forward},
        {"servo arm B4 B3_OK_REVERSE ", Stage::reverse},
    };
    for (auto p : options) {
        const auto len = std::strlen(p.text);
        if (std::strncmp(s, p.text, len)) continue;
        s += len;
        Trial t{p.stage};
        if (t.stage != Stage::power && (!number(s,t.us) || *s++ != ' ')) return {};
        if (number(s,t.ms) && !*s && t.valid()) return t;
        return {};
    }
    return {};
}

enum class State { off, armed, settling, running, fault };
enum class Reason { idle, done, stopped, lost, expired, invalid, hardware };
template<class IO>
struct Control {
    IO &io;
    State state = State::off;
    Reason reason = Reason::idle;
    Trial trial{};
    unsigned token = 0;
    bool heartbeat = false;
    int64_t deadline = 0, lease = 0, ready = 0, cooldown = 0;

    [[gnu::always_inline]] bool live() const {
        return state == State::settling || state == State::running;
    }
    // Called under the same critical section in the USB task and the tick ISR.
    [[gnu::always_inline]] void stop(int64_t now, Reason why) {
        const bool quiet = io.silence();
        const bool low = io.power(false);
        if (live()) cooldown = now + 2000000;
        token = 0;
        if (!quiet || !low || state == State::fault || why == Reason::hardware) {
            state = State::fault;
            reason = Reason::hardware;
        } else {
            state = State::off;
            reason = why;
        }
    }
    [[gnu::always_inline]] void check(int64_t now) {
        if (state == State::armed && now >= deadline) stop(now, Reason::expired);
        if (!live()) {
            if ((state == State::armed || state == State::fault) && io.high())
                stop(now, Reason::hardware);
            return;
        }
        if (!io.high()) stop(now, Reason::hardware);
        else if (now >= lease) stop(now, Reason::lost);
        else if (now >= deadline)
            stop(now, state == State::settling ? Reason::hardware : Reason::done);
    }
    bool arm(Trial t, unsigned nonce, int64_t now) {
        if (!t.valid() || !nonce || state != State::off || now < cooldown) return false;
        trial = t;
        token = nonce;
        deadline = now + 15000000;
        state = State::armed;
        reason = Reason::idle;
        return true;
    }
    bool go(unsigned key, int64_t now) {
        check(now);
        if (state != State::armed || token != key) {
            stop(now, Reason::invalid);
            return false;
        }
        heartbeat = false;
        ready = now + (trial.us ? 60000 : 0);
        deadline = ready + trial.ms * 1000;
        lease = now + 150000;
        state = trial.us ? State::settling : State::running;
        if (io.high() || !io.power(true)) stop(now, Reason::hardware);
        return live();
    }
    bool beat(unsigned key, int64_t now) {
        check(now);
        if (!live() || key != token) {
            if (live() || state == State::armed) stop(now, Reason::invalid);
            return false;
        }
        heartbeat = true;
        lease = now + 150000;
        return true;
    }
    void poll(int64_t now) {
        check(now);
        if (state == State::settling && now >= ready && heartbeat) {
            if (now - ready > 30000 || !io.output()) stop(now, Reason::hardware);
            else state = State::running;
        }
    }
};
}
