#pragma once
#include "controller.hpp"
#include <cmath>
#include <algorithm>
namespace petfeeder::feeding::flap {
using namespace petfeeder::dispense;
// A fresh, evidence-bound verdict per shutdown. Never clear a firmware latch.
enum class Recovery { Inspect, Service, AwaitPermit, Eligible };
struct Shutdown {
    bool complete{},digital_low{},rail_off{},first_high{},hard_fault{},latched{};
    uint64_t event{};
    Recovery review(uint64_t signed_off_event) const {
        if(!event || !complete || !digital_low || hard_fault) return Recovery::Service;
        if(latched || first_high || !rail_off) return Recovery::Inspect;
        return signed_off_event==event?Recovery::Eligible:Recovery::AwaitPermit;
    }
};
enum class Power { EachMove, OneCycle };
struct Calibration {
    unsigned neutral{},open{},close{},coarse_ms{},fine_ms{},return_ms{},neutral_ms{},settle_ms{};
    float minimum_g{};
    bool validated{};
    bool valid()const{
        return validated && ((open<neutral && neutral<close)||(close<neutral && neutral<open))
          && std::min(open,close)>=1300 && std::max(open,close)<=1700
          && fine_ms>=20 && coarse_ms>fine_ms && coarse_ms<=200 && return_ms>=20 && return_ms<=200
          && neutral_ms>=20 && neutral_ms<=60 && settle_ms>=300 && settle_ms<=3000
          && std::isfinite(minimum_g) && minimum_g>0;
    }
};
// The backend must independently enforce the absolute deadline and heartbeat.
// No board backend enabled. No default calibration or implicit power-on path.
struct IO {
    virtual bool begin(int64_t hard_end)=0;
    virtual bool pulse(unsigned us)=0;
    virtual void cut()=0;
    virtual Shutdown evidence()const=0;
    virtual uint64_t permit()const=0; // local event ID, no implicit permit
    bool ready()const{return evidence().review(permit())==Recovery::Eligible;}
    virtual bool healthy()const=0;
    virtual bool closed()const=0; // actual feedback, not elapsed time
    virtual void record(const DispenseState&)=0;
};
class Port final:public petfeeder::feeding::Dispense {
    enum Step {Idle,Prime,Forward,Pause,Reverse,Neutral,Rest};
    IO& io; Power policy; Calibration c;
    Step step=Idle;
    bool on=false;
    uint64_t job=0,consumed=0;
    int64_t now=0,started=0,due=0,end=0;
    float previous=0,prev_loss=0;
    unsigned remaining_ms=500,motion=0,cycles=0,run=0;
    DispenseState s{};
    void off(){if(on)io.cut();on=false;}
    void finish(Reason r){
        off();step=Idle;s.active=false;s.updated_ms=now;s.phase=dispense::Phase::Finished;
        s.reason=r;s.outcome=r==Reason::None?Outcome::Success:r==Reason::Cancelled?Outcome::Cancelled:Outcome::Fault;
        s.recovery_required=r!=Reason::None;s.final_measurement_valid=r==Reason::None;
        io.record(s);
    }
    void drive(Step next,unsigned us,unsigned ms){
        if(!on || now+ms>end || !io.pulse(us))return finish(Reason::ServoFault);
        step=next;due=now+ms;
    }
    void startPower(){
        const auto off_event=io.evidence();
        if(off_event.event==consumed || off_event.review(io.permit())!=Recovery::Eligible || now>=end)
            return finish(Reason::ServoUnavailable);
        consumed=off_event.event;
        on=true;
        if(!io.begin(end))return finish(Reason::ServoFault);
        drive(Prime,c.neutral,c.neutral_ms);
    }
    void cycle(){
        if(!io.closed())return finish(Reason::CloseFailed);
        run=s.remaining_g>5?c.coarse_ms:c.fine_ms;
        if(cycles>=4 || motion+run+c.return_ms>500 ||
           run+c.return_ms+(policy==Power::OneCycle?3:4)*c.neutral_ms>remaining_ms)return finish(Reason::OpenBudget);
        if(cycles && c.minimum_g>s.remaining_g+2)return finish(Reason::OverTarget);
        s.top_up_attempts=cycles++;motion+=run+c.return_ms;
        s.phase=run==c.coarse_ms?dispense::Phase::Coarse:dispense::Phase::Fine;
        end=now+remaining_ms; // both A moves share the same immutable cycle budget
        startPower();
    }
public:
    Port(IO& driver,Power p,Calibration config):io(driver),policy(p),c(config){s.enabled=true;}
    const DispenseState& state()const{return s;}
    Submission submit(dispense::Request r,uint64_t id)override{
        if(!id || !r.request_id || !c.valid() || !std::isfinite(r.target_g) || r.target_g<5 || r.target_g>20)return Submission::Invalid;
        if(s.active)return Submission::Busy;
        if(s.recovery_required || !io.ready() || !io.closed())return Submission::FaultLocked;
        if(id==job || r.request_id==s.request_id)return Submission::Duplicate;
        job=id;s={};s.active=s.enabled=true;s.request_id=r.request_id;s.target_g=s.remaining_g=r.target_g;
        s.phase=dispense::Phase::Precheck;remaining_ms=500;motion=cycles=0;previous=prev_loss=0;return Submission::Queued;
    }
    void cancel(uint32_t id)override{if(s.active && id==s.request_id)finish(Reason::Cancelled);}
    void tick(int64_t t,const system_state::WeightState&w){
        if(!s.active)return;
        if(t<now)return finish(Reason::InvalidTime);
        now=t;s.updated_ms=t;
        if(!io.healthy())return finish(Reason::ServoFault);
        if(on && (t>=end || t>due+5))return finish(Reason::TransactionTimeout);
        auto valid=[&](const auto& x,unsigned rev){return x.raw_valid&&x.weight_valid&&x.calibrated&&
            x.calibration==system_state::CalibrationStatus::Calibrated&&x.calibration_revision==rev&&
            x.sample_time_ms>=0&&x.sample_time_ms<=t&&t-x.sample_time_ms<system_state::weight_stale_ms&&std::isfinite(x.weight_g);};
        auto &b=w.bowl,&h=w.hopper;
        if(!valid(b,12)||!valid(h,7)||std::abs(b.sample_time_ms-h.sample_time_ms)>250)return finish(Reason::WeightInvalid);
        const bool stable=b.stable&&h.stable;
        if(step==Idle){
            if(!stable)return finish(Reason::WeightUnstable);
            if(h.weight_g<s.target_g+5)return finish(Reason::Stock);
            started=t;s.hopper_initial_g=h.weight_g;s.bowl_initial_g=b.weight_g;
            s.hopper_initial_ms=h.sample_time_ms;s.bowl_initial_ms=b.sample_time_ms;
            return cycle();
        }
        s.elapsed_ms=t-started;
        if(t-started>15000)return finish(Reason::TransactionTimeout);
        float gain=b.weight_g-s.bowl_initial_g, loss=s.hopper_initial_g-h.weight_g;
        if(gain<previous-2 || loss<prev_loss-2)return finish(Reason::Imbalance);
        if(std::max(loss,gain)>s.target_g+2)return finish(Reason::OverTarget);
        if(t<due)return;
        switch(step){
        case Prime:
            if(s.phase==dispense::Phase::Closing)return drive(Reverse,c.close,c.return_ms);
            s.physical_position_verified=s.estimated_closed=false;s.opening_possible=true;
            s.total_open_ms+=run;return drive(Forward,c.open,run);
        case Forward:return drive(Pause,c.neutral,c.neutral_ms);
        case Pause:
            s.phase=dispense::Phase::Closing;
            if(policy==Power::EachMove){off();return startPower();}
            return drive(Reverse,c.close,c.return_ms);
        case Reverse:return drive(Neutral,c.neutral,c.neutral_ms);
        case Neutral:
            off();s.estimated_closed=true;s.physical_position_verified=io.closed();
            if(!s.physical_position_verified)return finish(Reason::CloseFailed);
            s.phase=dispense::Phase::Settling;remaining_ms=unsigned(end-t);step=Rest;due=t+c.settle_ms;return;
        case Rest:{
            if(!io.closed())return finish(Reason::CloseFailed);
            const auto shutdown=io.evidence();
            if(shutdown.event==consumed || shutdown.review(0)!=Recovery::AwaitPermit)return finish(Reason::ServoFault);
            if(t>due+3000)return finish(Reason::SettleTimeout);
            if(!stable || std::min(b.sample_time_ms,h.sample_time_ms)<due)return;
            s.bowl_final_g=b.weight_g;s.hopper_final_g=h.weight_g;
            s.measured_dispensed_g=s.bowl_delta_g=gain;s.hopper_delta_g=loss;
            s.error_g=gain-s.target_g;s.remaining_g=-s.error_g;s.measurement_valid=true;
            if(std::abs(loss-gain)>3)return finish(Reason::Imbalance);
            if(gain-previous<0.4f || loss-prev_loss<0.4f)return finish(Reason::NoFlow);
            if(std::abs(s.error_g)<=2)return finish(Reason::None);
            if(h.weight_g<s.remaining_g+5)return finish(Reason::Stock);
            previous=gain;prev_loss=loss;return cycle();
        }
        default:return finish(Reason::Task);
        }
    }
};
}
