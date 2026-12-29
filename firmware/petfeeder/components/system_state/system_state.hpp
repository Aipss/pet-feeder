#pragma once

#include "cloud_state.hpp"
#include "connectivity_state.hpp"
#include "dispense_state.hpp"
#include "environment_state.hpp"
#include "feeding_state.hpp"
#include "servo_state.hpp"
#include "vision_state.hpp"
#include "weight_state.hpp"

namespace petfeeder::system_state {

struct VisionSnapshot {
    VisionState vision;
    int64_t captured_ms = -1;
    int64_t inference_completed_ms = -1;
    int64_t published_ms = -1;
};

// Single writer. Readers call read_vision() from task context for a fresh copy.
void publish_vision(RoiFrameResult roi, uint32_t frame_id, int64_t captured_ms,
                    int64_t inference_completed_ms);
void invalidate_vision(VisionReason reason);
VisionSnapshot read_vision();

// Single writer from the weighing task. Readers receive a freshness-checked copy.
void publish_weight(const WeightState &state);
WeightState read_weight();

void publish_environment(const EnvironmentState &state);
EnvironmentState read_environment();
void publish_environment_pair(const EnvironmentPairState &state);
EnvironmentPairState read_environment_pair();

void publish_servo(const servo::ServoState &state);
servo::ServoState read_servo();

void publish_dispense(const dispense::DispenseState &state);
dispense::DispenseState read_dispense();

void publish_feeding(const feeding::FeedingState &state);
feeding::FeedingState read_feeding();

void publish_network(const network::NetworkState &state);
network::NetworkState read_network();
time_service::TimeState read_time();

void publish_cloud(const onenet::CloudState &state);
onenet::CloudState read_cloud();

}
