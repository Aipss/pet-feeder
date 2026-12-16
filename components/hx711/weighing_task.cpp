#include "weighing_task.hpp"

#include "board.hpp"
#include "hx711.hpp"
#include "system_state.hpp"

#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "nvs.h"
#include "nvs_flash.h"
#include "sdkconfig.h"

#include <limits>

namespace petfeeder::hx711 {
namespace {
using system_state::CalibrationStatus;
using system_state::WeightError;

constexpr char tag[] = "weighing";
constexpr char nvs_namespace[] = "hx711_cal";
constexpr int64_t capture_timeout_ms = 5000;
constexpr unsigned poll_interval_ms = CONFIG_PETFEEDER_HX711_POLL_MS;
constexpr FilterConfig filter_config{
    .stable_window = CONFIG_PETFEEDER_HX711_STABLE_WINDOW,
    .capture_span_counts = CONFIG_PETFEEDER_HX711_CAPTURE_COUNTS,
    .stable_span_g = CONFIG_PETFEEDER_HX711_STABLE_MG / 1000.0f,
};

struct Request {
    Channel channel = Channel::Bowl;
    Operation operation = Operation::Tare;
    double reference_g = 0.0;
};

struct Scale {
    Scale(Channel channel, int sck, int dout, const char *key)
        : driver(sck, dout), weight(channel, filter_config), key(key) {}

    system_state::WeightChannelState snapshot(int64_t now) const
    {
        auto state = weight.state(now);
        if (capturing) {
            state.weight_valid = false;
            state.stable = false;
            state.weight_g = std::numeric_limits<float>::quiet_NaN();
        }
        return state;
    }

