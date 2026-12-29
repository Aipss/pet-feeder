#include "device.hpp"
#include <cassert>
#include <string>
#include <iostream>
using namespace petfeeder;
using namespace vis03;
std::string rx,tx;
bool connected=false,blocked=false;
int64_t fake_us=1000000;
VisionSnapshot vision;
WeightState weight;
namespace petfeeder::system_state {
VisionSnapshot read_vision(){return vision;}
WeightState read_weight(){return weight;}
}
int main(){
    start();
    unsigned id=0;
    char line[800];
    auto run=[&](const char* label,float g,int manual,int standalone,int fault=0){
        fake_us+=450000;
        auto now=fake_us/1000;
        auto &v=vision.vision;
        v.valid=v.has_frame=fault!=4;
        v.frame_id=++id;v.state=Presence::Present;
        vision.captured_ms=now-250;vision.published_ms=now;
        auto &b=weight.bowl;
        b.calibrated=b.weight_valid=true;b.stable=fault!=1;b.raw_valid=fault!=2;
        b.calibration_revision=fault==3?13:12;
        b.calibration=CalibrationStatus::Calibrated;b.error=WeightError::None;
        b.raw_adc=fault==5?8388607:420123;b.sample_time_ms=now-5;b.weight_g=g;
        weight.hopper=b;weight.hopper.calibration_revision=fault==6?0:7;
        emit(id,fault==4,now-250,now-1,now);
        auto r=vis03::read();
        assert(behavior_view().eating_state==r.rule_a_state);
#ifdef VIS04_STANDALONE
        (void)manual;
        assert(int(r.rule_a_state)==standalone);
#else
        (void)standalone;
        assert(int(r.rule_a_state)==manual);
#endif
        std::cout<<label<<","<<int(r.rule_a_state)<<","<<int(r.rule_a_reason)<<"\n";
        service(line,sizeof line);
    };
    auto confirm=[&](){
        rx="VIS03 EMPTY 101 102 "+std::to_string(id)+"\n";
        service(line,sizeof line);
    };
    std::cout<<"scenario,state,reason\n";
    run("no_usb_10",10,0,1);run("no_usb_20",20,0,1);run("empty",0,0,2);
    connected=true;run("connected_empty",0,0,2);confirm();run("confirmed",0,2,2);
    run("unstable",1,0,0,1);run("refill",20,1,1);run("camera_failure",1,0,0,4);
    run("camera_recovered",1,2,2);fake_us+=1600000000;
    run("after_25min",0,0,2);confirm();run("renewed",0,2,2);
    connected=false;run("disconnect",1,0,2);connected=true;run("reconnect",1,0,2);
    confirm();run("negative",-0.03,0,0);run("drift_recovered",1,0,2);
    confirm();run("removed",-185,0,0);run("restored",0,0,2);
    confirm();run("revision",0,0,0,3);run("revision_restored",0,0,2);
    confirm();run("raw_bad",0,0,0,2);run("raw_restored",0,0,2);
    run("saturated",0,0,0,5);run("hopper_unavailable",1,0,2,6);
    fake_us+=750000;
    assert(!vis03::read().rule_a_valid);
}
