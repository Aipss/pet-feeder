#pragma once
#include "actuator_port.hpp"
#include "dispense/controller.hpp"

namespace act06 {
namespace sv=petfeeder::servo;
namespace dp=petfeeder::dispense;
inline sv::Result map(Result r) {
    switch (r) {
    case Result::ACCEPTED: return sv::Result::Ok;
    case Result::BUSY: return sv::Result::Busy;
    case Result::INVALID: return sv::Result::Invalid;
    case Result::DISABLED: return sv::Result::Disabled;
    case Result::TIMEOUT: case Result::FAULT_LATCHED: return sv::Result::Hardware;
    default: return sv::Result::Rejected;
    }
}

class Adapter final : public dp::Actuator {
    Port &port;
    uint32_t next{};
    int64_t now{};
    uint64_t correlation{};
    bool interrupted{};
public:
    Result detail{Result::DISABLED};
    explicit Adapter(Port &p):port(p) {}
    void context(int64_t t, uint64_t feeding_id) { now=t; correlation=feeding_id; }
    dp::Reason command_interruption() const override {
        if (port.state().fault) return dp::Reason::ServoFault;
        return interrupted ? dp::Reason::ExternalStop : dp::Reason::None;
    }
    sv::Result command(sv::Command c, uint32_t &ticket) override {
        ticket=0;
        Action action;
        switch (c) {
        case sv::Command::StopPwm:
            interrupted=true;
            return map(detail=port.stop(now));
        case sv::Command::MoveClosed: action=Action::FixtureClosed; break;
        case sv::Command::MovePartial: action=Action::FixturePartial; break;
        case sv::Command::MoveOpen: action=Action::FixtureOpen; break;
        default: return map(detail=Result::REJECTED);
        }
        if (interrupted || next==UINT32_MAX) return map(detail=Result::REJECTED);
        detail=port.submit({next+1u,action,100,Source::Dispense,now,port.state().session_id,correlation});
        if (detail==Result::ACCEPTED) ticket=++next;
        return map(detail);
    }
};
}
