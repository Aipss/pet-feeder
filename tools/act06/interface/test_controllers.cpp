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
            assert(mock.tick(s.session_id,s.last_id,t)==Result::ACCEPTED);
            g.last_ticket=static_cast<uint32_t>(s.last_id);
            g.command_time_ms=t-160;
            g.commanded_position=position;
            g.motion_estimated_complete=s.motion_estimated_complete;
            assert(!g.physical_position_verified);
        }
        dispense.tick(t,input.weight,g,cancelled,false);
        input.dispense=dispense.state();
    }
};
int main() {
    Port locked;
    Adapter real(locked);
    uint32_t ticket=7;
    for (auto c:{sv::Command::MoveClosed,sv::Command::MoveOpen,sv::Command::MovePartial}) {
        assert(real.command(c,ticket)==sv::Result::Rejected && !ticket);
        assert(real.detail==Result::CALIBRATION_REQUIRED);
    }
    assert(real.command(sv::Command::StopPwm,ticket)==sv::Result::Ok);
    assert(real.command_interruption()==dp::Reason::ExternalStop);
    MockActuator partial;
    partial.initialize(); partial.enable_requests();
    Adapter simulated(partial);
    assert(partial.grant_simulation(1,true));
    assert(simulated.command(sv::Command::MovePartial,ticket)==sv::Result::Ok && ticket==1);
    assert(simulated.command(sv::Command::MoveOpen,ticket)==sv::Result::Busy && !ticket);
    assert(partial.tick(1,1,185)==Result::TIMEOUT);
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
    std::cout<<"PASS SIMULATION feeding -> dispense -> Adapter -> Mock, ticket and ledger 10000 mg\n";
}
