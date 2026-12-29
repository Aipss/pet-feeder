#include "actuator_port.hpp"
#include <cassert>
#include <iostream>
using namespace act06;
using R=Result;
Request make(Action a=Action::NEUTRAL_CANDIDATE, uint64_t id=1, int64_t at=0) {
    return {id,a,100,Source::Test,at,id,101};
}
void ready(MockActuator &p) {
    p.initialize(); p.enable_requests();
    assert(p.grant_simulation(1));
}
int main() {
    Port locked;
    assert(locked.state().mode==Mode::REAL_LOCKED);
    assert(locked.submit(make())==R::DISABLED);
    locked.initialize();
    assert(locked.state().phase==Phase::Disabled);
    locked.enable_requests();
    assert(!locked.grant_simulation(1));
    assert(locked.submit(make())==R::NOT_AUTHORIZED);
    assert(locked.submit(make(Action::FixtureOpen))==R::CALIBRATION_REQUIRED);
    assert(locked.stop(1)==R::ACCEPTED && !locked.state().digital_low_confirmed);
    assert(Port(Mode::REAL_AUTHORIZED).state().mode==Mode::REAL_LOCKED);
    for (auto action:{Action::FORWARD,Action::REVERSE,Action::NEUTRAL_CANDIDATE}) {
        MockActuator m;
        ready(m);
        auto q=make(action);
        q.duration_ms=101;
        assert(m.submit(q)==R::INVALID);
        q.duration_ms=100;
        assert(m.submit(q)==R::ACCEPTED);
        assert(m.submit(q)==R::BUSY && m.submit(make(action,2))==R::BUSY);
        assert(m.state().candidate_us==(action==Action::NEUTRAL_CANDIDATE ? 1500u : 0u));
        assert(m.submit(make(Action::QUERY))==R::ACCEPTED);
        assert(m.tick(1,1,60)==R::ACCEPTED);
        assert(m.tick(1,1,160)==R::ACCEPTED);
        const auto &s=m.state();
        assert(s.digital_low_confirmed && !s.rail_observable && !s.actual_rail_voltage);
        assert(!s.physical_power_off_confirmed && !s.physical_start_ms && !s.physical_end_ms);
        assert(s.motion_estimated_complete && !s.physical_position_verified);
        assert(s.review_required && s.action_used && !s.permit_valid && !s.can_accept_next_action);
        assert(m.events().size()==7 && m.events().back().event==Event::Finished);
        assert(m.submit(q)==R::REVIEW_REQUIRED);
        assert(!m.grant_simulation(1) && m.grant_simulation(2));
        q.session_id=2; q.requested_at_ms=200;
        assert(m.submit(q)==R::REJECTED);
        assert(m.submit(make(action,2,200))==R::ACCEPTED);
        assert(m.tick(1,1,400)==R::REJECTED && s.phase==Phase::Running);
        assert(m.submit(make(Action::STOP,0,220))==R::ACCEPTED);
        auto size=m.events().size();
        assert(m.stop(225)==R::ACCEPTED && size==m.events().size() && !s.motion_estimated_complete);
    }
    for (bool connected:{true,false}) {
        MockActuator m; ready(m);
        assert(m.submit(make())==R::ACCEPTED);
        assert(m.tick(1,1,connected?185:20,connected)==(connected?R::TIMEOUT:R::FAULT_LATCHED));
        assert(m.state().hard_fault && m.state().fault && !m.grant_simulation(2));
        assert(m.stop(200)==R::ACCEPTED && m.state().fault);
        assert(m.submit(make())==R::FAULT_LATCHED);
    }
    MockActuator late;
    ready(late);
    assert(late.submit(make())==R::ACCEPTED);
    assert(late.tick(1,1,61)==R::ACCEPTED);
    assert(late.tick(1,1,60)==R::FAULT_LATCHED && late.state().fault_reason==Fault::Clock);
    MockActuator running; ready(running);
    assert(running.submit(make())==R::ACCEPTED);
    assert(running.tick(1,1,60)==R::ACCEPTED);
    assert(running.stop(80)==R::ACCEPTED && running.events()[3].event==Event::Stop);
    assert(running.events()[4].event==Event::PwmEnd && running.state().digital_low_confirmed);
    // Synthetic independent observation fixture, never assumed from PWM.
    assert(!running.record_observation({2,1,7,70,90}));
    assert(running.record_observation({1,1,7,70,90}));
    assert(!running.record_observation({1,1,8,71,99}));
    assert(running.state().physical_start_ms==70 && running.state().physical_end_ms==90);
    assert(running.state().review_required && !running.state().physical_position_verified);
    MockActuator idle; ready(idle);
    assert(idle.stop(0)==R::ACCEPTED && !idle.state().permit_valid);
    std::cout<<"PASS SIMULATION states/actions/events/duplicate/stop/fault/timeout/stale/review\n";
}
