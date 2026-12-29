// Pre-screened D1 inputs only. No device outputs or artificial ground truth.
#include "behavior.hpp"
#include <iostream>
using namespace petfeeder;
using namespace system_state;
int main(){
    int reset,ok,p;
    uint32_t frame;
    int64_t now,t,s;
    float g;
    behavior::Tracker tracker;
    while(std::cin>>reset>>ok>>p>>frame>>now>>t>>s>>g){
        if(reset)tracker={};
        if(!ok){std::cout<<"0 0\n";continue;}
        VisionSnapshot v{};
        v.captured_ms=t;
        v.vision.frame_id=frame;v.vision.valid=v.vision.has_frame=true;
        v.vision.state=Presence(p);
        WeightChannelState b{};
        b.weight_g=g;b.sample_time_ms=s;b.calibration_revision=12;
        b.raw_valid=b.stable=b.weight_valid=b.calibrated=true;
        b.calibration=CalibrationStatus::Calibrated;b.error=WeightError::None;
        auto r=tracker.update({v,b,now,1,1,bool(ok),false});
        std::cout<<int(r.rule_a_state)<<" "<<int(r.rule_b_state)<<"\n";
    }
    return std::cin.eof()?0:1;
}
