#include "device.hpp"
#include <cassert>
#include <string>
#include <iostream>
using namespace petfeeder;
using namespace vis03;
std::string rx,tx;
bool connected=true,blocked=false;
int64_t fake_us=1000000;
VisionSnapshot vision;
WeightState weight;
namespace petfeeder::system_state {
VisionSnapshot read_vision(){return vision;}
WeightState read_weight(){return weight;}
}
int main(){
    char msg[800];
    vis03::start();
    auto make=[](unsigned id){
        fake_us+=450000;
        vision.vision.valid=vision.vision.has_frame=true;
        vision.vision.frame_id=id;
        vision.vision.state=Presence::Present;
        vision.captured_ms=fake_us/1000-240;
        vision.published_ms=fake_us/1000;
        auto &b=weight.bowl;
        b.calibrated=b.weight_valid=b.raw_valid=b.stable=true;
        b.calibration_revision=12;b.calibration=CalibrationStatus::Calibrated;b.error=WeightError::None;
        b.sample_time_ms=fake_us/1000-10;b.weight_g=1;
        weight.hopper=b;weight.hopper.calibration_revision=7;
        emit(id,0,vision.captured_ms,vision.published_ms-1,vision.published_ms,120000,119000);
    };
    make(1);
    assert(!vis03::read().rule_a_valid);
    rx="VIS03 EMPTY 101 999 1\n";
    assert(service(msg,sizeof msg));
    make(2);
    assert(!vis03::read().rule_a_valid);
    rx="VIS03 EMPTY 101 102 2\n";
    assert(service(msg,sizeof msg));
    make(3);
    assert(vis03::read().rule_a_state==State::Eating);
    const auto ts=vis03::read().timestamp;
    assert(vis03::read().timestamp==ts);
    emit(3,0,vision.captured_ms);
    assert(service(msg,sizeof msg));
    assert(!service(msg,sizeof msg));
    fake_us+=740000;
    assert(!vis03::read().rule_a_valid);
    make(4);
    weight.bowl.raw_valid=false;
    assert(!vis03::read().rule_a_valid);
    service(msg,sizeof msg);
    make(5);assert(!vis03::read().rule_a_valid);
    rx="VIS03 EMPTY 101 102 5\n";
    service(msg,sizeof msg);
    make(6);assert(vis03::read().rule_a_valid);
    connected=false;
    assert(!vis03::read().rule_a_valid);
    service(msg,sizeof msg);
    connected=true;
    make(7);assert(!vis03::read().rule_a_valid);
    blocked=true;service(msg,sizeof msg);blocked=false;
    make(8);service(msg,sizeof msg);
    assert(tx.find(" 2 ")!=std::string::npos);
    vision.vision.valid=false;
    emit(8,1);
    assert(!vis03::read().rule_a_valid);
    assert(service(msg,sizeof msg));
    std::cout<<"# SYNTHETIC fake device"<<tx;
}
