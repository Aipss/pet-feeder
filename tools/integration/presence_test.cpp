// Host only. The runner supplies the actual monitor and cloud snapshot functions.
#include "vision_report.hpp"
#include "protocol.hpp"
#include <cassert>
#include <cstdio>
#include <atomic>

int64_t fake_us=1000000;
using namespace petfeeder;
using namespace petfeeder::system_state;
using behavior::State;
static_assert(int(Presence::Unknown)==0 && int(Presence::Absent)==1 && int(Presence::Present)==2);

namespace petfeeder::onenet {
#include "cloud_read.inc"
}
namespace petfeeder::integration {
static unsigned skipped{},offline{};
static std::atomic<unsigned> lost{};
static long long ms(){return fake_us/1000;}
constexpr int GPIO_NUM_1=1,GPIO_NUM_2=2,MALLOC_CAP_INTERNAL=1,MALLOC_CAP_SPIRAM=2;
static int gpio_get_level(int){return 0;}
static int heap_caps_get_free_size(int){return 0;}
#define output std::printf
#include "monitor.inc"
#undef output
}

static void check(Presence expected,State behavior,bool event=true) {
    const auto s=onenet::read();
    const auto &v=s.vision.vision;
    assert(v.state==expected && v.valid==(expected!=Presence::Unknown));
    assert(v.pet_present==(expected==Presence::Present));
    auto view=vis03::behavior_view();
    assert(view.behavior_valid==(behavior!=State::Unknown));
    assert(view.eating_state==behavior);
    assert(view.pet_present==(view.behavior_valid?expected:Presence::Unknown));
    const auto report=integration::read_vision_report(s.vision);
    assert(report.raw.vision.state==expected && report.behavior_state()==behavior);
    assert(report.behavior_valid()==view.behavior_valid);
    onenet::Payload payload;
    auto times=onenet::sample_times(s,1800000000000LL+fake_us/1000,fake_us/1000);
    assert(onenet::properties(payload,123,s,&times));
    std::printf("EXPECT %d %d %d\n%s\n",int(expected),int(behavior),event,payload.text.data());
    integration::sample(false);
}

static unsigned id;
static void frame(bool hit,Presence p,State b,float grams=2,bool stable=true) {
    fake_us+=400000;
    const auto now=fake_us/1000;
    WeightState weights{};
    auto &w=weights.bowl;
    w.stable=stable;
    w.raw_valid=w.calibrated=w.weight_valid=true;
    w.calibration_revision=12;
    w.calibration=CalibrationStatus::Calibrated;
    w.error=WeightError::None;
    w.sample_time_ms=now-10;
    w.weight_g=grams;
    publish_weight(weights);
    Detection cat{PetClass::Cat,0.95,{60,170,130,230}};
    const auto roi=evaluate_roi(&cat,hit?1:0,320,240);
    assert(roi.valid && roi.pet_in_roi_raw==hit);
    publish_vision(roi,++id,now-200,now-1);
    vis03::emit(id,0,now-200,now-1,now,95000,100000);
    check(p,b);
}

int main() {
    constexpr auto U=Presence::Unknown,A=Presence::Absent,P=Presence::Present;
    constexpr auto X=State::Unknown,N=State::NotEating,E=State::Eating;
    vis03::start(77);
    check(U,X,false);
    // W1 distribution. No historical images or weights are reconstructed.
    for(int i=0;i<1866;++i) frame(false,A,N);
    for(int i=0;i<2;++i) frame(true,A,N);
    frame(true,P,N,15);
    frame(true,P,X,2,false);
    frame(true,P,E);
    for(int i=0;i<4;++i) frame(false,P,E);
    frame(false,A,N);
    for(int i=0;i<2;++i) frame(true,A,N);
    frame(true,P,E);
    fake_us+=740000; // Weight exactly 750 ms old. Vision remains valid.
    check(P,X,false);
    fake_us+=1060000; // Capture exactly 2000 ms old.
    check(U,X,false);
    assert(read_vision().vision.reason==VisionReason::Stale);
    for(int i=0;i<4;++i) frame(true,A,N);
    frame(true,P,E);
    invalidate_vision(VisionReason::CaptureError);
    vis03::emit(id,1);
    check(U,X);
    frame(false,A,N);
}
