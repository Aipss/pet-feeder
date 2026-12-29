#pragma once
#ifdef ESP_PLATFORM
#error "The ACT06 host model is excluded from firmware"
#endif
#include "status.hpp"
#include "transactions.hpp"

namespace petfeeder::integration {
inline ActuatorReport observe_act06(const act06::Snapshot &snapshot) {
    using Source = ActuatorReport::Source;
    const auto &s = snapshot.state;
    return {s.mode == act06::Mode::SIMULATION ? Source::Simulation : Source::Locked,
            s.fault || s.hard_fault, s.review_required, s.digital_low_confirmed,
            s.physical_power_off_confirmed, s.physical_position_verified,
            s.session_id, s.last_id, snapshot.boot_id, snapshot.last_ticket,
            snapshot.action_ticket, snapshot.recovery_required};
}
} // namespace petfeeder::integration
