#include "behavior.hpp"
#include <cmath>
#include <cstdlib>
#include <iostream>
#include <iomanip>

using namespace petfeeder;
using namespace petfeeder::behavior;
using namespace petfeeder::system_state;
namespace {
constexpr auto E = State::Eating, N = State::NotEating, U = State::Unknown;
const char *name(State s) { return s == E ? "EATING" : s == N ? "NOT_EATING" : "UNKNOWN"; }
struct Scene {
    VisionSnapshot v{};
    WeightChannelState b{};
    Tracker tracker{};
    Input i{v, b, 3000, 1, 1, true, false};
    Scene() {
        v.captured_ms = b.sample_time_ms = i.now_ms;
        v.vision.state = Presence::Present;
        v.vision.valid = v.vision.has_frame = true;
        b.raw_valid = b.weight_valid = b.stable = b.calibrated = true;
        b.calibration = CalibrationStatus::Calibrated;
        b.error = WeightError::None;
        b.weight_g = 0;
    }
    Result step(float g, int dt = 500) {
        i.now_ms += dt;
        v.captured_ms = b.sample_time_ms = i.now_ms;
        ++v.vision.frame_id;
        b.weight_g = g;
        return tracker.update(i);
    }
};

void check(const char *id, Result r, State a, State b, Reason reason = Reason::Valid) {
    const bool ok = r.rule_a_state == a && r.rule_b_state == b && r.rule_a_reason == reason &&
        r.rule_a_valid == (a != U) && (!r.rule_a_valid || r.bowl_low == (r.bowl_weight_g < 5));
    std::cout << std::setprecision(9) << id << ",SYNTHETIC_SCENARIO," << r.timestamp << ',' << int(r.pet_in_roi)
              << ',' << r.bowl_weight_g << ',' << name(a) << ',' << name(r.rule_a_state)
              << ',' << name(b) << ',' << name(r.rule_b_state) << ',' << int(r.rule_a_reason)
              << ',' << int(r.rule_b_reason) << ',' << (ok ? "PASS" : "FAIL") << '\n';
    if (!ok) std::exit(1);
}
}

