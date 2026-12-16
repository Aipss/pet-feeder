#include "feeding_task.hpp"

#include "controller.hpp"
#include "dispense.hpp"
#include "feeding.hpp"
#include "feeding_port.hpp"

#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "nvs.h"
#include "nvs_flash.h"

namespace petfeeder::feeding {
namespace {
portMUX_TYPE queue_lock = portMUX_INITIALIZER_UNLOCKED;

struct AdminRequest {
    Admin action = Admin::AutoOff;
    uint32_t count = 0;
    uint32_t audited_mg = 0;
};

ClockProvider clock_provider = nullptr;
Request pending_request;
AdminRequest pending_admin;
uint64_t current_id = 0;
bool ready = false;
bool working = false;
bool active = false;
bool has_request = false;
bool has_admin = false;
bool cancelled = false;

class NvsStore final : public Store {
public:
    LedgerStatus load(Ledger &ledger) override
    {
        if (nvs_flash_init() != ESP_OK) return LedgerStatus::IoError;
        nvs_handle_t handle;
        auto result = nvs_open("feeding", NVS_READONLY, &handle);
        if (result == ESP_ERR_NVS_NOT_FOUND) return LedgerStatus::Missing;
        if (result != ESP_OK) return LedgerStatus::IoError;
        size_t length = sizeof(ledger);
        result = nvs_get_blob(handle, "ledger", &ledger, &length);
        nvs_close(handle);
        if (result == ESP_OK) return length == sizeof(ledger) ? LedgerStatus::Valid :
                                                               LedgerStatus::Invalid;
        if (result == ESP_ERR_NVS_NOT_FOUND || result == ESP_ERR_NVS_TYPE_MISMATCH ||
            result == ESP_ERR_NVS_INVALID_LENGTH) return LedgerStatus::Invalid;
        return LedgerStatus::IoError;
    }

    bool save(const Ledger &ledger) override
    {
        nvs_handle_t handle;
        if (nvs_open("feeding", NVS_READWRITE, &handle) != ESP_OK) return false;
        auto result = nvs_set_blob(handle, "ledger", &ledger, sizeof(ledger));
        if (result == ESP_OK) result = nvs_commit(handle);
        nvs_close(handle);
        return result == ESP_OK;
    }
};

int64_t now_ms()
{
    return esp_timer_get_time() / 1000;
}

bool cancellation_pending(uint64_t id)
{
    return (current_id == id && cancelled) ||
           (has_admin && (pending_admin.action == Admin::RevokeHardware ||
                          ((id >> 63) && pending_admin.action == Admin::AutoOff)));
}

Inputs read_inputs(ClockProvider provider)
{
    Inputs i;
    i.vision = system_state::read_vision();
    i.weight = system_state::read_weight();
    i.gate = system_state::read_servo();
    i.dispense = system_state::read_dispense();
    i.time.trusted = provider && provider(i.time.utc_seconds);
    i.time.mono_ms = now_ms();
    return i;
}

bool perform(Controller &controller, const AdminRequest &admin, const Inputs &i)
{
    switch (admin.action) {
    case Admin::ConfirmHardware: controller.confirm_hardware(true); return true;
    case Admin::RevokeHardware: controller.confirm_hardware(false); return true;
    case Admin::AutoOn: controller.set_auto(true); return controller.state().auto_enabled;
    case Admin::AutoOff: controller.set_auto(false); return true;
    case Admin::Commission: return controller.commission(i, admin.count, admin.audited_mg);
    case Admin::Recover: return controller.recover(i, admin.audited_mg);
    }
    return false;
}
}

class DispenseAdapter final : public Dispense {
public:
    ClockProvider admission_provider = nullptr;
    int64_t admission_utc = 0;

