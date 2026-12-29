#include "transactions.hpp"
#include <cassert>
#include <iostream>
using namespace act06;

struct Fixture {
    MockActuator m;
    Transactions tx;
    explicit Fixture(uint32_t seed=0):tx(m,7,seed) {
        m.initialize();
        m.enable_requests();
        assert(m.grant_simulation(1));
    }
    Command cmd(uint64_t id=1,int64_t now=0) const {
        return {7,42,id,Action::FORWARD,100,now,Source::Test};
    }
    uint32_t start() {
        auto a=tx.submit(cmd());
        assert(a.result==Result::ACCEPTED && a.ticket && !a.replay);
        return a.ticket;
    }
    Record get(uint32_t ticket) const { return tx.query(7,ticket).record.value(); }
};
void idempotence() {
    Fixture f;
    auto t=f.start();
    assert(f.tx.query(7,t).status==Lookup::PENDING);
    auto retry=f.tx.submit(f.cmd());
    assert(retry.replay && retry.ticket==t && f.m.events().size()==2);
    auto conflict=f.cmd();
    conflict.action=Action::REVERSE;
    assert(f.tx.submit(conflict).result==Result::CONFLICT);
    conflict=f.cmd(); conflict.duration_ms=101;
    assert(f.tx.submit(conflict).result==Result::CONFLICT);
    conflict=f.cmd(); conflict.business_request_id=43;
    assert(f.tx.submit(conflict).result==Result::CONFLICT);
    conflict=f.cmd(); conflict.boot_id=8;
    assert(f.tx.submit(conflict).result==Result::STALE_SESSION);
    assert(f.tx.submit(f.cmd(2)).result==Result::BUSY);
    assert(f.tx.advance(7,t,160)==Result::ACCEPTED);
    assert(f.m.grant_simulation(2));
    auto c=f.cmd(2,200); c.action=Action::REVERSE;
    auto b=f.tx.submit(c);
    assert(b.ticket==2 && f.get(b.ticket).command.business_request_id==42);
    assert(f.tx.advance(7,t,360)==Result::REJECTED);
    assert(!f.tx.acknowledge(7,t,360));
    assert(f.tx.stop(7,t,360).result==StopResult::INVALID);
    assert(f.tx.query(7,b.ticket).status==Lookup::PENDING);
    assert(f.tx.submit(f.cmd()).replay);
    assert(f.m.events().back().ticket==2 && f.m.events().back().boot_id==7);
    uint64_t seq=0;
    for (auto e:f.tx.events()) {
        assert(e.backend==Mode::SIMULATION && e.boot_id==7 && e.ticket && e.event_seq>seq);
        seq=e.event_seq;
    }
}
void retention() {
    Fixture f;
    for (uint32_t i=1;i<=Transactions::capacity+1;++i) {
        auto start=int64_t(i-1)*200;
        if (i>1) assert(f.m.grant_simulation(i));
        auto t=f.tx.submit(f.cmd(i,start)).ticket;
        assert(t==i && f.tx.acknowledge(7,t,start+10));
        assert(f.tx.advance(7,t,start+160)==Result::ACCEPTED);
    }
    assert(f.tx.query(7,0).status==Lookup::NOT_FOUND);
    assert(f.tx.query(7,100).status==Lookup::NOT_FOUND);
    assert(f.tx.query(7,1).status==Lookup::EXPIRED);
    assert(f.tx.submit(f.cmd()).result==Result::EXPIRED);
    Fixture edge(UINT32_MAX-2);
    auto t=edge.start();
    assert(t==UINT32_MAX-1);
    auto st=edge.tx.stop(7,t,20);
    assert(st.ticket==UINT32_MAX && edge.tx.stop(7,t,22).ticket==st.ticket);
    assert(edge.m.grant_simulation(2));
    assert(edge.tx.submit(edge.cmd(2,200)).result==Result::EXHAUSTED);
    assert(!edge.tx.snapshot().state.can_accept_next_action);
}
void stop_race(bool completion_first) {
    Fixture f;
    auto t=f.start();
    assert(f.tx.acknowledge(7,t,15));
    if (completion_first) f.tx.advance(7,t,160);
    auto s=f.tx.stop(7,t,160);
    assert(s.ticket!=t && f.get(s.ticket).target_ticket==t);
    assert(s.result==(completion_first?StopResult::ALREADY_STOPPED:StopResult::STOP_CONFIRMED));
    if (!completion_first) f.tx.advance(7,t,160);
    const auto count=f.tx.events().size();
    assert(f.tx.stop(7,t,200).ticket==s.ticket && count==f.tx.events().size());
    auto r=f.get(t);
    assert(r.execution==(completion_first?Execution::COMPLETED:Execution::CANCELLED));
    assert(r.acknowledged && r.stop==Confirmation::DIGITAL_STOP_CONFIRMED);
    assert(f.tx.snapshot().last_ticket==s.ticket && f.tx.snapshot().action_ticket==t);
    assert(!r.evidence.physical_motion_observed && !r.evidence.physical_position_verified);
    assert(!r.evidence.physical_power_off_confirmed && !r.evidence.rail_voltage_valid);
}
void deferred_stop() {
    Fixture f;
    auto t=f.start();
    auto s=f.tx.stop(7,t,5,Delivery::Pending);
    assert(s.result==StopResult::STOP_REQUESTED && f.get(s.ticket).execution==Execution::QUEUED);
    assert(f.get(t).stop==Confirmation::STOP_PENDING);
    assert(f.tx.stop(7,t,6).result==StopResult::STOP_IN_PROGRESS);
    assert(f.tx.submit(f.cmd(2,6)).result==Result::REVIEW_REQUIRED);
    assert(!f.tx.confirm_stop(6,s.ticket,10));
    assert(f.tx.confirm_stop(7,s.ticket,10));
    assert(f.get(t).execution==Execution::CANCELLED);
    assert(!f.tx.confirm_stop(7,s.ticket,10));
    Fixture lost;
    auto a=lost.start();
    auto stop=lost.tx.stop(7,a,50,Delivery::Disconnected);
    assert(stop.result==StopResult::TRANSPORT_ERROR && lost.tx.snapshot().recovery_required);
    assert(lost.tx.query(7,a).status==Lookup::TRANSPORT_ERROR);
    assert(lost.get(a).stop==Confirmation::STOP_UNKNOWN && !lost.get(a).evidence.digital_low_confirmed);
    assert(lost.tx.stop(7,a,55).result==StopResult::STOP_UNKNOWN);
    assert(!lost.m.grant_simulation(2) && lost.tx.submit(lost.cmd(2,200)).ticket==0);
    Fixture no_reply;
    auto first=no_reply.start();
    auto deferred=no_reply.tx.stop(7,first,20,Delivery::Pending);
    assert(no_reply.tx.stop(7,first,120).result==StopResult::STOP_UNKNOWN);
    assert(no_reply.get(deferred.ticket).cause==Cause::StopTimeout);
    Fixture no_link;
    auto a1=no_link.start();
    assert(no_link.tx.advance(7,a1,65,false)==Result::FAULT_LATCHED);
    assert(no_link.get(a1).stop==Confirmation::STOP_UNKNOWN);
    assert(no_link.get(a1).execution==Execution::INTERRUPTED);
    assert(no_link.tx.stop(7,a1,66).result==StopResult::TRANSPORT_ERROR);
    assert(no_link.m.state().fault && !no_link.m.state().digital_low_confirmed);
    Fixture idle;
    auto x=idle.tx.stop(7,0,0);
    assert(x.result==StopResult::ALREADY_STOPPED && idle.tx.stop(7,0,5).ticket==x.ticket);
    assert(!idle.m.state().permit_valid);
}
void deadlines() {
    Fixture f;
    auto t=f.start();
    assert(f.tx.query(7,t,50).status==Lookup::QUERY_TIMEOUT);
    assert(f.tx.advance(7,t,160)==Result::ACCEPTED);
    assert(f.tx.advance(7,t,249)==Result::ACCEPTED);
    assert(f.tx.advance(7,t,250)==Result::TIMEOUT);
    assert(f.get(t).ack_timeout && f.get(t).execution==Execution::COMPLETED);
    assert(f.tx.submit(f.cmd()).replay && f.tx.snapshot().last_ticket==t);
    assert(f.tx.acknowledge(7,t,255) && f.get(t).ack_timeout);
    Fixture both;
    auto blocked=both.start();
    assert(both.tx.advance(7,blocked,250)==Result::TIMEOUT);
    assert(both.get(blocked).ack_timeout && both.get(blocked).cause==Cause::ExecutionTimeout);
    Fixture hung;
    auto h=hung.start();
    auto s=hung.tx.stop(7,h,10,Delivery::Pending);
    assert(hung.tx.advance(7,s.ticket,110)==Result::TIMEOUT);
    assert(hung.get(h).stop==Confirmation::STOP_UNKNOWN && hung.get(h).cause==Cause::StopTimeout);
    assert(!hung.tx.confirm_stop(7,s.ticket,115) && !hung.m.grant_simulation(2));
    Fixture late;
    auto a=late.start();
    auto stop=late.tx.stop(7,a,150,Delivery::Pending);
    assert(late.tx.advance(7,a,185)==Result::TIMEOUT);
    assert(late.get(a).cause==Cause::ExecutionTimeout && late.m.state().fault);
    assert(late.tx.confirm_stop(7,stop.ticket,190));
    assert(late.get(a).execution==Execution::FAILED && late.m.state().fault);
}
void reset() {
    Fixture f;
    auto t=f.start();
    f.tx.advance(7,t,61);
    assert(f.tx.reset(8,80));
    auto old=f.tx.reset_record().value();
    assert(old.execution==Execution::INTERRUPTED && old.cause==Cause::Reset);
    assert(old.stop==Confirmation::STOP_UNKNOWN && !old.evidence.physical_motion_observed);
    assert(!old.evidence.physical_start_ms && !old.evidence.physical_end_ms);
    assert(f.tx.query(7,t).status==Lookup::STALE_SESSION && f.tx.query(8,t).status==Lookup::NOT_FOUND);
    assert(!f.m.state().permit_valid && f.tx.snapshot().recovery_required);
    assert(!f.tx.acknowledge(7,t,100) && f.tx.advance(7,t,160)==Result::STALE_SESSION);
    assert(f.tx.submit(f.cmd()).result==Result::STALE_SESSION);
    auto resent=f.cmd(); resent.boot_id=8;
    assert(f.tx.submit(resent).result==Result::REVIEW_REQUIRED && !f.m.grant_simulation(2));
    assert(!f.tx.reset(7,81));
    Fixture during_stop;
    auto a=during_stop.start();
    auto st=during_stop.tx.stop(7,a,40,Delivery::Pending);
    assert(during_stop.tx.reset(8,50));
    assert(!during_stop.tx.confirm_stop(7,st.ticket,51));
    assert(during_stop.tx.reset_record()->execution==Execution::INTERRUPTED);
    assert(during_stop.tx.reset_record()->stop==Confirmation::STOP_UNKNOWN);
    Fixture clean;
    assert(clean.tx.reset(8,1) && !clean.m.state().permit_valid);
    clean.m.initialize(); clean.m.enable_requests(); assert(clean.m.grant_simulation(2));
    assert(clean.tx.submit(resent).ticket==1 && !clean.tx.acknowledge(7,1,20));
}
void provenance() {
    Fixture f;
    auto t=f.start();
    f.tx.advance(7,t,160);
    assert(!f.tx.observe_simulation(7,t,{1,1,42,77,167,Mode::REAL_AUTHORIZED}));
    assert(f.tx.observe_simulation(7,t,{1,1,42,77,167,Mode::SIMULATION}));
    assert(f.get(t).backend==Mode::SIMULATION && !f.get(t).evidence.physical_position_verified);
    for (auto e:f.m.events()) assert(e.backend==Mode::SIMULATION);
    Port real(Mode::REAL_AUTHORIZED);
    real.initialize(); real.enable_requests();
    Transactions tx(real,8);
    for (auto a:{Action::NEUTRAL_CANDIDATE,Action::FORWARD,Action::REVERSE,
                 Action::FixtureOpen,Action::FixturePartial,Action::FixtureClosed}) {
        auto c=f.cmd(); c.boot_id=8; c.action=a;
        assert(!tx.submit(c).ticket);
    }
    assert(real.state().mode==Mode::REAL_LOCKED && !real.grant_simulation(2,true));
    assert(!tx.observe_simulation(8,1,{1,1,1,70,180}));
    assert(tx.stop(8,0,9).result==StopResult::TRANSPORT_ERROR);
    assert(!real.state().digital_low_confirmed && tx.snapshot().recovery_required);
}
int main() {
    idempotence(); retention(); stop_race(true); stop_race(false); deferred_stop();
    deadlines(); reset(); provenance();
    std::cout<<"PASS SIMULATION transactions: IDs/replay/retention, STOP races, ACK/execution/STOP/query deadlines, boot and evidence\n";
}