int main() {
    std::cout << "case,source,ms,presence,bowl_g,expected_a,actual_a,expected_b,actual_b,reason_a,reason_b,result\n";
    Scene s;
    s.v.vision.state = Presence::Absent;
    check("A01",s.step(0),N,N);
    s.v.vision.state = Presence::Present;
    check("A02",s.step(0),E,U);
    check("A03",s.step(1),E,U);
    check("A04",s.step(4.99f),E,U);
    check("A05",s.step(5),N,U);
    check("A06",s.step(5.01f),N,U);
    check("A07",s.step(20),N,U);
    s.v.vision.state = Presence::Absent;
    check("A08",s.step(1),N,N);
    auto bad=[](const char *id, Reason why, auto change) {
        Scene x;
        change(x);
        check(id,x.tracker.update(x.i),U,U,why);
    };
    bad("A09",Reason::Vision,[](Scene &x){x.v.vision.state=Presence::Unknown;});
    bad("A10",Reason::VisionStale,[](Scene &x){x.v.captured_ms-=2000;});
    bad("A11",Reason::WeightStale,[](Scene &x){x.b.sample_time_ms-=750;});
    bad("A12",Reason::Calibration,[](Scene &x){x.b.calibrated=false;});
    bad("A13",Reason::Unstable,[](Scene &x){x.b.stable=false;});
    bad("A14",Reason::Range,[](Scene &x){x.b.weight_g=-0.01f;});
    bad("A15",Reason::NonFinite,[](Scene &x){x.b.weight_g=NAN;});
    bad("A16",Reason::NonFinite,[](Scene &x){x.b.weight_g=INFINITY;});
    Scene d;
    d.step(3);
    check("A17",d.tracker.update(d.i),E,U);
    ++d.v.captured_ms;
    ++d.i.now_ms;
    check("A17b",d.tracker.update(d.i),U,U,Reason::Sequence);
    check("A18",d.step(1,-100),U,U,Reason::Time);
    bad("A19",Reason::Session,[](Scene &x){x.i.bowl_session=2;});
    bad("A20",Reason::Skew,[](Scene &x){x.v.captured_ms-=751;});
    Scene z;
    for (int j=0;j<4;++j) check("A21",z.step(j%2?5.01f:4.99f),j%2?N:E,U);
    check("A22a",z.step(0),E,U);
    check("A22",z.step(20),N,U);
    auto slope=[](const char *id,float start,float end,State a,State b) {
        Scene x;
        for (int j=0;j<6;++j) x.step(start+(end-start)*j/6);
        check(id,x.step(end),a,b);
    };
    slope("A23",20,10,N,E);
    slope("A24",8,3,E,E);
    slope("A25",0,0,E,N);
    slope("A25b",10,10,N,N);
    Scene h;
    h.step(20);
    h.i.net_confirmed=false;
    check("A26",h.step(0),U,U,Reason::Tare);
    h.i.net_confirmed=true;
    h.step(10);
    check("A27a",h.step(30),N,U);
    check("A27",h.step(10),N,U);
    h.i.disturbed=true;
    check("A28",h.step(2),E,U);
    h.i.disturbed=false;
    check("A28b",h.step(2),E,U);
    bad("A29",Reason::Vision,[](Scene &x){x.v.vision.valid=false;});
    bad("A30",Reason::Weight,[](Scene &x){x.b.weight_valid=false;});
    bad("raw",Reason::Raw,[](Scene &x){x.b.raw_valid=false;});
    bad("future",Reason::Time,[](Scene &x){++x.b.sample_time_ms;});
    bad("tare",Reason::Tare,[](Scene &x){x.i.net_confirmed=false;});
    bad("tare_only",Reason::Calibration,[](Scene &x){x.b.calibration=CalibrationStatus::TareOnly;});
    slope("B_boundary",10,8,N,E);
    slope("B_noise",10,8.1f,N,N);
    Scene y;
    y.i.now_ms=4294965000LL;
    y.v.vision.frame_id=0xfffffffd;
    for(int j=0;j<6;++j)y.step(10);
    check("wrap",y.step(8),N,E);
    ++y.b.calibration_revision;
    check("revision",y.step(8),N,U);
    check("gap",y.step(5,3000),N,U);

    Scene c;
    c.step(10);
    ++c.i.bowl_session;
    ++c.i.vision_session;
    check("boot_change",c.step(0),U,U,Reason::Session);
    Scene same;
    same.step(1);
    same.i.now_ms += 2000;
    same.b.sample_time_ms = same.i.now_ms;
    check("repeat_expired",same.tracker.update(same.i),U,U,Reason::VisionStale);
    Scene invalid;
    for(int j=0;j<6;++j) invalid.step(10);
    invalid.b.stable = false;
    check("unstable_reset",invalid.step(8),U,U,Reason::Unstable);
    invalid.b.stable = true;
    check("no_bridge",invalid.step(8),N,U);
    Scene pressure;
    for(int j=0;j<6;++j) pressure.step(10);
    check("pressure",pressure.step(11),N,U);
    check("release",pressure.step(10),N,U);
    Scene removal;
    for(int j=0;j<6;++j) removal.step(20);
    check("unflagged_step",removal.step(0),E,U);
    Scene paused;
    for(int j=0;j<6;++j) paused.step(10);
    paused.i.disturbed = true;
    check("dispense_reset",paused.step(8),N,U);
    paused.i.disturbed = false;
    check("recovery",paused.step(8),N,U);
    Scene threshold;
    check("below_float",threshold.step(std::nextafter(5.0f,0.0f)),E,U);
    check("above_float",threshold.step(std::nextafter(5.0f,6.0f)),N,U);
}
