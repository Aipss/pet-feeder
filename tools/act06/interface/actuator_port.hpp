#pragma once
#include <cstdint>
#include <optional>
#include <vector>

namespace act06 {
enum class Mode { SIMULATION, REAL_LOCKED, REAL_AUTHORIZED };
enum class Phase { Uninitialized, Disabled, AwaitPermit, Ready, Running, Fault, Review };
enum class Action { NEUTRAL_CANDIDATE, FORWARD, REVERSE, STOP, QUERY,
                    FixtureClosed, FixturePartial, FixtureOpen };
enum class Source { Operator, Dispense, Test };
enum class Result { ACCEPTED, REJECTED, BUSY, INVALID, DISABLED, NOT_AUTHORIZED,
                    FAULT_LATCHED, CALIBRATION_REQUIRED, REVIEW_REQUIRED, TIMEOUT, CONFLICT, STALE_SESSION, EXPIRED, EXHAUSTED };
enum class Event { Accepted, EnableRequested, PwmStart, PwmEnd, DisableRequested,
                   DigitalLow, Finished, Fault, Stop, Timeout, PhysicalStart, PhysicalEnd };
enum class Fault { None, Timeout, Disconnect, Clock };
struct Request {
    uint64_t request_id{};
    Action action{Action::QUERY};
    uint32_t duration_ms{};
    Source source{Source::Operator};
    int64_t requested_at_ms{};
    uint64_t session_id{}, correlation_id{}, boot_id{};
    uint32_t ticket{};
};
struct Trace {
    Event event;
    int64_t ms;
    uint64_t session_id, request_id, correlation_id;
    Mode backend;
    uint64_t event_seq, boot_id;
    uint32_t ticket;
};
// Separately sourced observations. Never synthesized from the command clock.
struct PhysicalObservation {
    uint64_t session_id, request_id, evidence_id;
    int64_t start_ms, end_ms;
    Mode backend{Mode::SIMULATION};
};
struct State {
    Mode mode{Mode::REAL_LOCKED};
    Phase phase{Phase::Uninitialized};
    bool fault{}, hard_fault{}, review_required{}, permit_valid{}, action_used{}, calibrated{};
    Fault fault_reason{Fault::None};
    bool can_accept_next_action{};
    Result next_action_block_reason{Result::DISABLED};
    bool power_enable_requested{}, digital_low_confirmed{}, rail_observable{}, physical_power_off_confirmed{};
    std::optional<bool> gpio1_commanded, gpio1_readback;
    std::optional<double> actual_rail_voltage;
    std::optional<int64_t> physical_start_ms, physical_end_ms;
    bool motion_estimated_complete{}, physical_position_verified{}, rail_voltage_valid{};
    std::optional<bool> physical_motion_observed;
    uint64_t session_id{}, last_id{}, physical_evidence_id{};
    uint32_t candidate_us{};
};

// Host-only model. No implementation of a real enable or authorization path.
class Port {
    friend class Transactions;
    void reset_model(bool inhibit) {
        const auto mode=s.mode;
        s=State{};
        s.mode=mode;
        active={};
        pwm=false;
        clock_ms=0;
        if (inhibit) {
            s.review_required=s.fault=s.hard_fault=true;
            s.fault_reason=Fault::Disconnect;
            phase(Phase::Fault,Result::FAULT_LATCHED);
        }
    }
    State s;
    Request active{};
    std::vector<Trace> log;
    int64_t clock_ms{};
    bool pwm{};
    void emit(Event e, int64_t t) {
        log.push_back({e,t,active.session_id,active.request_id,active.correlation_id,s.mode,log.size()+1,
                       active.boot_id,active.ticket});
    }
    void phase(Phase p, Result why) {
        s.phase=p;
        s.can_accept_next_action=p==Phase::Ready;
        s.next_action_block_reason=why;
    }
    void end(int64_t now, Fault fault, bool stopped) {
        if (now>clock_ms) clock_ms=now;
        if (pwm) emit(Event::PwmEnd,now);
        pwm=false;
        s.power_enable_requested=false;
        s.gpio1_commanded=false;
        emit(Event::DisableRequested,now);
        if (fault==Fault::Disconnect) {
            s.gpio1_readback.reset();
            s.digital_low_confirmed=false;
        } else {
            s.gpio1_readback=false;
            s.digital_low_confirmed=true;
            emit(Event::DigitalLow,now);
        }
        s.review_required=true;
        s.motion_estimated_complete=!stopped && fault==Fault::None;
        if (fault!=Fault::None) {
            s.fault=s.hard_fault=true;
            s.fault_reason=fault;
            if (fault==Fault::Timeout) emit(Event::Timeout,now);
            emit(Event::Fault,now);
            phase(Phase::Fault,Result::FAULT_LATCHED);
        } else {
            phase(Phase::Review,Result::REVIEW_REQUIRED);
        }
        emit(Event::Finished,now);
    }
public:
    explicit Port(Mode mode=Mode::REAL_LOCKED) {
        if (mode==Mode::SIMULATION) s.mode=mode;
    }
    const State &state() const { return s; }
    const std::vector<Trace> &events() const { return log; }
    void initialize() {
        if (s.phase==Phase::Uninitialized) phase(Phase::Disabled,Result::DISABLED);
    }
    void enable_requests() {
        if (s.phase==Phase::Disabled) phase(Phase::AwaitPermit,Result::NOT_AUTHORIZED);
    }
    bool grant_simulation(uint64_t session, bool position_fixture=false) {
        if (s.mode!=Mode::SIMULATION || session<=s.session_id ||
            (s.phase!=Phase::AwaitPermit && s.phase!=Phase::Review)) return false;
        s.session_id=session;
        s.calibrated=position_fixture;
        s.review_required=s.action_used=false;
        s.permit_valid=true;
        phase(Phase::Ready,Result::ACCEPTED);
        return true;
    }
    bool record_observation(PhysicalObservation o) {
        if (s.mode!=Mode::SIMULATION || o.backend!=s.mode || !s.action_used || !s.review_required || s.physical_evidence_id ||
            o.session_id!=active.session_id || o.request_id!=active.request_id ||
            !o.evidence_id || o.start_ms<0 || o.end_ms<o.start_ms) return false;
        s.physical_motion_observed=true;
        s.physical_evidence_id=o.evidence_id;
        s.physical_start_ms=o.start_ms;
        s.physical_end_ms=o.end_ms;
        emit(Event::PhysicalStart,o.start_ms);
        emit(Event::PhysicalEnd,o.end_ms);
        return true;
    }
    Result stop(int64_t now) {
        if (s.phase==Phase::Running) {
            if (now<clock_ms) now=clock_ms;
            emit(Event::Stop,now);
            end(now,Fault::None,true);
        } else if (s.phase==Phase::Ready) {
            s.permit_valid=false;
            phase(Phase::AwaitPermit,Result::NOT_AUTHORIZED);
        }
        return Result::ACCEPTED;
    }
    Result submit(Request q) {
        if (q.action==Action::STOP) return stop(q.requested_at_ms);
        if (q.action==Action::QUERY) return Result::ACCEPTED;
        if (s.fault) return Result::FAULT_LATCHED;
        if (s.phase==Phase::Running) return Result::BUSY;
        if (s.review_required) return Result::REVIEW_REQUIRED;
        switch (q.action) {
        case Action::FixtureOpen: case Action::FixturePartial: case Action::FixtureClosed:
            if (!s.calibrated || s.mode!=Mode::SIMULATION) return Result::CALIBRATION_REQUIRED;
            break;
        case Action::NEUTRAL_CANDIDATE: case Action::FORWARD: case Action::REVERSE: break;
        default: return Result::INVALID;
        }
        if (s.phase==Phase::Uninitialized || s.phase==Phase::Disabled) return Result::DISABLED;
        if (s.mode!=Mode::SIMULATION || !s.permit_valid || q.session_id!=s.session_id)
            return Result::NOT_AUTHORIZED;
        if (!q.request_id || q.duration_ms!=100 || q.requested_at_ms<clock_ms) return Result::INVALID;
        if (q.request_id<=s.last_id) return Result::REJECTED;
        active=q;
        clock_ms=q.requested_at_ms;
        s.last_id=q.request_id;
        s.physical_motion_observed.reset();
        s.physical_start_ms.reset();
        s.physical_end_ms.reset();
        s.physical_evidence_id=0;
        s.permit_valid=false;
        s.action_used=true;
        s.candidate_us=q.action==Action::NEUTRAL_CANDIDATE ? 1500 : 0;
        s.digital_low_confirmed=s.motion_estimated_complete=false;
        s.gpio1_readback.reset();
        s.gpio1_commanded=s.power_enable_requested=true;
        phase(Phase::Running,Result::BUSY);
        emit(Event::Accepted,clock_ms);
        emit(Event::EnableRequested,clock_ms);
        return Result::ACCEPTED;
    }
    Result tick(uint64_t session, uint64_t id, int64_t now, bool link=true) {
        if (s.phase!=Phase::Running || session!=active.session_id || id!=active.request_id)
            return Result::REJECTED;
        if (now<clock_ms || !link) {
            end(now<clock_ms?clock_ms:now,link?Fault::Clock:Fault::Disconnect,false);
            return Result::FAULT_LATCHED;
        }
        clock_ms=now;
        auto elapsed=now-active.requested_at_ms;
        if (elapsed>=185) {
            end(now,Fault::Timeout,false);
            return Result::TIMEOUT;
        }
        if (elapsed>=60 && !pwm) {
            pwm=true;
            emit(Event::PwmStart,active.requested_at_ms+60);
        }
        if (elapsed>=160) end(active.requested_at_ms+160,Fault::None,false);
        return Result::ACCEPTED;
    }
};
struct MockActuator final : Port {
    MockActuator():Port(Mode::SIMULATION) {}
};
}
