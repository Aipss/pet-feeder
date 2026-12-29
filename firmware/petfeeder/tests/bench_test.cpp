#include "bench_control.hpp"
#include <cstdio>
#include <string>
using namespace petfeeder::bench;

#define CHECK(x) do { if (!(x)) { std::printf("line %d: %s\n", __LINE__, #x); return 1; } } while (0)
struct Fake {
    bool en{}, fail_start{}, fail_pwm{}, fail_stop{}, fail_off{};
    std::string trace;
    bool high() const { return en; }
    bool power(bool on) {
        trace += on ? '+' : '-';
        if (on ? fail_start : fail_off) return false;
        en = on;
        return true;
    }
    bool output() { trace += 'P'; return !fail_pwm; }
    bool silence() { trace += 'S'; return !fail_stop; }
};
int main() {
    for (unsigned us = 1300; us <= 1700; ++us) {
        const int err = int(duty(us)*20000) - int(us*16384);
        CHECK(err >= -10000 && err <= 10000);
    }
    CHECK(duty(1500) == 1229 && duty(1300) == 1065 && duty(1700) == 1393);
    auto power = parse("servo arm B1 DISCONNECTED 2000");
    auto wave = parse("servo arm B2 B1_OK_PIN2_CLEAR 1300 500");
    auto neutral = parse("servo arm B3 B2_OK_UNLOADED 1497 350");
    CHECK(power.valid() && wave.valid() && neutral.valid());
    CHECK(parse("servo arm B4 B3_OK_FORWARD 1700 300").stage == Stage::forward);
    CHECK(parse("servo arm B4 B3_OK_REVERSE 1300 60").stage == Stage::reverse);
    for (auto s : {"servo power on", "servo arm B1 300", "servo arm B1 DISCONNECTED 2001",
        "servo arm B1 DISCONNECTED 4294967356", "servo arm B1 DISCONNECTED -80",
        "servo arm B1 DISCONNECTED 59", "servo arm B2 B1_OK_PIN2_CLEAR 1299 100",
        "servo arm B2 B1_OK_PIN2_CLEAR 1701 100", "servo arm B3 B2_OK_UNLOADED 1400 351",
        "servo arm B4 B3_OK_FORWARD 1400 301", "servo arm B4 B3_OK_REVERSE 1400 100 x",
        "servo arm B3 B2_OK_UNLOADED 1497", "servo arm B3 B2_OK_UNLOADED 0 100"})
        CHECK(!parse(s).valid());

    Fake hw;
    Control<Fake> c{hw};
    CHECK(!c.go(7,0) && !hw.en);
    CHECK(!c.arm({},7,0) && !c.arm(power,0,0));
    CHECK(c.arm(power,7,0) && !c.go(6,1) && !c.go(7,2));
    CHECK(c.arm(power,7,3));
    c.check(15000003);
    CHECK(c.reason == Reason::expired && !hw.en);
    CHECK(c.arm(power,8,16000000) && c.go(8,16000000));
    c.poll(16100000);
    CHECK(hw.en && hw.trace.find('P') == std::string::npos);
    c.check(16150000);
    CHECK(!hw.en && c.reason == Reason::lost && !c.beat(8,16150001));
    CHECK(!c.arm(power,7,17000000));
    hw.trace.clear();
    CHECK(c.arm(neutral,9,19000000) && c.go(9,19000000));
    c.poll(19060000);
    CHECK(hw.trace == "+" && c.beat(9,19060000));
    c.poll(19060000);
    CHECK(hw.trace == "+P");
    for (auto t : {19160000,19260000,19360000}) CHECK(c.beat(9,t));
    c.check(19410000);
    CHECK(hw.trace == "+PS-" && !hw.en && c.reason == Reason::done);
    CHECK(!c.go(9,19410001));
    Fake stalled;
    Control<Fake> watchdog{stalled};
    CHECK(watchdog.arm(wave,1,0) && watchdog.go(1,0));
    CHECK(watchdog.beat(1,40000));
    watchdog.poll(100000);
    CHECK(watchdog.state==State::fault && stalled.trace=="+S-");
    Fake stray;
    Control<Fake> unchecked{stray};
    CHECK(unchecked.arm(power,2,0));
    stray.en=true;
    unchecked.check(1000);
    CHECK(unchecked.state==State::fault && !stray.en);
    for (int i=0; i<8; ++i) {
        Fake io;
        Control<Fake> b{io};
        io.fail_start = i==0;
        io.fail_pwm = i==1;
        io.fail_stop = i==2;
        io.fail_off = i==3;
        CHECK(b.arm(wave,7,0));
        CHECK(b.go(7,0) == (i!=0));
        if (i!=0) {
            CHECK(b.beat(7,40000));
            b.poll(60000);
            if (i==4) b.check(190000);
            else if (i==5) CHECK(!b.beat(8,70000));
            else if (i==6) { io.en=false; b.check(70000); }
            else b.stop(70000,Reason::stopped);
        }
        CHECK(io.trace.substr(io.trace.size()-2) == "S-");
        CHECK(!io.en || i==3);
        if (i==4) CHECK(b.reason==Reason::lost);
        if (i==5) CHECK(b.reason==Reason::invalid);
        if (i==7) CHECK(b.reason==Reason::stopped);
        if (i<4 || i==6) {
            CHECK(b.state==State::fault);
            b.stop(3000000,Reason::stopped);
            CHECK(!b.arm(wave,8,4000000));
        }
    }
}
