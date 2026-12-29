#include "actuator_adapter.hpp"
#include <algorithm>
#include <cassert>
#include <iostream>
using namespace act06;
struct Case {
    MockActuator m;
    Adapter a{m,7};
    Transactions &tx=a.transactions();
    uint32_t t{};
    Case(){m.initialize();m.enable_requests();}
    void start(unsigned n){
        assert(m.grant_simulation(n,true));
        a.context(200*n,42);
        assert(a.issue(sv::Command::MoveOpen,t,7,n)==sv::Result::Ok && t==n);
    }
    void report(const char *name){
        unsigned count=0,starts=0;
        for(auto &e:m.events()){
            count+=e.event==Event::Accepted;
            starts+=e.event==Event::PwmStart;
        }
        std::cout<<"SIMULATION "<<name<<" "<<count<<" "<<starts<<std::endl;
    }
};
int main(){
    for(int delay:{249,250,251,500}){
        Case c;c.start(1);
        assert(c.tx.query(7,1,49).status==Lookup::PENDING);
        assert(c.tx.query(7,1,50).status==Lookup::QUERY_TIMEOUT);
        assert(c.tx.query(7,2).status==Lookup::NOT_FOUND);
        assert(c.tx.advance(7,1,360)==Result::ACCEPTED);
        if(delay>250)assert(c.tx.advance(7,1,450)==Result::TIMEOUT);
        assert(c.tx.acknowledge(7,1,200+delay));
        assert(!c.tx.acknowledge(7,1,200+delay));
        auto r=c.a.query(7,1);
        assert(r.status==Lookup::FOUND && r.record->ack_timeout==(delay>=250));
        assert(r.record->execution==Execution::COMPLETED);
        c.report(("ACK"+std::to_string(delay)).c_str());
    }
    Case reset;reset.start(1);
    assert(reset.tx.advance(7,1,265)==Result::ACCEPTED);
    assert(reset.tx.reset(8,280) && !reset.m.state().permit_valid);
    assert(reset.tx.snapshot().recovery_required && !reset.m.grant_simulation(2));
    reset.report("R11");
    Case late;
    assert(late.tx.reset(8,0));
    late.m.initialize();late.m.enable_requests();
    assert(late.m.grant_simulation(1,true));
    uint32_t ticket{};
    assert(late.a.issue(sv::Command::MoveOpen,ticket,8,1)==sv::Result::Ok && ticket==1);
    assert(!late.tx.acknowledge(7,1,1) && late.a.query(7,1).status==Lookup::STALE_SESSION);
    assert(!late.a.query(8,1).record->acknowledged);
    late.report("R12");
    Case retry;retry.start(1);
    auto replay=[&](unsigned n,Result expected){
        auto before=retry.m.events().size();
        retry.a.context(200*n,42);
        retry.a.issue(sv::Command::MoveOpen,ticket,7,n);
        assert(retry.a.detail==expected && retry.m.events().size()==before);
        assert(ticket==(expected==Result::ACCEPTED?n:0));
    };
    replay(1,Result::ACCEPTED);
    for(unsigned n=1;n<=64;n++){
        if(n>1)retry.start(n);
        assert(retry.tx.advance(7,n,n*200+160)==Result::ACCEPTED);
        if(n==2)replay(1,Result::ACCEPTED);
        if(n==33 || n==64){
            replay(1,Result::EXPIRED);
            replay(n-31,Result::ACCEPTED);
            assert(retry.a.query(7,n-32).status==Lookup::EXPIRED);
            assert(retry.a.query(7,n-31).status==Lookup::FOUND);
        }
    }
    retry.report("R13");
    Case stop;stop.start(1);
    auto st=stop.tx.stop(7,1,230,Delivery::Pending);
    assert(st.ticket==2 && stop.tx.stop(7,1,240).ticket==2);
    assert(!stop.tx.confirm_stop(7,2,330));
    auto again=stop.tx.stop(7,1,350);
    assert(again.ticket==2 && again.result==StopResult::STOP_UNKNOWN);
    assert(stop.tx.snapshot().recovery_required && !stop.m.grant_simulation(2));
    stop.report("R14");
}
