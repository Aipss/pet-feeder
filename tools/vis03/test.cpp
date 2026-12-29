#include "runtime.hpp"
#include <cassert>
#include <iostream>
using namespace petfeeder;
using namespace vis03;

WeightChannelState scale(int64_t t,float g,unsigned rev) {
    WeightChannelState b;
    b.weight_g=g;b.raw_valid=b.weight_valid=b.stable=b.calibrated=true;
    b.calibration=CalibrationStatus::Calibrated;b.error=WeightError::None;
    b.calibration_revision=rev;b.sample_time_ms=t;
    return b;
}
int main() {
    Observer obs;
    Consent permit;
    Buffer queue;
    char line[640];
    VisionStateTracker state;
    Event e;
    unsigned checks=0;
    std::cout<<"# SYNTHETIC VIS03 fixture\n";
    for(unsigned j=1;j<=36;j++) {
        int64_t t=j*460;
        e={};
        e.boot=101;e.session=201;e.seq=e.frame=j;
        e.captured=t;e.roi=e.inferred=t+250;e.published=t+251;
        e.cat=123000;e.dog=122000;
        e.hopper=scale(t+146,110,7);
        e.bowl=scale(t+150,j<=4?1.f:(j<=13?10.f:std::max(0.f,10.f-0.55f*(j-13))),12);
        if(j==29)e.bowl.stable=false;
        if(j==31)e.bowl.raw_valid=false;
        if(j==32)e.bowl.calibration_revision=11;
        const bool hit=j>=3;
        e.vision=state.update({true,hit,hit},j,t,t+251);
        if(j==2) {
            Event bad=e;bad.bowl.calibration_revision=11;
            assert(!permit.confirm(bad,t+251));assert(permit.confirm(e,t+251));
        }
        if(j==33||j==34||j==35) {
            e.failure=j-32;e.vision=state.invalidate(VisionReason(int(VisionReason::CaptureError)+j-33));
            e.roi=e.inferred=e.cat=e.dog=-1;
            if(j==33)e.captured=-1;
        }
        WeightState w{e.bowl,e.hopper};
        permit.check(w,t+252,true);
        e.confirmed_at=permit.since;
        assert(obs.update(e,t+252));
        e.completed=t+253;e.fusion=12;
        if(!e.failure)assert(!obs.update(e,t+253));
        if(j==1)assert(!e.result.rule_a_valid);
        if(j==5)assert(e.vision.state==Presence::Present);
        if(j==21)assert(e.result.rule_b_state==State::Eating);
        if(j==26) {
            assert(e.result.rule_a_state==State::Eating);
            assert(inspect(e,w,t+253,permit.since).rule_a_valid);
            assert(inspect(e,w,t+900,permit.since).rule_a_reason==Reason::WeightStale);
            assert(inspect(e,w,t+2000,permit.since).rule_a_reason==Reason::VisionStale);
            assert(!inspect(e,w,t+253,-1).rule_a_valid);
            w.bowl.weight_valid=false;
            assert(!inspect(e,w,t+253,permit.since).rule_a_valid);
        }
        if(j==29||j>=31)assert(!e.result.rule_a_valid);
        queue.push(e);
        assert(encode(line,sizeof line,e,0)>0);
        std::cout<<line;
        ++checks;
    }
    assert(queue.dropped==32 && queue.last.seq==36);
    for(unsigned j=1;j<=4;++j)assert(queue.pop(e) && e.seq==j);
    assert(!queue.pop(e));assert(!encode(line,12,e,0));
    Consent timeout{100};assert(timeout.active(1500099)&&!timeout.active(1500100));
    timeout.check({scale(100,1,12),scale(100,10,7)},101,false);assert(timeout.since==-1);
    std::cerr<<"PASS synthetic "<<checks<<" frames, expiry/revocation, duplicate, invalid, overflow, failures. Event="
             <<sizeof(Event)<<" Buffer="<<sizeof(Buffer)<<"\n";
}
