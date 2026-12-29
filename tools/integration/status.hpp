#pragma once
#include "behavior.hpp"

namespace petfeeder::integration {

enum class FusionSource : uint8_t { Disabled, Vis03Manual, Vis04Standalone };

struct VisionReport {
    system_state::VisionSnapshot raw{};
    FusionSource source = FusionSource::Disabled;
    behavior::Result fusion{};
    bool behavior_valid() const { return fusion.rule_a_valid; }
    behavior::State behavior_state() const { return fusion.rule_a_state; }
    int64_t behavior_timestamp() const { return fusion.timestamp; }
};

// Telemetry only. A missing ACT06 report cannot imply power-off or authorization.
struct ActuatorReport {
    enum class Source : uint8_t { Unavailable, Simulation, Locked };
    Source source = Source::Unavailable;
    bool fault = false;
    bool review_required = false;
    bool digital_low_confirmed = false;
    bool physical_power_off_confirmed = false;
    bool physical_position_verified = false;
    uint64_t session_id = 0;
    uint64_t action_id = 0;
    uint64_t boot_id = 0;
    uint32_t last_ticket = 0;
    uint32_t action_ticket = 0;
    bool recovery_required = false;
};

// Synchronous view over caller-owned, freshness-checked copies from one boot.
// Do not enqueue, persist or pass the references across task boundaries.
struct StatusView {
    const VisionReport &vision;
    const system_state::WeightState &weight;
    const system_state::EnvironmentPairState &environment;
    const network::NetworkState &network;
    const time_service::TimeState &time;
    const onenet::CloudState &cloud;
    const feeding::FeedingState &feeding;
    const dispense::DispenseState &dispense;
    const ActuatorReport &actuator;
    // Nonzero only for an explicit request event supplied by the arbiter.
    uint64_t submitted_id = 0;
    bool feeding_requested() const { return submitted_id != 0; }
    bool result_matches() const {
        return feeding.request_id && feeding.dispense_id &&
               feeding.dispense_id == dispense.request_id;
    }
};

} // namespace petfeeder::integration
