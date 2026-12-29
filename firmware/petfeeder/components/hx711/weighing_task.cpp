#ifdef PF_H05_B
#include "bench_usb.hpp"
#endif
#include "weighing_task.hpp"
#include "sense_diag.hpp"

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
#if CONFIG_PETFEEDER_HX_CAL
#include "calibration_record.hpp"
#include "weight_input.hpp"
#if !CONFIG_PETFEEDER_HX_RAW || (!CONFIG_PF_R2_USB && !CONFIG_ESP_CONSOLE_SECONDARY_USB_SERIAL_JTAG)
#error "H04-B requires raw HX and USB Serial/JTAG secondary console"
#endif
#include "raw.hpp"
#if CONFIG_PF_R2_USB
#include "usb_r2.hpp"
#else
#include "hal/usb_serial_jtag_ll.h"
#endif
#endif

namespace petfeeder::hx711 {
namespace {
using system_state::CalibrationStatus;
using system_state::WeightError;

constexpr char tag[] = "weighing";
#if CONFIG_PETFEEDER_HX_CAL
constexpr char nvs_namespace[] = "hx_deploy_f";
using Stored = Record;
constexpr FilterConfig filter_config{};
#else
constexpr char nvs_namespace[] = "hx711_cal";
using Stored = Calibration;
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

#endif
struct Scale {
    Scale(Channel channel, int sck, int dout, const char *key)
        : driver(sck, dout), weight(channel, filter_config), key(key), id(channel) {}

    system_state::WeightChannelState snapshot(int64_t now) const
    {
        auto state = weight.state(now);
#if !CONFIG_PETFEEDER_HX_CAL
        if (capturing) {
            state.weight_valid = false;
            state.stable = false;
            state.weight_g = std::numeric_limits<float>::quiet_NaN();
        }
#endif
        return state;
    }

    Hx711 driver;
    WeightChannel weight;
    const char *key;
    Channel id;
    bool available = false;
#if CONFIG_PETFEEDER_HX_CAL
    RawStats stats{};
#else
    bool capturing = false;
    Request request;
    int64_t capture_started_ms = 0;
#endif
};

#if !CONFIG_PETFEEDER_HX_CAL
QueueHandle_t requests = nullptr;
#endif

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

    Stored calibration;
    size_t length = sizeof(calibration);
    if (result == ESP_OK) {
        result = nvs_get_blob(handle, scale.key, &calibration, &length);
        nvs_close(handle);
    }

