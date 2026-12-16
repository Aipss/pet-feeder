#include "dispense_task.hpp"

#include "controller.hpp"
#include "dispense.hpp"
#include "feeding_port.hpp"
#include "dispense_port.hpp"
#include "system_state.hpp"

#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

namespace petfeeder::dispense {
namespace {
portMUX_TYPE inbox_lock = portMUX_INITIALIZER_UNLOCKED;
Inbox inbox;
bool accepting = false;
bool recovery_required = false;
bool recovery_pending = false;
}

class ServoAdapter final : public Actuator {
public:
    uint32_t lease = 0;
    void acquire() { lease = servo::DispensePort::acquire(); }
    void release() { servo::DispensePort::release(lease); lease = 0; }
    bool interrupted() const { return servo::DispensePort::interrupted(lease); }

    Reason command_interruption() const override
    {
        portENTER_CRITICAL(&inbox_lock);
        const bool cancelled = inbox.cancelled();
        portEXIT_CRITICAL(&inbox_lock);
        if (cancelled) return Reason::Cancelled;
        return interrupted() ? Reason::ExternalStop : Reason::None;
    }

    servo::Result command(servo::Command command, uint32_t &ticket) override
    {
        if (command != servo::Command::MoveOpen && command != servo::Command::MovePartial) {
            return servo::DispensePort::request(lease, command, ticket);
        }
        // Serialize the final opening submission with the cancel flag.
        // The servo mailbox never acquires inbox_lock.
        portENTER_CRITICAL(&inbox_lock);
        const auto result = inbox.cancelled() ? servo::Result::Rejected :
                            servo::DispensePort::request(lease, command, ticket);
        portEXIT_CRITICAL(&inbox_lock);
        return result;
    }
};

namespace {
void run(void *)
{
    ServoAdapter adapter;
    Controller controller{true, defaults, adapter};
    system_state::publish_dispense(controller.state());
    portENTER_CRITICAL(&inbox_lock);
    accepting = true;
    portEXIT_CRITICAL(&inbox_lock);

    bool owns_request = false;
    for (;;) {
        Request pending;
        portENTER_CRITICAL(&inbox_lock);
        const bool begin = inbox.take(pending);
        bool cancelled = inbox.cancelled();
        const bool recover = recovery_pending;
        recovery_pending = false;
        portEXIT_CRITICAL(&inbox_lock);

        if (recover) {
            const auto gate = system_state::read_servo();
            controller.clear_fault(esp_timer_get_time() / 1000, gate);
        } else if (begin) {
            owns_request = true;
            if (!cancelled) adapter.acquire();
            const auto weights = system_state::read_weight();
            const auto gate = system_state::read_servo();
            portENTER_CRITICAL(&inbox_lock);
            cancelled = inbox.cancelled();
            portEXIT_CRITICAL(&inbox_lock);
            controller.start(pending, esp_timer_get_time() / 1000, weights, gate,
                             adapter.lease != 0, cancelled);
        } else if (controller.state().active) {
            const auto weights = system_state::read_weight();
            const auto gate = system_state::read_servo();
            const bool interrupted = adapter.interrupted();
            controller.tick(esp_timer_get_time() / 1000, weights, gate, cancelled, interrupted);
        }

        const auto &state = controller.state();
        if (begin || recover || adapter.lease) system_state::publish_dispense(state);
        if (!state.active) {
            if (adapter.lease) {
                adapter.release();
            }
            portENTER_CRITICAL(&inbox_lock);
            recovery_required = state.recovery_required;
            if (owns_request) {
                inbox.finish();
                owns_request = false;
            }
            portEXIT_CRITICAL(&inbox_lock);
        }

        vTaskDelay(pdMS_TO_TICKS(defaults.control_period_ms));
    }
}
}

esp_err_t start()
{
    if (xTaskCreate(run, "dispense", 4096, nullptr, 3, nullptr) == pdPASS) return ESP_OK;
    DispenseState state;
    state.enabled = true;
    state.phase = Phase::Finished;
    state.outcome = Outcome::Fault;
    state.reason = Reason::Task;
    state.recovery_required = true;
    system_state::publish_dispense(state);
    return ESP_ERR_NO_MEM;
}

#if CONFIG_PETFEEDER_FEEDING
Submission FeedingPort::request(Request request)
#else
Submission request(Request request)
#endif
{
    if (!valid_request(defaults, request)) return Submission::Invalid;
    portENTER_CRITICAL(&inbox_lock);
    const auto result = !accepting ? Submission::Disabled :
                        recovery_required ? Submission::FaultLocked : inbox.submit(request);
    portEXIT_CRITICAL(&inbox_lock);
    return result;
}

Submission cancel(uint32_t request_id)
{
    portENTER_CRITICAL(&inbox_lock);
    const auto result = accepting ? inbox.cancel(request_id) : Submission::Disabled;
    portEXIT_CRITICAL(&inbox_lock);
    return result;
}

Submission clear_fault()
{
    portENTER_CRITICAL(&inbox_lock);
    const auto result = !accepting ? Submission::Disabled :
                        inbox.busy() ? Submission::Busy :
                        !recovery_required ? Submission::NoMatch : Submission::Queued;
    if (result == Submission::Queued) recovery_pending = true;
    portEXIT_CRITICAL(&inbox_lock);
    return result;
}
}
