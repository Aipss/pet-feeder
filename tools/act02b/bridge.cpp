// Host-only simulation port for the production feeding arbiter. No board transport.
#ifdef ESP_PLATFORM
#error Simulation only
#endif
#include "controller.hpp"
#include <iostream>
#include <cassert>
using namespace petfeeder;
using namespace petfeeder::feeding;
struct Memory final:Store {
    Ledger data{};
    LedgerStatus load(Ledger&)override{return LedgerStatus::Missing;}
    bool save(const Ledger&v)override{data=v;return valid_ledger(v);}
};
struct Port final:Dispense {
    dispense::Request job{};
    bool closed=false, cancelled=false;
    dispense::Submission submit(dispense::Request r,uint64_t id)override{
        if(!closed || job.request_id) return dispense::Submission::FaultLocked;
        job=r;
        std::cout<<id<<" "<<r.request_id<<" "<<r.target_g<<std::endl;
        return dispense::Submission::Queued;
    }
    void cancel(uint32_t)override{cancelled=true;}
};
int main(){
    Memory store;Port port;Controller c(true,defaults,store,port);
    Inputs i{};
    int src;
    if(!(std::cin>>src>>i.weight.hopper.weight_g>>i.weight.bowl.weight_g>>port.closed) || src<0 || src>3)return 2;
    auto update=[&](int t){
        i.time={t,1798329600+t/1000,true};
        i.vision.captured_ms=i.gate.last_update_ms=t;
        for(auto *w:{&i.weight.bowl,&i.weight.hopper}){
            w->sample_time_ms=t; w->raw_valid=w->weight_valid=w->calibrated=w->stable=true;
            w->calibration=system_state::CalibrationStatus::Calibrated;
        }
    };
    // Only simulated gate and trusted clock. Unknown or estimated cannot start a job.
    i.gate.enabled=i.gate.configured=i.gate.armed=i.gate.motion_estimated_complete=i.gate.pwm_output_known=true;
    i.gate.commanded_position=servo::GatePosition::Closed;i.gate.status=servo::Status::Idle;
    i.dispense.enabled=true;i.vision.vision.valid=true;i.vision.vision.state=Presence::Absent;
    update(0);c.start();c.confirm_hardware(true);
    assert(c.commission(i,0,0));c.tick(i);
    i.vision.vision.exit_epoch=1;update(10);c.tick(i);
    update(20);
    Request req{42,Source(src),20,20,1};
    if(!src){c.set_auto(true);i.vision.vision.state=Presence::Present;c.tick(i);}
    else c.tick(i,&req);
    if(!port.job.request_id){std::cout<<"BLOCKED"<<std::endl;return 0;}
    auto &d=i.dispense;
    int ms,ok,sensor;
    if(!(std::cin>>ms>>ok>>sensor>>d.bowl_delta_g>>d.hopper_delta_g))return 3;
    update(ms+1);
    d.request_id=port.job.request_id;d.updated_ms=ms;d.phase=dispense::Phase::Finished;
    d.opening_possible=true;d.physical_position_verified=false;
    d.estimated_closed=sensor;d.final_measurement_valid=ok&&sensor;
    d.recovery_required=!ok||!sensor;
    d.outcome=d.final_measurement_valid?dispense::Outcome::Success:dispense::Outcome::Fault;
    c.tick(i);
    assert(!c.state().active);
    if(ok && sensor)assert(store.data.count==1 && store.data.used_mg>=20000);
    auto id=port.job.request_id;
    c.tick(i,&req);
    assert(!c.state().active && port.job.request_id==id);
    std::cout<<"ACCOUNT "<<store.data.count<<" "<<store.data.used_mg<<" "<<store.data.flags<<std::endl;
}
