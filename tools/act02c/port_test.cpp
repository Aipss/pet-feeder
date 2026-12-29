#include "flap_port.hpp"
#include <cassert>
#include <iostream>
using namespace petfeeder;
using namespace feeding::flap;
struct Mock:IO {
 bool power=false,ok=true,shut=true;
 int starts=0,records=0;
 int64_t stop=0;
 bool begin(int64_t t)override{assert(!power);power=true;starts++;stop=t;return true;}
 bool pulse(unsigned us)override{return power&&us>=1300&&us<=1700;}
 void cut()override{power=false;}
 bool transient=false,reuse=false;
 Shutdown evidence()const override{return {true,!power,!power,transient&&starts>0,false,false,uint64_t(reuse?1:starts+1)};}
 uint64_t permit()const override{return evidence().event;}
 bool healthy()const override{return ok;}
 bool closed()const override{return shut;}
 void record(const dispense::DispenseState&)override{records++;}
};
using feeding::Ledger;using feeding::Store;using feeding::LedgerStatus;
struct Memory final:Store {
    Ledger data{};
    LedgerStatus load(Ledger&)override{return LedgerStatus::Missing;}
    bool save(const Ledger&v)override{data=v;return valid_ledger(v);}
};
void integrated(int src){
    Memory store;Mock mock;
    Port port(mock,Power::OneCycle,{1500,1480,1520,60,20,40,20,300,1,true});
    feeding::Controller c(true,feeding::defaults,store,port);
    feeding::Inputs i{};
    i.weight.hopper.weight_g=100;i.weight.bowl.weight_g=0;
    i.weight.hopper.calibration_revision=7;i.weight.bowl.calibration_revision=12;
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
    feeding::Request req{42,feeding::Source(src),20,20,1};
    if(!src){c.set_auto(true);i.vision.vision.state=Presence::Present;c.tick(i);}
    else c.tick(i,&req);

    assert(c.state().active);
    for(int ms=25;ms<3000 && c.state().active;ms+=5){
        update(ms);
        if(port.state().phase==dispense::Phase::Settling){
            i.weight.bowl.weight_g=port.state().top_up_attempts?20:16;
            i.weight.hopper.weight_g=100-i.weight.bowl.weight_g;
        }
        port.tick(ms,i.weight);i.dispense=port.state();c.tick(i);
    }
    assert(!c.state().active && store.data.count==1 && store.data.used_mg==20000);
    assert(mock.records==1 && port.state().outcome==dispense::Outcome::Success);
    c.tick(i,&req);assert(!c.state().active);
    std::cout<<"SIM integrated source="<<src<<" duplicate blocked\n";
}
int main(){
 for(int src=0;src<4;src++)integrated(src);
 Shutdown a{true,true,true,false,false,false,42};
 assert(a.review(41)==Recovery::AwaitPermit && a.review(42)==Recovery::Eligible);
 a.first_high=true;assert(a.review(42)==Recovery::Inspect);
 a.hard_fault=true;assert(a.review(42)==Recovery::Service);
 for(auto strategy:{Power::EachMove,Power::OneCycle})for(int fault=0;fault<=12;++fault){
 Mock m;
 Calibration c{1500,1480,1520,60,20,40,20,300,1,true}; // synthetic
 m.transient=fault==11;m.reuse=fault==12;
 Port p(m,strategy,c);
 assert(p.submit({1,20},1)==dispense::Submission::Queued);
 assert(p.submit({2,20},2)==dispense::Submission::Busy);
 system_state::WeightState w{};
 float g=0;
 int settled=-1;
 for(int t=0;t<5000 && p.state().active;t+=5){
   if(t==50 && fault==1)p.cancel(1);
   if(t==50 && fault==2)m.ok=false;
   if(t==50 && fault==3)m.shut=false;
   if(t==50 && fault==4)t+=80;
   if(p.state().phase==dispense::Phase::Settling){
      assert(!m.power);
      if(settled!=int(p.state().top_up_attempts)){
       settled=p.state().top_up_attempts;
       g=fault==5?23:fault==6?0:fault==7?g+1:settled?20:16;
      }
   }
   for(auto z:{&w.hopper,&w.bowl}){
     z->sample_time_ms=fault==8?-1:t;z->calibration_revision=z==&w.bowl?12:7;
     z->weight_g=z==&w.bowl?g:100-(fault==9?0:g);
     z->calibration=system_state::CalibrationStatus::Calibrated;
     z->raw_valid=z->weight_valid=z->calibrated=true;z->stable=fault!=10||t==0;
   }
   p.tick(t,w);
 }
 assert(m.records==1&&!m.power&&!p.state().active);
 if(fault>=11)assert(m.starts==1);
 if(!fault)assert(p.state().outcome==dispense::Outcome::Success&&m.starts==(strategy==Power::OneCycle?2:4));
 else assert(p.state().recovery_required);
 std::cout<<"SIM "<<int(strategy)<<" fault="<<fault<<" starts="<<m.starts<<" reason="<<int(p.state().reason)<<"\n";
 }
}