    if (result == ESP_OK && length == sizeof(calibration)) {
#if CONFIG_PETFEEDER_HX_CAL
#if CONFIG_PETFEEDER_SENSE_IOT
        // Do not silently accept another scale's calibration generation.
        if (calibration.revision != (scale.id == Channel::Hopper ? 7u : 12u)) {
            ESP_LOGE(tag, "%s unexpected revision %lu", scale.key, (unsigned long)calibration.revision);
            scale.weight.restore(nullptr, CalibrationStatus::Invalid);
            return;
        }
#endif
        if (calibration.install(scale.weight, scale.id, true, false)) return;
        scale.weight.restore(nullptr, CalibrationStatus::Invalid);
#else
        scale.weight.restore(&calibration, CalibrationStatus::Invalid);
#endif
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
#if CONFIG_PETFEEDER_HX_CAL
    scale.weight.set_revision(0);
    ESP_LOGW(tag, "%s missing or invalid deployment record, calibration required", scale.key);
#endif
}

#if !CONFIG_PETFEEDER_SENSE_IOT
esp_err_t save(const char *key, const Stored &calibration)
{
    nvs_handle_t handle;
    auto result = nvs_open(nvs_namespace, NVS_READWRITE, &handle);
    if (result != ESP_OK) {
        return result;
    }
#if CONFIG_PETFEEDER_HX_CAL
    result = save_verified(calibration, ESP_ERR_INVALID_RESPONSE,
        [&] { return nvs_set_blob(handle, key, &calibration, sizeof(calibration)); },
        [&] { return nvs_commit(handle); },
        [&](Record &check, size_t &size) { return nvs_get_blob(handle, key, &check, &size); });
#else
    result = nvs_set_blob(handle, key, &calibration, sizeof(calibration));
    if (result == ESP_OK) result = nvs_commit(handle);
#endif
    nvs_close(handle);
    return result;
}

#endif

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

#if !CONFIG_PETFEEDER_HX_CAL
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

#endif
void poll(Scale &scale, int64_t now)
{
    if (!scale.available) {
        return;
    }

    int32_t adc = 0;
    const auto result = scale.driver.poll(now, adc);
#if CONFIG_PETFEEDER_HX_CAL
    scale.stats.update(result, adc, esp_timer_get_time());
#endif
    switch (result) {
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

#if !CONFIG_PETFEEDER_HX_CAL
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

#endif
#if CONFIG_PETFEEDER_HX_CAL && !CONFIG_PETFEEDER_SENSE_IOT
struct Write {
    Record record;
    Action action;
    WeightChannel::Window window;
    const char *key;
    esp_err_t result;
};
QueueHandle_t writes, results;
bool pending = false;
TaskHandle_t writer_handle;

void writer(void *)
{
    Write job;
    for (;;) {
        if (!xQueueReceive(writes, &job, pdMS_TO_TICKS(500))) continue;
        job.result = save(job.key, job.record);
        // Only one outstanding job, including unread replies.
        xQueueOverwrite(results, &job);
    }
}

void report(Scale &scale, bool status)
{
    auto s = scale.weight.state(now_ms());
    auto &r = scale.stats;
    ESP_LOGI(tag, "%s %s raw=%ld filtered_raw=%.1f weight_g=%.2f raw_valid=%d weight_valid=%d stable=%d calibrated=%d sample_time_ms=%lld calibration_revision=%lu n=%u mSPS=%u timeout=%u fault=%u error=%u stack=%u writer_stack=%u",
             status ? "STATUS" : "DATA", scale.key, long(s.raw_adc), s.filtered_raw,
             double(s.weight_g), s.raw_valid, s.weight_valid, s.stable, s.calibrated,
             (long long)s.sample_time_ms, (unsigned long)s.calibration_revision,
             r.count, r.milli_sps(), r.timeouts, r.faults, unsigned(s.error),
             unsigned(uxTaskGetStackHighWaterMark(nullptr)),
             unsigned(uxTaskGetStackHighWaterMark(writer_handle)));
    if (!status) {
        r.clear_window();
        return;
    }
    const auto &p = scale.weight.parameters();
    auto w = scale.weight.window();
    ESP_LOGI(tag, "PARAM %s state=%u tare_ready=%d zero=%ld counts_per_gram=%.9g samples=%u range=%ld..%ld pending=%d",
             scale.key, unsigned(s.calibration), scale.weight.has_tare_reference(),
             long(p.tare_offset), p.counts_per_gram, w.count, long(w.low), long(w.high), pending);
}

void execute(const Command &cmd, Scale &bowl, Scale &hopper)
{
    if (cmd.action == Action::Invalid) {
        ESP_LOGW(tag, "REJECT invalid command; weight status or weight bowl|hopper status|tare|calibrate GRAMS|clear CONFIRM");
        return;
    }
    auto &s = cmd.id == Channel::Bowl ? bowl : hopper;
    if (cmd.action == Action::Both) {
        report(hopper, true);
        report(bowl, true);
        return;
    }
    if (cmd.action == Action::Status) return report(s, true);
    const auto now = now_ms();
    auto state = s.weight.state(now);
    auto window = s.weight.window();
    auto reject = [&](const char *reason) {
        ESP_LOGW(tag, "REJECT %s %s samples=%u range=%ld..%ld", s.key, reason,
                 window.count, long(window.low), long(window.high));
    };
    if (pending) return reject("save busy");
    if (state.calibration == CalibrationStatus::StorageError) return reject("NVS unavailable");
    if (state.calibration_revision == UINT32_MAX) return reject("revision exhausted");
    Record record;
    record.data.channel = cmd.id;
    record.revision = state.calibration_revision + 1;
    if (cmd.action != Action::Clear) {
        if (!state.raw_valid) return reject("missing, stale or invalid ADC");
        if (window.count != filter_config.stable_window) return reject("incomplete window");
        if (window.high - window.low > filter_config.capture_span_counts ||
            (state.calibrated && !state.stable)) return reject("unstable");
        if (cmd.action == Action::Tare) {
            if (!s.weight.propose_tare(now, record.data)) return reject("invalid tare");
        } else {
            if (!valid_reference_mass(cmd.grams)) return reject("expected finite positive grams");
            if (!s.weight.has_tare_reference()) return reject("manual tare required");
            if (!s.weight.propose_calibration(cmd.grams, now, record.data))
                return reject("insufficient ADC change or scale out of range");
        }
    }
    record.crc = record.checksum();
    if (!record.valid(cmd.id)) return reject("invalid record");
    Write job{record, cmd.action, window, s.key, ESP_FAIL};
    if (!xQueueSend(writes, &job, 0)) return reject("writer busy");
    pending = true;
}

void service(Scale &bowl, Scale &hopper)
{
    Write job;
    if (xQueueReceive(results, &job, 0)) {
        pending = false;
        auto &s = job.record.data.channel == Channel::Bowl ? bowl : hopper;
        if (job.record.install(s.weight, s.id, job.result == ESP_OK, job.action == Action::Tare)) {
            const auto &p = job.record.data;
            ESP_LOGI(tag, "OK %s %s samples=%u range=%ld..%ld zero=%ld counts_per_gram=%.9g revision=%lu",
                     s.key, job.action == Action::Tare ? "tare" :
                     job.action == Action::Clear ? "clear" : "calibrate",
                     job.window.count, long(job.window.low), long(job.window.high),
                     long(p.tare_offset), p.counts_per_gram, (unsigned long)job.record.revision);
        } else ESP_LOGE(tag, "FAIL %s NVS %s; RAM unchanged", s.key, esp_err_to_name(job.result));
#if CONFIG_PF_R2_USB
        bench::release_weight();
#endif
    }
#if CONFIG_PF_R2_USB
    bench::usb::Weight item;
    if (bench::take_weight(item)) {
        execute(Command::parse(item.text), bowl, hopper);
        if (item.reserved && !pending) bench::release_weight();
    }
#else
    // Secondary console mirrors TX only. Read its hardware RX without replacing
    // the IDF logging backend or installing another interrupt driver.
    static Line line;
#ifdef PF_H05_B
    bench::poll();
#endif
    uint8_t byte;
    Command cmd;
    for (unsigned i = 0; i < 64 && usb_serial_jtag_ll_read_rxfifo(&byte, 1); ++i) {
#ifdef PF_H05_B
#ifdef PF_POWER_ONLY
        if (byte == 3) { // Raw USB Ctrl+C; discard any unfinished command.
            line = {};
            bench::consume("servo power off");
            break;
        }
#endif
        const bool clean = !line.bad && (!line.used || now_ms() - line.started <= 3000);
#endif
        if (line.feed(byte, now_ms(), cmd)) {
#ifdef PF_H05_B
            if (bench::consume(clean ? line.text : nullptr)) break;
#endif
            execute(cmd, bowl, hopper);
            break;
        }
    }
#endif
}
#endif

void run(void *)
{
    const auto nvs_init = nvs_flash_init();
    Scale bowl{Channel::Bowl, board::BOWL_HX711_SCK, board::BOWL_HX711_DOUT, "bowl"};
    Scale hopper{Channel::Hopper, board::HOPPER_HX711_SCK, board::HOPPER_HX711_DOUT, "hopper"};
#if CONFIG_PETFEEDER_HX_CAL
    vTaskDelay(pdMS_TO_TICKS(board::deploy_peripheral_settle_ms));
#endif
    init(bowl, nvs_init);
    init(hopper, nvs_init);

#if CONFIG_PETFEEDER_HX_CAL
    auto last = now_ms();
    for (;;) {
        poll(hopper, now_ms());
        poll(bowl, now_ms());
#if !CONFIG_PETFEEDER_SENSE_IOT
        service(bowl, hopper);
#endif
        auto now = now_ms();
        const system_state::WeightState samples{bowl.snapshot(now), hopper.snapshot(now)};
        system_state::publish_weight(samples);
#if CONFIG_PETFEEDER_SENSE_IOT
        if (now - last >= 10000) {
            W2_DIAG("hx");
            const auto &h = samples.hopper;
            const auto &b = samples.bowl;
            ESP_LOGI(tag, "W2 HX hrev=%lu brev=%lu hv=%d bv=%d hs=%d bs=%d stack=%u",
                     (unsigned long)h.calibration_revision, (unsigned long)b.calibration_revision,
                     h.weight_valid, b.weight_valid, h.stable, b.stable,
                     unsigned(uxTaskGetStackHighWaterMark(nullptr)));
#else
        if (now - last >= 1000) {
            report(hopper, false);
            report(bowl, false);
#endif
            last = now;
        }
        vTaskDelay(1);
    }
#else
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
#endif
}
}

esp_err_t start()
{
#if CONFIG_PETFEEDER_SENSE_IOT
    static StaticTask_t task;
    static StackType_t sampler[6144 / sizeof(StackType_t)];
    return xTaskCreateStatic(run, "weighing", sizeof(sampler), nullptr, 3, sampler, &task)
        ? ESP_OK : ESP_ERR_NO_MEM;
#elif CONFIG_PETFEEDER_HX_CAL
    static StaticQueue_t control[2];
    static uint8_t buffers[2][sizeof(Write)];
    static StaticTask_t tasks[2];
    static StackType_t worker[4096 / sizeof(StackType_t)], sampler[6144 / sizeof(StackType_t)];
    if (writes) return ESP_ERR_INVALID_STATE;
    writes = xQueueCreateStatic(1, sizeof(Write), buffers[0], &control[0]);
    results = xQueueCreateStatic(1, sizeof(Write), buffers[1], &control[1]);
    if (!writes || !results) return ESP_ERR_NO_MEM;
    writer_handle = xTaskCreateStatic(writer, "hx_nvs", sizeof(worker), nullptr, 2, worker, &tasks[0]);
    if (!writer_handle) return ESP_ERR_NO_MEM;
    return xTaskCreateStatic(run, "weighing", sizeof(sampler), nullptr, 3, sampler, &tasks[1])
        ? ESP_OK : ESP_ERR_NO_MEM;
#else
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
#endif
}

#if !CONFIG_PETFEEDER_HX_CAL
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
#endif
}
