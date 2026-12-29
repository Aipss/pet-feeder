#pragma once
#include "transactions.hpp"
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
    Transactions tx;
    int64_t now{};
    uint64_t correlation{1};
    bool interrupted{};
public:
    Result detail{Result::DISABLED};
    StopReply stop_reply{StopResult::ALREADY_STOPPED};
    explicit Adapter(Port &p,uint64_t boot_id=1):port(p),tx(p,boot_id) {}
    void context(int64_t t,uint64_t feeding_id) { now=t; correlation=feeding_id; }
    Transactions &transactions() { return tx; }
    Snapshot snapshot() const { return tx.snapshot(); }
    Reply query(uint64_t boot,uint32_t ticket) const { return tx.query(boot,ticket); }
    bool project_ack(uint64_t boot,uint32_t ticket,sv::ServoState &gate) const {
        const auto reply=query(boot,ticket);
        if (!reply.record || !reply.record->acknowledged ||
            reply.status==Lookup::TRANSPORT_ERROR) return false;
        gate.last_ticket=ticket;
        gate.last_result=map(reply.record->submission);
        gate.command_time_ms=reply.record->command.requested_at_ms;
        return true;
    }
    dp::Reason command_interruption() const override {
        if (interrupted) return dp::Reason::ExternalStop;
        return port.state().fault ? dp::Reason::ServoFault : dp::Reason::None;
    }
    sv::Result command(sv::Command c,uint32_t &ticket) override {
        const auto snap=snapshot();
        return issue(c,ticket,snap.boot_id,tx.next_id());
    }
    // A caller retrying the SAME logical command supplies the same ID and context.
    sv::Result issue(sv::Command c,uint32_t &ticket,uint64_t boot,uint64_t id) {
        ticket=0;
        Action action;
        switch (c) {
        case sv::Command::StopPwm:
            stop_reply=tx.stop(boot,snapshot().action_ticket,now);
            if (stop_reply.result==StopResult::STALE_SESSION) return map(detail=Result::STALE_SESSION);
            interrupted=true;
            ticket=stop_reply.ticket;
            if (stop_reply.result==StopResult::STOP_UNKNOWN ||
                stop_reply.result==StopResult::TRANSPORT_ERROR)
                return map(detail=Result::FAULT_LATCHED);
            return map(detail=Result::ACCEPTED);
        case sv::Command::MoveClosed: action=Action::FixtureClosed; break;
        case sv::Command::MovePartial: action=Action::FixturePartial; break;
        case sv::Command::MoveOpen: action=Action::FixtureOpen; break;
        default: return map(detail=Result::REJECTED);
        }
        if (interrupted) return map(detail=Result::REJECTED);
        auto response=tx.submit({boot,correlation,id,action,100,now,Source::Dispense});
        ticket=response.ticket;
        return map(detail=response.result);
    }
};
}
