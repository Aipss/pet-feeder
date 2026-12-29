// Real D controller sources, exclusively synthetic time, weights, gate and ledger.
#include "actuator_adapter.hpp"
#include "feeding/controller.hpp"
#include <cassert>
#include <iostream>

using namespace act06;
namespace fd=petfeeder::feeding;
struct Memory final: fd::Store {
    fd::Ledger data{};
    fd::LedgerStatus load(fd::Ledger &l) override {
        l=data;
        return data.time_floor ? fd::LedgerStatus::Valid : fd::LedgerStatus::Missing;
    }
    bool save(const fd::Ledger &l) override { data=l; return fd::valid_ledger(l); }
};
struct Bridge final: fd::Dispense {
    MockActuator mock;
    Adapter adapter{mock};
    dp::Controller dispense{true,dp::defaults,adapter};
    fd::Inputs input{};
    uint64_t correlation{};
    bool cancelled{};
    void refresh(int64_t t) {
        input.time={t,1798329600+t/1000,true};
        input.gate.last_update_ms=t;
        for (auto w:{&input.weight.bowl,&input.weight.hopper}) {
            w->sample_time_ms=t;
            w->raw_valid=w->weight_valid=w->calibrated=w->stable=true;
            w->calibration=petfeeder::system_state::CalibrationStatus::Calibrated;
        }
        adapter.context(t,correlation);
    }
    Bridge() {
        mock.initialize(); mock.enable_requests();
        assert(mock.grant_simulation(1,true));
        auto &g=input.gate;
        g.configured=g.enabled=g.armed=g.motion_estimated_complete=true;
        g.status=sv::Status::Idle;
        g.commanded_position=sv::GatePosition::Closed;
        g.motion_ms=160; g.motion_timeout_ms=350; g.max_open_ms=3000;
        input.weight.hopper.weight_g=100;
        input.weight.bowl.weight_g=3;
        input.weight.hopper.calibration_revision=7;
        input.weight.bowl.calibration_revision=12;
        input.dispense.enabled=true;
        refresh(0);
    }
    dp::Submission submit(dp::Request r,uint64_t id) override {
        if (dispense.state().active) return dp::Submission::Busy;
        correlation=id;
        adapter.context(input.time.mono_ms,id);
        dispense.start(r,input.time.mono_ms,input.weight,input.gate,true);
        return dispense.state().active ? dp::Submission::Queued : dp::Submission::Invalid;
    }
    void cancel(uint32_t id) override { if (id==dispense.state().request_id) cancelled=true; }
    void step(int64_t t, sv::GatePosition position) {
        refresh(t);
        auto &g=input.gate;
        auto &s=mock.state();
        if (s.phase==Phase::Running) {
            auto current=adapter.snapshot();
            auto &tx=adapter.transactions();
            assert(tx.advance(current.boot_id,current.action_ticket,t)==Result::ACCEPTED);
            assert(tx.acknowledge(current.boot_id,current.action_ticket,t));
            assert(adapter.project_ack(current.boot_id,current.action_ticket,g));
            g.commanded_position=position;
            g.motion_estimated_complete=s.motion_estimated_complete;
            assert(!g.physical_position_verified);
        }
        dispense.tick(t,input.weight,g,cancelled,false);
        input.dispense=dispense.state();
    }
};
void reboot_with_pending_ledger() {
    Memory persisted;
    fd::Request req{730,fd::Source::LocalManual,10,20,1};
    {
        Bridge before;
        fd::Controller ctl(true,fd::defaults,persisted,before);
        ctl.start(); ctl.confirm_hardware(true);
        assert(ctl.commission(before.input,0,0));
        ctl.tick(before.input);
        before.refresh(20);
        ctl.tick(before.input,&req);
        assert(ctl.state().active && (persisted.data.flags & fd::Ledger::pending));
        assert(persisted.data.pending_id==730 && persisted.data.reserved_mg==10000);
        auto &tx=before.adapter.transactions();
        assert(tx.advance(1,1,85)==Result::ACCEPTED);
        assert(tx.reset(2,90) && tx.snapshot().recovery_required);
        assert(tx.reset_record()->execution==Execution::INTERRUPTED);
    } // All actuator and controller RAM is gone. Only the simulated D Store survives.
    Bridge after;
    fd::Controller restarted(true,fd::defaults,persisted,after);
    restarted.start(); restarted.confirm_hardware(true);
    after.refresh(100);
    restarted.tick(after.input);
    assert(restarted.state().phase==fd::Phase::Recovery && restarted.state().uncertain);
    assert(restarted.state().fault_locked && !restarted.state().auto_allowed);
    restarted.tick(after.input,&req);
    assert(restarted.state().last_rejection==fd::Block::Duplicate);
    req.id=731;
    restarted.tick(after.input,&req);
    assert(restarted.state().last_rejection==fd::Block::Recovery);
    assert(after.mock.events().empty() && !restarted.recover(after.input,0));
    assert(persisted.data.pending_id==730 && persisted.data.reserved_mg==10000);
    // Synthetic audited upper bound only. Real recovery needs an independent audit.
    assert(restarted.recover(after.input,11000));
    assert(persisted.data.used_mg==11000 && !persisted.data.pending_id && after.mock.events().empty());
    std::cout<<"PASS SIMULATION D ledger restart: pending, no replay, zero rejected, audited upper bound\n";
}
void missing_ack() {
    Bridge b;
    assert(b.submit({1,10},99)==dp::Submission::Queued);
    auto &tx=b.adapter.transactions();
    assert(tx.advance(1,1,160)==Result::ACCEPTED); // Execution completed, ACK unavailable.
    for (int now:{249,250}) {
        b.refresh(now);
        b.input.gate.commanded_position=sv::GatePosition::Unknown;
        b.input.gate.motion_estimated_complete=false;
        b.dispense.tick(now,b.input.weight,b.input.gate,false,false);
        assert(b.dispense.state().phase==(now==249?dp::Phase::Coarse:dp::Phase::Aborting));
    }
    assert(tx.advance(1,1,250)==Result::TIMEOUT);
    assert(b.dispense.state().abort_trigger==dp::Reason::CommandRejected);
    assert(tx.query(1,1).record->execution==Execution::COMPLETED);
    assert(tx.query(1,1).record->ack_timeout && tx.snapshot().last_ticket==1);
    std::cout<<"PASS SIMULATION original dispense ACK boundary 249/250 ms\n";
}
void stop_projection() {
    Bridge b;
    auto &a=b.adapter;
    a.context(5,184);
    uint32_t t{},again{},st{};
    assert(a.issue(sv::Command::MoveOpen,t,1,9)==sv::Result::Ok);
    assert(a.issue(sv::Command::MoveOpen,again,1,9)==sv::Result::Ok && t==again);
    assert(a.issue(sv::Command::MovePartial,again,1,9)==sv::Result::Rejected);
    assert(a.detail==Result::CONFLICT && !again);
    assert(a.transactions().acknowledge(1,t,10));
    a.context(15,184);
    assert(a.command(sv::Command::StopPwm,st)==sv::Result::Ok && st!=t);
    assert(a.project_ack(1,st,b.input.gate) && b.input.gate.last_ticket==st);
    assert(a.query(1,t).record->execution==Execution::CANCELLED);
    assert(a.query(1,t).record->acknowledged && a.query(1,st).record->target_ticket==t);
    assert(a.command(sv::Command::StopPwm,again)==sv::Result::Ok && again==st);
    assert(!a.project_ack(2,t,b.input.gate) && b.input.gate.last_ticket==st);
    assert(a.project_ack(1,t,b.input.gate) && b.input.gate.last_ticket==t);
    assert(!b.input.gate.physical_position_verified);
    std::cout<<"PASS SIMULATION ServoState STOP projection and retained original ACK\n";
}
int main() {
    reboot_with_pending_ledger();
    missing_ack();
    stop_projection();
    Port locked;
    Adapter real(locked);
    uint32_t ticket=7;
    for (auto c:{sv::Command::MoveClosed,sv::Command::MoveOpen,sv::Command::MovePartial}) {
        assert(real.command(c,ticket)==sv::Result::Rejected && !ticket);
        assert(real.detail==Result::CALIBRATION_REQUIRED);
    }
    assert(real.command(sv::Command::StopPwm,ticket)==sv::Result::Hardware);
    assert(real.stop_reply.result==StopResult::TRANSPORT_ERROR && ticket!=0);
    assert(real.command_interruption()==dp::Reason::ExternalStop);
    MockActuator partial;
    partial.initialize(); partial.enable_requests();
    Adapter simulated(partial);
    assert(partial.grant_simulation(1,true));
    assert(simulated.command(sv::Command::MovePartial,ticket)==sv::Result::Ok && ticket==1);
    assert(simulated.command(sv::Command::MoveOpen,ticket)==sv::Result::Busy && !ticket);
    assert(simulated.transactions().advance(1,1,185)==Result::TIMEOUT);
    assert(simulated.command_interruption()==dp::Reason::ServoFault);
    assert(simulated.command(sv::Command::ClearFault,ticket)==sv::Result::Rejected);
    assert(map(Result::TIMEOUT)==sv::Result::Hardware && map(Result::REVIEW_REQUIRED)==sv::Result::Rejected);
    Bridge b;
    Memory store;
    fd::Controller feeding(true,fd::defaults,store,b);
    feeding.start(); feeding.confirm_hardware(true);
    assert(feeding.commission(b.input,0,0));
    feeding.tick(b.input);
    b.refresh(20);
    fd::Request req{42,fd::Source::LocalManual,10,20,1};
    feeding.tick(b.input,&req);
    assert(feeding.state().active && b.mock.state().phase==Phase::Running);
    assert(b.mock.events().front().correlation_id==42);
    b.step(180,sv::GatePosition::Open);
    assert(b.mock.state().review_required);
    // Explicit second grant for this position fixture only.
    assert(b.mock.grant_simulation(2,true));
    b.input.weight.hopper.weight_g-=10;
    b.input.weight.bowl.weight_g+=10;
    b.step(230,sv::GatePosition::Open);
    assert(b.mock.state().phase==Phase::Running);
    b.step(390,sv::GatePosition::Closed);
    b.step(700,sv::GatePosition::Closed);
    feeding.tick(b.input);
    assert(b.input.dispense.outcome==dp::Outcome::Success);
    assert(b.input.dispense.estimated_closed && !b.input.dispense.physical_position_verified);
    assert(!feeding.state().active && feeding.state().daily_count==1 && store.data.used_mg==10000);
    assert(b.mock.state().review_required && !b.mock.state().can_accept_next_action);
    auto open=b.adapter.query(1,1);
    auto close=b.adapter.query(1,2);
    assert(open.record && close.record && open.record->command.business_request_id==42);
    assert(close.record->command.business_request_id==42 && close.record->command.command_id==2);
    assert(open.record->execution==Execution::COMPLETED && close.record->execution==Execution::COMPLETED);
    std::cout<<"PASS SIMULATION feeding -> dispense -> Adapter -> Mock, ticket and ledger 10000 mg\n";
}
