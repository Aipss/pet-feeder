#pragma once
#include "bench_control.hpp"

namespace petfeeder::bench::motion {
constexpr bool range(unsigned us) { return us>=1300 && us<=1700; }
struct Permit {
    bool b1{}, waveform{}, unloaded{}, calibration_session{}, calibrated{};
    unsigned neutral{1500};
    bool disconnected_waveform{};
    bool allows(unsigned us, unsigned ms) const {
        if (!b1 || !range(neutral) || !range(us) ||
            ms<60 || ms>300 || ms%20) return false;
        if (disconnected_waveform) return !unloaded && !calibrated && !calibration_session;
        if (!waveform || !unloaded) return false;
        return calibrated || (calibration_session && us+20>=neutral && us<=neutral+20);
    }
};
enum class State { off, armed, settling, running, fault };
enum class End { idle, done, stop, expired, disconnected, invalid, timeout, hardware };
struct Status {
    State state{};
    End end{};
    unsigned token{}, pulse_us{}, duration_ms{}, seq{};
    int64_t until{}, lease{}, ready{}, first{}, last{};
    bool used{};
};

// Single owner under CPU0 lock. Configure LEDC separately before arming, with
// EN low. No driver setup, formatting or allocation on the safety tick.
template<class IO>
class Servo {
    IO &io;
    Status s{};
public:
    explicit Servo(IO &pins):io(pins){}
    Status servo_get_status() const { return s; }
    bool servo_init_safe() {
        if (s.used || s.state!=State::off) return false;
        if (!io.init()) servo_shutdown(0,End::hardware);
        return s.state==State::off;
    }
    bool servo_set_pulse_us(const Permit &p, unsigned us, unsigned ms, unsigned nonce, int64_t now) {
        if (s.state!=State::off || s.used || !nonce || !p.allows(us,ms) || !io.prepared(us))
            return false;
        s.used=true;
        s.state=State::armed;
        s.pulse_us=us;
        s.duration_ms=ms;
        s.token=nonce;
        s.until=now+15000000;
        return true;
    }
    [[gnu::always_inline]] bool live() const {
        return s.state==State::settling || s.state==State::running;
    }
    [[gnu::always_inline]] void servo_shutdown(int64_t now, End end) {
        const bool low=io.cut(); // W1TC, IN, OUT, immediate safety rewrite
        const bool quiet=io.silence();
        if (s.state==State::fault) return;
        s.last=now;
        s.token=0;
        const bool fault=!low || !quiet || (end!=End::done && end!=End::stop);
        s.state=fault ? State::fault : State::off;
        s.end=low && quiet ? end : End::hardware;
    }
    void servo_stop(int64_t now) { servo_shutdown(now,End::stop); }
    [[gnu::always_inline]] void tick(int64_t now) {
        if (live() && (now>=s.until || now>=s.lease)) {
            servo_shutdown(now,s.lease<s.until ? End::timeout :
                           s.state==State::running ? End::done : End::timeout);
        } else if (s.state==State::armed && now>=s.until) servo_shutdown(now,End::expired);
        else if (!io.expected(live())) servo_shutdown(now,End::hardware);
    }
    void poll(int64_t now,bool link) {
        tick(now);
        if (!link && (live() || s.state==State::armed)) servo_shutdown(now,End::disconnected);
        if (s.state==State::settling && s.seq && now>=s.ready) {
            if (now-s.ready>10000 || !io.start()) servo_shutdown(now,End::hardware);
            else {
                s.first=now;
                s.state=State::running;
                s.until=now+s.duration_ms*1000;
            }
        }
    }
    bool go(unsigned nonce,int64_t now) {
        tick(now);
        if (s.state!=State::armed || nonce!=s.token) {
            servo_shutdown(now,End::invalid);
            return false;
        }
        s.ready=now+60000;
        s.until=s.ready+11000;
        s.lease=now+130000;
        s.state=State::settling;
        if (!io.enable()) servo_shutdown(now,End::hardware);
        return live();
    }
    bool beat(unsigned nonce,unsigned seq,int64_t now) {
        tick(now);
        if (!live() || nonce!=s.token || seq<=s.seq) {
            servo_shutdown(now,End::invalid);
            return false;
        }
        s.seq=seq;
        s.lease=now+130000;
        return true;
    }
};
}
