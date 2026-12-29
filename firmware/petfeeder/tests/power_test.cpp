#include "power_control.hpp"
#include <cstdio>
#include <initializer_list>
using namespace petfeeder::bench::power;

#define CHECK(x) do { if (!(x)) { std::printf("FAIL line %d: %s\n", __LINE__, #x); return 1; } } while (0)
struct Pins {
    int64_t now{};
    bool en{}, bad_input{}, fail_high{}, fail_low{}, write_error{};
    unsigned highs{};
    // No GPIO2 output capability is available to the controller.
    bool input_only() const { return !bad_input; }
    bool read() const { return en; }
    int64_t time() const { return now; }
    bool write(bool high) {
        highs += high;
        en = high ? !fail_high : fail_low;
        return !write_error;
    }
};
struct Rig {
    Pins pins;
    Guard<Pins> g{pins};
    Rig() { g.off(0,Cause::idle); }
    bool cmd(const char *text, int64_t at, unsigned token=77, bool link=true) {
        pins.now = at;
        return g.request(parse(text),token,link,at);
    }
    void tick(int64_t at) { pins.now = at; g.check(at); }
};
int main() {
    constexpr auto arm = "servo power on 2000";
    constexpr auto go = "servo power GO 77";
    constexpr auto beat = "servo power beat 77";
    constexpr auto off = "servo power off";
    Rig a;
    CHECK(!a.pins.en && a.g.low_seen && a.g.phase==Phase::off);
    CHECK(a.cmd("servo power status",0));
    CHECK(!a.cmd(go,0) && !a.cmd(arm,1,77,false));
    for (auto bad : {"servo power on", "servo power on 99","servo power on 2001",
                     "servo power on -100","servo power on 0100","servo power on 4294967396",
                     "servo power on 500 ","servo power on 500\n","servo power GO 0",
                     "servo pwm 1400","servo arm B1 DISCONNECTED 100","servo go 77",
                     "servo arm B2 B1_OK_PIN2_CLEAR 1500 100","servo test forward 100 100"})
        CHECK(!a.cmd(bad,2) && !a.pins.highs);
    CHECK(a.cmd(arm,10) && !a.pins.en && !a.cmd("servo power GO 78",12));
    CHECK(!a.cmd(go,13) && !a.pins.highs);
    CHECK(a.cmd(arm,20,78) && !a.cmd("servo power GO 78",15000020));
    CHECK(a.g.cause==Cause::expired && !a.pins.en);
    CHECK(a.cmd(arm,15000021) && !a.cmd(arm,15000022,79));
    CHECK(!a.cmd(go,15000023) && !a.pins.highs);
    std::puts("PASS default, grammar, denied legacy paths, wrong/expired/renewed challenge");

    for (int duration : {100,500,2000}) {
        Rig b;
        char s[48];
        std::snprintf(s,sizeof s,"servo power on %d",duration);
        CHECK(b.cmd(s,0) && b.cmd(go,1000) && b.pins.en && b.g.high_seen);
        auto deadline=b.g.deadline;
        for (int64_t t=11000; b.pins.en && t<=2011000; t+=10000) {
            b.tick(t);
            if (b.pins.en && (t-1000)%40000==0) {
                CHECK(b.cmd(beat,t) && b.g.deadline==deadline);
            }
        }
        CHECK(!b.pins.en && b.g.cause==Cause::done && b.g.low_seen);
        CHECK(b.g.stopped-b.g.started==(duration==2000 ? 1980 : duration)*1000);
        CHECK(!b.cmd(go,b.g.stopped+1) && !b.cmd(arm,b.g.stopped+1999999,78));
        CHECK(b.cmd(arm,b.g.stopped+2000000,78) && !b.cmd(go,b.g.stopped+2000001));
        CHECK(b.pins.highs==1);
        std::printf("PASS duration=%d cutoff_us=%lld cooldown replay\n",duration,
                    (long long)(deadline-1000));
    }
    for (int i=0; i<10; ++i) {
        Rig b;
        CHECK(b.cmd(arm,0));
        b.pins.fail_high = i==0;
        b.pins.bad_input = i==1;
        CHECK(b.cmd(go,100)==(i>1));
        if (i==2) { b.pins.en=false; b.tick(20000); }
        if (i==3) { b.pins.fail_low=true; CHECK(!b.cmd(off,20000)); }
        if (i==4) { b.pins.bad_input=true; b.tick(20000); }
        if (i<=4) {
            CHECK(b.g.phase==Phase::fault);
            b.pins={};
            CHECK(!b.cmd(off,100000) && !b.cmd(arm,3000000,88));
        }
        if (i==5) { b.tick(130099); CHECK(b.pins.en); b.tick(130100); CHECK(b.g.cause==Cause::lost); }
        if (i==6) { b.g.link(false,500); CHECK(b.g.cause==Cause::lost); }
        if (i==7) CHECK(b.cmd(off,400,0,false));
        if (i==8) CHECK(!b.cmd(go,500));
        if (i==9) CHECK(b.cmd("servo stop",600));
        CHECK(!b.pins.en);
    }
    Rig reset;
    reset.pins.en=true;
    Guard<Pins> boot{reset.pins};
    boot.off(0,Cause::idle);
    CHECK(!reset.pins.en && !boot.busy() && !boot.token);
    std::puts("PASS GPIO1 readback, GPIO2 input interlock, fault latch, heartbeat, USB loss, off, stop, reboot");
}
