#include "flap_port.hpp"
#include <cassert>
#include <iostream>
using namespace petfeeder;
using namespace feeding::flap;
struct Mock:IO {
 bool response=true,locked=false,power=false,ok=true,shut=true;
 int forwards=0,starts=0,records=0;
 int64_t stop=0;
 bool begin(int64_t t)override{assert(!power);if(!response)return false;power=true;starts++;stop=t;return true;}
 bool pulse(unsigned us)override{if(power&&us==1480)++forwards;return power&&us>=1300&&us<=1700;}
 void cut()override{power=false;}
 bool transient=false,reuse=false;
 Shutdown evidence()const override{return {true,!power,!power,transient&&starts>0,false,locked,uint64_t(reuse?1:starts+1)};}
 uint64_t permit()const override{return evidence().event;}
 bool healthy()const override{return ok;}
 bool closed()const override{return shut;}
 void record(const dispense::DispenseState&)override{records++;}
};
using feeding::Ledger;using feeding::Store;using feeding::LedgerStatus;
struct Memory final:Store {
    Ledger data{};
    LedgerStatus load(Ledger& out)override{out=data;return data.time_floor?LedgerStatus::Valid:LedgerStatus::Missing;}
    bool save(const Ledger&v)override{data=v;return valid_ledger(v);}
};
#include <memory>
#include <string>
using namespace std;
const char* phases[]={"Idle","Precheck","Coarse","Fine","Closing","Settling","TopUp","Aborting","Finished"};
const char* reasons[]={"Target","Target","Configuration","WeightInvalid","WeightUnstable","CalibrationChanged","Stock","ServoUnavailable","Ownership","CommandRejected","ServoFault","CloseFailed","ExternalStop","Cancelled","BowlLoss","BowlJump","HopperIncrease","HopperJump","Imbalance","HopperExcess","NoFlow","OpenBudget","TransactionTimeout","SettleTimeout","TopUpLimit","OverTarget","InvalidTime","Task"};
const char* blocks[]={"None","Disabled","Configuration","Hardware","Busy","Invalid","Duplicate","TimeUnknown","TimeRollback","LedgerMissing","LedgerInvalid","Storage","Recovery","Cooldown","CountLimit","MassLimit","Vision","Visit","BowlThreshold","Weight","Stock","Servo","Dispense","Cancelled","Uncertain"};
int main(){
 Memory store;Mock mock;
 Port port(mock,Power::OneCycle,{1500,1480,1520,60,20,40,20,300,1,true});
 feeding::Inputs i{};
 auto &h=i.weight.hopper,&b=i.weight.bowl;
 h.calibration_revision=7;b.calibration_revision=12;
 auto &g=i.gate;
 g.enabled=g.configured=g.armed=g.motion_estimated_complete=g.pwm_output_known=true;
 g.commanded_position=servo::GatePosition::Closed;g.status=servo::Status::Idle;
 i.dispense.enabled=true;i.vision.vision.valid=true;i.vision.vision.state=Presence::Absent;
 unique_ptr<feeding::Controller> c;
 auto boot=[&](){
    c=make_unique<feeding::Controller>(true,feeding::defaults,store,port);
    c->start();c->confirm_hardware(true);
 };
 auto clock_at=[&](int t){
    i.time={t,1798329600+t/1000,true};g.last_update_ms=i.vision.captured_ms=t;
    for(auto w:{&h,&b}){
      w->sample_time_ms=t;w->raw_valid=w->weight_valid=w->calibrated=w->stable=true;
      w->calibration=system_state::CalibrationStatus::Calibrated;
    }
 };
 boot();clock_at(0);h.weight_g=100;b.weight_g=3;
 assert(c->commission(i,0,0));c->tick(i);
 clock_at(10);i.vision.vision.exit_epoch=1;c->tick(i);
 string op,mode; int t,src,age;uint64_t id;float target,H,B;int count=0;
 while(++count<10000 && cin>>op>>t>>src>>id>>age>>target>>H>>B>>mode){
    clock_at(t);h.weight_g=H;b.weight_g=B;
    if(mode=="invalid")b.weight_valid=false;
    if(mode=="stale")h.sample_time_ms-=750;
    if(mode=="future")b.sample_time_ms++;
    if(mode=="skew")b.sample_time_ms-=251;
    if(mode=="rollback")h.sample_time_ms-=10;
    if(mode=="unstable")h.stable=b.stable=false;
    if(mode=="unknown")mock.shut=false;
    if(mode=="latch")mock.locked=true;
    if(mode=="missing")g.armed=false;
    if(mode=="noack")mock.response=false;
    string reason="-";
    if(op=="reset"){boot();i.dispense={};i.dispense.enabled=true;c->tick(i);reason="Restart";}
    else if(op=="ask"){
       auto before=c->state().active;
       feeding::Request r{id,feeding::Source(src),target,t-age,1};
       if(src==0){
          i.vision.vision.state=Presence::Present;c->set_auto(true);
          c->tick(i);c->set_auto(false);
          reason=before?"Busy":c->state().active?"None":blocks[int(c->state().auto_block)];
       }else{c->tick(i,&r);reason=blocks[int(c->state().last_rejection)];}
    }else if(op=="step"){
       if(mode!="silent")port.tick(t,i.weight);
       if(mode!="silent") i.dispense=port.state();
       c->tick(i);
    }else return 2;
    auto &s=port.state();auto &f=c->state();
    if(op=="step"&&!f.active)reason=f.uncertain&&mode=="silent"?"Timeout":reasons[int(s.reason)];
    bool stopped=mock.starts&&!mock.power&&mock.shut&&mock.ready()&&s.physical_position_verified;
    cout<<reason<<" "<<phases[int(s.phase)]<<" "<<mock.starts<<" "<<stopped<<" "<<s.final_measurement_valid
        <<" "<<f.active<<" "<<f.uncertain<<" "<<f.fault_locked<<" "<<f.request_id<<" "<<int(f.phase)<<" "<<mock.forwards<<endl;
 }
}