    dispense::Submission submit(dispense::Request request, uint64_t feeding_id) override
    {
        int64_t utc = 0;
        const bool time_still_valid = admission_provider && admission_provider(utc) &&
                                      utc >= admission_utc && utc / 86400 == admission_utc / 86400;
        // Lock order only flows from the feeding inbox to the dispense inbox.
        portENTER_CRITICAL(&queue_lock);
        auto result = dispense::Submission::Invalid;
        if (cancellation_pending(feeding_id)) {
            result = dispense::Submission::NoMatch;
        } else if (time_still_valid && clock_provider == admission_provider) {
            result = dispense::FeedingPort::request(request);
        }
        portEXIT_CRITICAL(&queue_lock);
        return result;
    }
    void cancel(uint32_t id) override { dispense::cancel(id); }
    bool cancellation_requested(uint64_t id) const override
    {
        portENTER_CRITICAL(&queue_lock);
        const auto result = cancellation_pending(id);
        portEXIT_CRITICAL(&queue_lock);
        return result;
    }
};

namespace {
void run(void *)
{
    NvsStore store;
    DispenseAdapter adapter;
    Controller controller{true, defaults, store, adapter};
    controller.start();
    uint32_t admin_updates = 0;
    bool last_admin_ok = false;
    for (;;) {
        portENTER_CRITICAL(&queue_lock);
        working = true;
        const auto provider = clock_provider;
        const auto request = pending_request;
        const auto admin = pending_admin;
        const bool take_request = has_request;
        const bool take_admin = has_admin;
        has_request = has_admin = false;
        const bool cancel_now = cancelled;
        portEXIT_CRITICAL(&queue_lock);

        const auto i = read_inputs(provider);
        if (take_admin) {
            last_admin_ok = perform(controller, admin, i);
            ++admin_updates;
        }
        adapter.admission_provider = provider;
        adapter.admission_utc = i.time.utc_seconds;
        controller.tick(i, take_request ? &request : nullptr, cancel_now);
        auto state = controller.state();
        state.admin_updates = admin_updates;
        state.last_admin_ok = last_admin_ok;
        portENTER_CRITICAL(&queue_lock);
        active = state.active;
        current_id = active ? state.request_id : 0;
        if (!active) cancelled = false;
        ready = true;
        working = false;
        portEXIT_CRITICAL(&queue_lock);
        system_state::publish_feeding(state);
        vTaskDelay(pdMS_TO_TICKS(defaults.control_period_ms));
    }
}
}

esp_err_t start()
{
    if (xTaskCreate(run, "feeding", 4096, nullptr, 3, nullptr) == pdPASS) return ESP_OK;
    FeedingState state;
    state.enabled = true;
    state.phase = Phase::Recovery;
    state.fault_locked = true;
    state.block = Block::Recovery;
    system_state::publish_feeding(state);
    return ESP_ERR_NO_MEM;
}

Submit request(Request request)
{
    if (!valid_external_request(request, now_ms())) return Submit::Invalid;
    portENTER_CRITICAL(&queue_lock);
    auto result = Submit::Disabled;
    if (ready) {
        if (request.id == current_id) result = Submit::Duplicate;
        else if (active || working || has_request || has_admin) result = Submit::Busy;
        else {
            pending_request = request;
            current_id = request.id;
            has_request = true;
            result = Submit::Queued;
        }
    }
    portEXIT_CRITICAL(&queue_lock);
    return result;
}

Submit cancel(uint64_t id)
{
    portENTER_CRITICAL(&queue_lock);
    auto result = Submit::Disabled;
    if (ready) {
        result = id && id == current_id ? Submit::Queued : Submit::NoMatch;
        if (result == Submit::Queued) cancelled = true;
    }
    portEXIT_CRITICAL(&queue_lock);
    return result;
}

Submit administer(Admin action, uint32_t count, uint32_t audited_mg)
{
    if (action > Admin::Recover) return Submit::Invalid;
    portENTER_CRITICAL(&queue_lock);
    auto result = Submit::Disabled;
    const bool stop = action == Admin::RevokeHardware || action == Admin::AutoOff;
    if (ready) {
        if (has_admin || (!stop && (active || working || has_request))) result = Submit::Busy;
        else {
            pending_admin = {action, count, audited_mg};
            has_admin = true;
            if (action == Admin::RevokeHardware && current_id) cancelled = true;
            result = Submit::Queued;
        }
    }
    portEXIT_CRITICAL(&queue_lock);
    return result;
}

void install_clock(ClockProvider provider)
{
    portENTER_CRITICAL(&queue_lock);
    clock_provider = provider;
    portEXIT_CRITICAL(&queue_lock);
}
}