    Hx711 driver;
    WeightChannel weight;
    const char *key;
    bool available = false;
    bool capturing = false;
    Request request;
    int64_t capture_started_ms = 0;
};

QueueHandle_t requests = nullptr;

int64_t now_ms()
{
    return esp_timer_get_time() / 1000;
}

void load(Scale &scale, esp_err_t nvs_init)
{
    nvs_handle_t handle;
    esp_err_t result = nvs_init;
    if (result == ESP_OK) {
        result = nvs_open(nvs_namespace, NVS_READONLY, &handle);
    }

    Calibration calibration;
    size_t length = sizeof(calibration);
    if (result == ESP_OK) {
        result = nvs_get_blob(handle, scale.key, &calibration, &length);
        nvs_close(handle);
    }

    if (result == ESP_OK && length == sizeof(calibration)) {
        scale.weight.restore(&calibration, CalibrationStatus::Invalid);
    } else {
        auto status = CalibrationStatus::StorageError;
        if (result == ESP_ERR_NVS_NOT_FOUND) {
            status = CalibrationStatus::Missing;
        } else if (result == ESP_OK || result == ESP_ERR_NVS_INVALID_LENGTH ||
                   result == ESP_ERR_NVS_TYPE_MISMATCH) {
            status = CalibrationStatus::Invalid;
        }
        scale.weight.restore(nullptr, status);
        if (status == CalibrationStatus::StorageError) {
            ESP_LOGW(tag, "%s NVS load: %s", scale.key, esp_err_to_name(result));
        }
    }
}

esp_err_t save(const char *key, const Calibration &calibration)
{
    nvs_handle_t handle;
    auto result = nvs_open(nvs_namespace, NVS_READWRITE, &handle);
    if (result != ESP_OK) {
        return result;
    }
    result = nvs_set_blob(handle, key, &calibration, sizeof(calibration));
    if (result == ESP_OK) {
        result = nvs_commit(handle);
    }
    nvs_close(handle);
    return result;
}

void init(Scale &scale, esp_err_t nvs_init)
{
    load(scale, nvs_init);
    const auto result = scale.driver.init(now_ms());
    scale.available = result == ESP_OK;
    if (!scale.available) {
        scale.weight.fail(WeightError::Gpio);
        ESP_LOGE(tag, "%s GPIO init: %s", scale.key, esp_err_to_name(result));
    }
}

void capture(Scale &scale, const Request &command, int64_t now)
{
    if (!scale.available || scale.capturing ||
        (command.operation == Operation::Calibrate && !scale.weight.has_tare_reference())) {
        ESP_LOGW(tag, "%s request rejected: unavailable, busy, or tare required", scale.key);
        return;
    }
    scale.request = command;
    scale.capture_started_ms = now;
    scale.capturing = true;
    scale.weight.reset_filter();
}

void poll(Scale &scale, int64_t now)
{
    if (!scale.available) {
        return;
    }

    int32_t adc;
    switch (scale.driver.poll(now, adc)) {
    case ReadResult::Waiting:
        break;
    case ReadResult::Sample:
        scale.weight.sample(adc, now);
        break;
    case ReadResult::Timeout:
        scale.weight.fail(WeightError::Timeout);
        break;
    case ReadResult::ProtocolError:
        scale.weight.fail(WeightError::Protocol);
        break;
    }
}

void finish_capture(Scale &scale, int64_t now)
{
    if (!scale.capturing) {
        return;
    }
    if (now - scale.capture_started_ms >= capture_timeout_ms) {
        scale.capturing = false;
        ESP_LOGW(tag, "%s capture expired: unstable, missing, or insufficient load change",
                 scale.key);
        return;
    }

    Calibration calibration;
    const bool tare = scale.request.operation == Operation::Tare;
    const bool ready = tare ? scale.weight.propose_tare(now, calibration)
                            : scale.weight.propose_calibration(scale.request.reference_g, now,
                                                               calibration);
    if (!ready) {
        return;
    }

    scale.capturing = false;
    const auto result = save(scale.key, calibration);
    if (result == ESP_OK) {
        scale.weight.apply_calibration(calibration, tare);
        ESP_LOGI(tag, "%s %s saved: tare=%ld counts, scale=%.6g counts/g",
                 scale.key, tare ? "tare" : "calibration", static_cast<long>(calibration.tare_offset),
                 calibration.counts_per_gram);
    } else {
        ESP_LOGE(tag, "%s save failed: %s", scale.key, esp_err_to_name(result));
    }
}

void run(void *)
{
    const auto nvs_init = nvs_flash_init();
    Scale bowl{Channel::Bowl, board::BOWL_HX711_SCK, board::BOWL_HX711_DOUT, "bowl"};
    Scale hopper{Channel::Hopper, board::HOPPER_HX711_SCK, board::HOPPER_HX711_DOUT, "hopper"};
    init(bowl, nvs_init);
    init(hopper, nvs_init);

    constexpr TickType_t poll_ticks = (poll_interval_ms * configTICK_RATE_HZ + 999) / 1000;
    for (;;) {
        Request command;
        if (xQueueReceive(requests, &command, poll_ticks) == pdTRUE) {
            capture(command.channel == Channel::Bowl ? bowl : hopper, command, now_ms());
        }
        const auto now = now_ms();
        poll(bowl, now);
        poll(hopper, now);
        system_state::publish_weight({bowl.snapshot(now), hopper.snapshot(now)});
        finish_capture(bowl, now);
        finish_capture(hopper, now_ms());
        const auto published_ms = now_ms();
        system_state::publish_weight({bowl.snapshot(published_ms), hopper.snapshot(published_ms)});
    }
}
}

esp_err_t start()
{
    if (requests) {
        return ESP_ERR_INVALID_STATE;
    }

    requests = xQueueCreate(4, sizeof(Request));
    if (requests && xTaskCreate(run, "weighing", 4096, nullptr, 3, nullptr) == pdPASS) {
        return ESP_OK;
    }

    if (requests) {
        vQueueDelete(requests);
        requests = nullptr;
    }
    system_state::WeightState state;
    state.bowl.error = state.hopper.error = WeightError::TaskUnavailable;
    system_state::publish_weight(state);
    return ESP_ERR_NO_MEM;
}

esp_err_t request(Channel channel, Operation operation, double reference_g)
{
    if ((channel != Channel::Bowl && channel != Channel::Hopper) ||
        (operation != Operation::Tare && operation != Operation::Calibrate) ||
        (operation == Operation::Calibrate && !valid_reference_mass(reference_g))) {
        return ESP_ERR_INVALID_ARG;
    }
    if (!requests) {
        return ESP_ERR_INVALID_STATE;
    }

    const Request command{channel, operation, reference_g};
    return xQueueSend(requests, &command, 0) == pdTRUE ? ESP_OK : ESP_ERR_TIMEOUT;
}
}
