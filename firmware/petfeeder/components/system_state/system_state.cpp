#include "system_state.hpp"

#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "sdkconfig.h"

namespace petfeeder::system_state {
namespace {
portMUX_TYPE state_lock = portMUX_INITIALIZER_UNLOCKED;
VisionStateTracker tracker;
VisionSnapshot snapshot;
portMUX_TYPE weight_lock = portMUX_INITIALIZER_UNLOCKED;
WeightState weight_snapshot;
portMUX_TYPE environment_lock = portMUX_INITIALIZER_UNLOCKED;
EnvironmentState environment_snapshot;
EnvironmentPairState environment_pair_snapshot;
portMUX_TYPE servo_lock = portMUX_INITIALIZER_UNLOCKED;
servo::ServoState servo_snapshot;
portMUX_TYPE dispense_lock = portMUX_INITIALIZER_UNLOCKED;
dispense::DispenseState dispense_snapshot;
portMUX_TYPE feeding_lock = portMUX_INITIALIZER_UNLOCKED;
feeding::FeedingState feeding_snapshot;
portMUX_TYPE network_lock = portMUX_INITIALIZER_UNLOCKED;
network::NetworkState network_snapshot;
portMUX_TYPE cloud_lock = portMUX_INITIALIZER_UNLOCKED;
onenet::CloudState cloud_snapshot;
}

void publish_vision(RoiFrameResult roi, uint32_t frame_id, int64_t captured_ms,
                    int64_t inference_completed_ms)
{
    portENTER_CRITICAL(&state_lock);
    const int64_t now_ms = esp_timer_get_time() / 1000;
    const auto state = tracker.update(roi, frame_id, captured_ms, now_ms);
    if (state.has_frame &&
        (!snapshot.vision.has_frame || state.frame_id != snapshot.vision.frame_id)) {
        snapshot = {state, captured_ms, inference_completed_ms, now_ms};
    } else {
        snapshot.vision = state;
    }
    portEXIT_CRITICAL(&state_lock);
}

void invalidate_vision(VisionReason reason)
{
    portENTER_CRITICAL(&state_lock);
    snapshot = {tracker.invalidate(reason), -1, -1, esp_timer_get_time() / 1000};
    portEXIT_CRITICAL(&state_lock);
}

VisionSnapshot read_vision()
{
    portENTER_CRITICAL(&state_lock);
    snapshot.vision = tracker.tick(esp_timer_get_time() / 1000);
    const auto copy = snapshot;
    portEXIT_CRITICAL(&state_lock);
    return copy;
}

void publish_weight(const WeightState &state)
{
    portENTER_CRITICAL(&weight_lock);
    weight_snapshot = state;
    portEXIT_CRITICAL(&weight_lock);
}

WeightState read_weight()
{
    portENTER_CRITICAL(&weight_lock);
    auto copy = weight_snapshot;
    portEXIT_CRITICAL(&weight_lock);
    const auto now_ms = esp_timer_get_time() / 1000;
    expire_weight_sample(copy.bowl, now_ms);
    expire_weight_sample(copy.hopper, now_ms);
    return copy;
}

void publish_environment(const EnvironmentState &state)
{
    portENTER_CRITICAL(&environment_lock);
    environment_snapshot = state;
    portEXIT_CRITICAL(&environment_lock);
}

void publish_environment_pair(const EnvironmentPairState &state)
{
    portENTER_CRITICAL(&environment_lock);
    environment_pair_snapshot = state;
    portEXIT_CRITICAL(&environment_lock);
}

EnvironmentPairState read_environment_pair()
{
    portENTER_CRITICAL(&environment_lock);
    auto copy = environment_pair_snapshot;
    portEXIT_CRITICAL(&environment_lock);
#if CONFIG_PETFEEDER_UART_ENVIRONMENT
    const auto now_ms = esp_timer_get_time() / 1000;
    expire_environment(copy.room, now_ms, CONFIG_PETFEEDER_UART_ENV_STALE_MS);
    expire_environment(copy.tank, now_ms, CONFIG_PETFEEDER_UART_ENV_STALE_MS);
#endif
    return copy;
}

EnvironmentState read_environment()
{
#if CONFIG_PETFEEDER_UART_ENVIRONMENT
    return read_environment_pair().room;
#else
    portENTER_CRITICAL(&environment_lock);
    auto copy = environment_snapshot;
    portEXIT_CRITICAL(&environment_lock);
#if CONFIG_PETFEEDER_SHT40
    expire_environment(copy, esp_timer_get_time() / 1000, CONFIG_PETFEEDER_ENV_STALE_MS);
#endif
    return copy;
#endif
}

void publish_servo(const servo::ServoState &state)
{
    portENTER_CRITICAL(&servo_lock);
    servo_snapshot = state;
    portEXIT_CRITICAL(&servo_lock);
}

servo::ServoState read_servo()
{
    portENTER_CRITICAL(&servo_lock);
    const auto copy = servo_snapshot;
    portEXIT_CRITICAL(&servo_lock);
    return copy;
}

void publish_dispense(const dispense::DispenseState &state)
{
    portENTER_CRITICAL(&dispense_lock);
    dispense_snapshot = state;
    portEXIT_CRITICAL(&dispense_lock);
}

dispense::DispenseState read_dispense()
{
    portENTER_CRITICAL(&dispense_lock);
    const auto copy = dispense_snapshot;
    portEXIT_CRITICAL(&dispense_lock);
    return copy;
}

void publish_feeding(const feeding::FeedingState &state)
{
    portENTER_CRITICAL(&feeding_lock);
    feeding_snapshot = state;
    portEXIT_CRITICAL(&feeding_lock);
}

feeding::FeedingState read_feeding()
{
    portENTER_CRITICAL(&feeding_lock);
    const auto copy = feeding_snapshot;
    portEXIT_CRITICAL(&feeding_lock);
    return copy;
}

void publish_network(const network::NetworkState &state)
{
    portENTER_CRITICAL(&network_lock);
    network_snapshot = state;
    portEXIT_CRITICAL(&network_lock);
}

network::NetworkState read_network()
{
    portENTER_CRITICAL(&network_lock);
    const auto copy = network_snapshot;
    portEXIT_CRITICAL(&network_lock);
    return copy;
}

#if !CONFIG_PETFEEDER_TIME_SERVICE
time_service::TimeState read_time()
{
    return {};
}
#endif

void publish_cloud(const onenet::CloudState &state)
{
    portENTER_CRITICAL(&cloud_lock);
    cloud_snapshot = state;
    portEXIT_CRITICAL(&cloud_lock);
}

onenet::CloudState read_cloud()
{
    portENTER_CRITICAL(&cloud_lock);
    const auto copy = cloud_snapshot;
    portEXIT_CRITICAL(&cloud_lock);
    return copy;
}
}
