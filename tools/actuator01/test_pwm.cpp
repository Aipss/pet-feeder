#include "pwm.hpp"
#include <cassert>
#include <cstdlib>
#include <cstdio>
using namespace petfeeder::bench;
namespace m=motion;
struct IO {
    bool on{},active{},bad{};
    bool init() { return !bad; }
    bool expected(bool b) { return on==b; }
    bool enable() { on=true; return true; }
    bool prepared(unsigned us) { return m::range(us) && !on; }
    bool start() { active=true; return on; }
    bool cut() { on=false; return !bad; }
    bool silence() { active=false; return true; }
};
int main(){
    assert(duty(1500)==1229 && duty(1300)==1065 && duty(1700)==1393);
    for (unsigned us=1300;us<=1700;us++)
        assert(std::abs(int(duty(us)*20000)-int(us*16384))<=10000);
    for (int i=0;i<10;i++) {
        IO io;
        m::Servo<IO> s(io);
        assert(s.servo_init_safe() && !io.on && !io.active);
        m::Permit p{};
        assert(!s.servo_set_pulse_us(p,1500,200,1,0));
        p.b1=p.disconnected_waveform=true;
        assert(p.allows(1500,100));
        p.unloaded=true;
        assert(!p.allows(1500,100));
        p.disconnected_waveform=false;
        p.waveform=true;
        assert(!s.servo_set_pulse_us(p,1500,200,1,0));
        p.calibration_session=true;
        assert(p.allows(1480,60) && p.allows(1520,300) && !p.allows(1521,200));
        p.calibrated=true;
        assert(!p.allows(1299,60) && !p.allows(1701,60) && !p.allows(1500,301) &&
               !p.allows(1500,40) && !p.allows(1500,99));
        assert(!s.servo_set_pulse_us(p,1500,200,0,0));
        assert(s.servo_set_pulse_us(p,i%2?1400:1600,200,7,0));
        if (!i) s.tick(15000000);
        else if (i==1) assert(!s.go(8,1));
        else {
            assert(s.go(7,10) && io.on && !io.active);
            if (i==2) s.tick(71010);
            else {
                assert(s.beat(7,1,40010));
                s.poll(60010,true);
                assert(io.active);
                if (i==3) s.tick(170010);
                if (i==4) s.poll(70010,false);
                if (i==5) s.servo_stop(70010);
                if (i==6) assert(!s.beat(7,1,70010));
                if (i==7) { io.bad=true; s.servo_stop(70010); }
                if (i==8) { io.on=false; s.tick(70010); }
                if (i==9) { assert(s.beat(7,2,150010)); s.tick(260010); }
            }
        }
        auto a=s.servo_get_status();
        assert(!io.on && !io.active && !s.live() && !a.token);
        assert((a.state==m::State::fault)==(i!=5 && i!=9));
        if (i==9) assert(a.end==m::End::done);
        s.servo_stop(16000000);
        assert(a.state==s.servo_get_status().state && !s.servo_set_pulse_us(p,1400,60,8,17000000));
    }
    puts("PASS duty 401 inputs, bounds, locked/uncommissioned, both sides, 10 stop/lease/fault paths");
}
