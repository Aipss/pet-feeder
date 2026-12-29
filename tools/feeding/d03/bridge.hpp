#pragma once
#include "actuator_adapter.hpp"
#include "feeding/controller.hpp"

// The old ABI only originates a new logical move. Retries use the stored envelope.
namespace d03 {
using namespace act06;
namespace fd=petfeeder::feeding;
template<class Journal>
struct Bridge final:dp::Actuator,fd::Dispense {
    Journal &j;
    MockActuator mock;
    Adapter adapter;
    dp::Controller dispense{true,dp::defaults,*this};
    fd::Inputs input{};
    uint64_t boot;
    int64_t now{};
    bool cancelled{};
    explicit Bridge(Journal &log,uint64_t b):j(log),adapter(mock,b),boot(b){
        mock.initialize();
        mock.enable_requests();
    }
    sv::Result command(sv::Command c,uint32_t &ticket) override {
        ticket=0;
        if(c==sv::Command::StopPwm){
            auto st=stop();
            ticket=st.ticket;
            return st.result==StopResult::ALREADY_STOPPED || st.result==StopResult::STOP_CONFIRMED
                ?sv::Result::Ok:sv::Result::Hardware;
        }
        if(mock.state().phase==Phase::Running || adapter.snapshot().recovery_required)
            return sv::Result::Busy;
        auto &m=j.intent(c,now);
        if(!mock.grant_simulation(m.command_id,true)) return sv::Result::Rejected;
        adapter.context(now,j.id());
        auto answer=adapter.issue(c,ticket,boot,m.command_id);
        j.submitted(ticket,now);
        return answer;
    }
    StopReply stop(Delivery delivery=Delivery::Immediate){
        auto target=adapter.snapshot().action_ticket;
        auto st=adapter.transactions().stop(boot,target,now,delivery);
        j.stopped(st,now);
        return st;
    }
    dp::Reason command_interruption()const override{return adapter.command_interruption();}
    dp::Submission submit(dp::Request r,uint64_t id) override {
        if(id!=j.id() || dispense.state().active) return dp::Submission::Busy;
        dispense.start(r,now,input.weight,input.gate,true);
        return dispense.state().active?dp::Submission::Queued:dp::Submission::Invalid;
    }
    void cancel(uint32_t id)override{if(id==dispense.state().request_id) cancelled=true;}
    void step(){
        dispense.tick(now,input.weight,input.gate,cancelled,adapter.snapshot().recovery_required);
        input.dispense=dispense.state();
    }
};
}
