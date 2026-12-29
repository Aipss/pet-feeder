#include "peripheral_task.hpp"
#include "sense_diag.hpp"

#include "board.hpp"
#include "bus.hpp"
#include "sdkconfig.h"
#include "system_state.hpp"

#if CONFIG_PETFEEDER_SHT40
#include "sht40.hpp"
#endif
#if CONFIG_PETFEEDER_OLED
#include "ssd1306.hpp"
#endif

#if CONFIG_PETFEEDER_SSD1309
#include "oled_pages.hpp"
#include "ssd1309.hpp"
#include "driver/gpio.h"
#include "esp_heap_caps.h"
#endif

#include "driver/i2c_master.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#if !CONFIG_SCCB_HARDWARE_I2C_DRIVER_NEW || !CONFIG_SCCB_HARDWARE_I2C_PORT1
#error "Peripheral I2C requires the camera to use the new SCCB driver on controller 1"
#endif

namespace petfeeder::peripheral {
namespace {
using system_state::EnvironmentError;
constexpr char tag[] = "peripheral_i2c";
#if !CONFIG_PETFEEDER_SSD1309
constexpr int64_t retry_ms = 3000;
#if CONFIG_PETFEEDER_SHT40
constexpr uint8_t sensor_address = CONFIG_PETFEEDER_SHT40_ADDRESS;
#else
constexpr uint8_t sensor_address = 0;
#endif
#if CONFIG_PETFEEDER_OLED
constexpr uint8_t display_address = CONFIG_PETFEEDER_OLED_ADDRESS;
#else
constexpr uint8_t display_address = 0;
#endif
static_assert(!sensor_address || !display_address || sensor_address != display_address,
              "SHT40 and OLED must have distinct 7-bit addresses");
#endif

int64_t now_ms()
{
    return esp_timer_get_time() / 1000;
}

Result translate(esp_err_t result)
{
    switch (result) {
    case ESP_OK: return Result::Ok;
    case ESP_ERR_TIMEOUT: return Result::Timeout;
    case ESP_ERR_NOT_FOUND:
    case ESP_ERR_INVALID_RESPONSE:
        return Result::NoDevice;
    default: return Result::Bus;
    }
}

struct EspBackend {
    using Handle = i2c_master_bus_handle_t;
    using Device = i2c_master_dev_handle_t;

    Result create(Handle &bus)
    {
        i2c_master_bus_config_t config{};
        config.i2c_port = board::peripheral_i2c_controller;
        config.sda_io_num = static_cast<gpio_num_t>(board::peripheral_i2c_sda);
        config.scl_io_num = static_cast<gpio_num_t>(board::peripheral_i2c_scl);
        config.clk_source = I2C_CLK_SRC_DEFAULT;
        config.glitch_ignore_cnt = 7;
        const auto result = i2c_new_master_bus(&config, &bus);
        if (result != ESP_OK) {
            ESP_LOGW(tag, "Controller 0 initialization: %s", esp_err_to_name(result));
            return result == ESP_ERR_TIMEOUT ? Result::Timeout : Result::Bus;
        }
        return Result::Ok;
    }

    void destroy(Handle bus) { i2c_del_master_bus(bus); }
    bool remove(Device device) { return i2c_master_bus_rm_device(device) == ESP_OK; }

#if CONFIG_PETFEEDER_SSD1309
    static bool lines_high()
    {
        const int sda = gpio_get_level(static_cast<gpio_num_t>(board::peripheral_i2c_sda));
        const int scl = gpio_get_level(static_cast<gpio_num_t>(board::peripheral_i2c_scl));
        if (!sda || !scl) ESP_LOGW(tag, "I2C0 idle SDA=%d SCL=%d", sda, scl);
        return sda && scl;
    }
#endif

    Result probe(Handle bus, uint8_t address, int timeout)
    {
#if CONFIG_PETFEEDER_SSD1309
        if (!lines_high()) return Result::LinesLow;
#endif
        const auto result = translate(i2c_master_probe(bus, address, timeout));
#if CONFIG_PETFEEDER_SSD1309
        if (result == Result::Timeout && !lines_high()) return Result::LinesLow;
#endif
        return result;
    }

    Result add(Handle bus, uint8_t address, Device &device)
    {
        i2c_device_config_t config{};
        config.dev_addr_length = I2C_ADDR_BIT_LEN_7;
        config.device_address = address;
        config.scl_speed_hz = board::peripheral_i2c_initial_hz;
        const auto result = i2c_master_bus_add_device(bus, &config, &device);
        return result == ESP_OK ? Result::Ok : Result::Bus;
    }

    Result write(Device device, const uint8_t *data, std::size_t size, int timeout)
    {
        return translate(i2c_master_transmit(device, data, size, timeout));
    }

    Result read(Device device, uint8_t *data, std::size_t size, int timeout)
    {
        return translate(i2c_master_receive(device, data, size, timeout));
    }

    Result write_frame(Device device, const uint8_t *data, std::size_t size, int timeout)
    {
        const uint8_t control = 0x40;
        i2c_master_transmit_multi_buffer_info_t buffers[] = {{&control, 1}, {data, size}};
        return translate(i2c_master_multi_buffer_transmit(device, buffers, 2, timeout));
    }
};

void report(const char *device, Result result, Result &previous)
{
    if (result != previous) {
        if (result == Result::Ok) {
            ESP_LOGI(tag, "%s ready", device);
        } else {
            ESP_LOGW(tag, "%s: %s", device,
                     result == Result::NoDevice ? "NACK or absent" :
                     result == Result::Timeout ? "controller 0 timeout (check bus)" :
                     result == Result::Crc ? "CRC mismatch" :
                     result == Result::LinesLow ? "SDA or SCL low at idle" :
                     result == Result::AddressConflict ? "both 0x3c and 0x3d responded" :
                     result == Result::WriteFailed ? "display write failed" : "bus or configuration error");
        }
        previous = result;
    }
}

#if CONFIG_PETFEEDER_SHT40
struct Sensor {
    system_state::EnvironmentState state;
    int64_t next = 0;
    int64_t captured = 0;
    int64_t ready_at = 0;
    Result health = Result::InvalidAddress;
    bool pending = false;

    void poll(Bus<EspBackend> &bus, int64_t now)
    {
        if (pending && now >= ready_at) {
            pending = false;
            report("SHT40", finish_measurement(bus, captured, state), health);
            system_state::publish_environment(state);
        } else if (!pending && now >= next) {
            next = now + CONFIG_PETFEEDER_SHT40_PERIOD_MS;
            auto result = bus.connect(Slot::Sensor);
            if (result == Result::Ok) {
                result = start_measurement(bus);
            }
            if (result == Result::Ok) {
                captured = now;
                ready_at = now_ms() + 11; // At least 10 ms after command even with ms truncation.
                pending = true;
            } else {
                record_sensor_failure(result, state);
                report("SHT40", result, health);
                system_state::publish_environment(state);
            }
        }
    }
};
#endif

#if CONFIG_PETFEEDER_OLED
struct Display {
    Screen screen;
    int64_t next = 0;
    bool initialized = false;
    Result health = Result::InvalidAddress;

    void poll(Bus<EspBackend> &bus, Ssd1306<Bus<EspBackend>> &oled, int64_t now)
    {
        if (now < next) return;
        auto result = bus.connect(Slot::Display);
        if (result == Result::Ok && !initialized) {
            result = oled.init();
        }
        if (result == Result::Ok) {
            const auto vision = system_state::read_vision();
            const auto weight = system_state::read_weight();
            const auto environment = system_state::read_environment();
            render_home(screen, home_lines(vision, weight, environment));
            result = oled.flush(screen);
        }
        if (result == Result::Ok && !initialized) {
            result = oled.power(true);
        }
        if (result != Result::Ok && !initialized) {
            bus.disconnect(Slot::Display);
        }
        initialized = result == Result::Ok;
        report("OLED", result, health);
        next = now_ms() + (initialized ? CONFIG_PETFEEDER_OLED_PERIOD_MS : retry_ms);
    }
};
#endif

#if CONFIG_PETFEEDER_SSD1309
void report_oled_heap()
{
    constexpr uint32_t caps[] = {
        MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT,
        MALLOC_CAP_INTERNAL | MALLOC_CAP_DMA,
        MALLOC_CAP_SPIRAM,
    };
    constexpr const char *names[] = {"internal", "internal DMA", "PSRAM"};
    for (unsigned i = 0; i < 3; ++i) {
        const auto cap = caps[i];
        ESP_LOGI(tag, "SSD1309 %s free=%zu min=%zu largest=%zu", names[i],
                 heap_caps_get_free_size(cap), heap_caps_get_minimum_free_size(cap),
                 heap_caps_get_largest_free_block(cap));
    }
    W2_DIAG("oled");
    ESP_LOGI(tag, "SSD1309 task stack_min=%u B",
             static_cast<unsigned>(uxTaskGetStackHighWaterMark(nullptr)));
}

#if CONFIG_PETFEEDER_BOARD_DEPLOY
DualDashboard read_dashboard(bool)
{
    const auto net = system_state::read_network();
    const auto cloud = system_state::read_cloud();
    const auto feeding = system_state::read_feeding();
    const auto servo = system_state::read_servo();
    const char link = !net.enabled ? '-' : !net.ip_valid ? '?' :
        (!cloud.enabled || cloud.phase == onenet::Phase::Online) ? '+' : '?';
    auto page = dual_dashboard(system_state::read_weight(), system_state::read_environment_pair(),
                          system_state::read_vision(), link,
                          feeding.enabled && feeding.hardware_confirmed && (feeding.manual_allowed || feeding.auto_allowed) &&
                          !feeding.fault_locked && servo.enabled && servo.armed && servo.configured &&
                          servo.fault == servo::Fault::None);
    set_clock(page, system_state::read_time(), CONFIG_PETFEEDER_DISPLAY_UTC_MINUTES);
    return page;
}
#else
Dashboard read_dashboard(bool recovered)
{
    const auto net = system_state::read_network();
    const auto network = !net.enabled ? NetworkView::Off :
                         net.ip_valid ? NetworkView::Online :
                         net.phase == network::Phase::Fault || net.phase == network::Phase::Unconfigured
                             ? NetworkView::Fault : NetworkView::Connecting;
    return {system_state::read_vision().vision.valid, network, recovered};
}
#endif

#if CONFIG_PETFEEDER_SSD1309_SELF_TEST
struct DemoStep {
    const char *name;
    Pattern pattern;
    Rotation rotation;
    int duration_ms;
};
constexpr DemoStep demo[] = {
    {"black", Pattern::Black, Rotation::Deg0, 1000},
    {"white", Pattern::White, Rotation::Deg0, 250},
    {"border, corners, diagonal", Pattern::Corners, Rotation::Deg0, 1500},
    {"checkerboard", Pattern::Checker, Rotation::Deg0, 1500},
    {"ASCII", Pattern::Ascii, Rotation::Deg0, 1500},
    {"Chinese", Pattern::Chinese, Rotation::Deg0, 1500},
    {"0 deg", Pattern::Orientation, Rotation::Deg0, 1500},
    {"90 deg", Pattern::Orientation, Rotation::Deg90, 1500},
    {"180 deg", Pattern::Orientation, Rotation::Deg180, 1500},
    {"270 deg", Pattern::Orientation, Rotation::Deg270, 1500},
};
#endif

struct CandidateDisplay {
    Screen screen;
#if CONFIG_PETFEEDER_BOARD_DEPLOY
    RefreshSchedule schedule{false};
#else
    RefreshSchedule schedule;
#endif
    Result health = Result::InvalidAddress;
    decltype(read_dashboard(false)) shown{};
    bool valid = false;
    bool dashboard_shown = false;
    int64_t recovered_until = 0;
    int64_t health_poll_at = 0;
#if CONFIG_PETFEEDER_SSD1309_SELF_TEST
    unsigned demo_step = 0;

    bool test_pending() const { return demo_step <= std::size(demo); }

    Result test_next(Ssd1309<Bus<EspBackend>> &oled)
    {
        int duration = 1000;
        Result result;
        if (demo_step < std::size(demo)) {
            const auto &step = demo[demo_step];
            render_pattern(screen, step.pattern, step.rotation);
            ESP_LOGI(tag, "SSD1309 TEST MODE %s", step.name);
            result = oled.flush(screen);
            duration = step.duration_ms;
        } else {
            ESP_LOGI(tag, "SSD1309 TEST MODE sleep; next home frame wakes the display");
            result = oled.power(false);
        }
        ++demo_step;
        schedule.pattern_shown(now_ms(), duration);
        return result;
    }
#endif

    Result connect(Bus<EspBackend> &bus, Ssd1309<Bus<EspBackend>> &oled)
    {
        auto result = bus.init();
        if (result == Result::Ok) result = bus.connect_single_oled();
        if (result == Result::Ok) result = oled.init();
        if (result == Result::Ok) {
            screen.clear();
            result = oled.flush(screen);
        }
        if (result == Result::Ok) result = oled.power(true);
        if (result == Result::Ok) {
            ESP_LOGI(tag, "SSD1309 I2C0 100 kHz GPIO41/42 address=0x%02x valid=1",
                     static_cast<unsigned>(bus.display_address()));
        }
        return result;
    }

    void poll(Bus<EspBackend> &bus, Ssd1309<Bus<EspBackend>> &oled, int64_t now)
    {
        if (!schedule.due(now)) return;
        Result result = Result::Ok;
        if (!valid) {
            result = connect(bus, oled);
            if (result == Result::Ok) {
                if (health != Result::InvalidAddress) recovered_until = now_ms() + 3000;
                schedule.pattern_shown(now_ms(), 150);
                dashboard_shown = false;
                valid = true;
            }
#if CONFIG_PETFEEDER_SSD1309_SELF_TEST
        } else if (test_pending()) {
            result = test_next(oled);
#endif
        } else {
            const auto dashboard = read_dashboard(now < recovered_until);
            const bool check_health = now >= health_poll_at;
            if (!dashboard_shown || !(shown == dashboard) || check_health) {
                screen.rotate(static_cast<Rotation>(CONFIG_PETFEEDER_SSD1309_ROTATION));
#if CONFIG_PETFEEDER_BOARD_DEPLOY
                render_dual_dashboard(screen, dashboard);
#else
                render_dashboard(screen, dashboard);
#endif
                result = oled.flush(screen);
#if CONFIG_PETFEEDER_SSD1309_SELF_TEST
                if (result == Result::Ok && demo_step == std::size(demo) + 1) {
                    result = oled.power(true);
                    ++demo_step;
                    if (result == Result::Ok) ESP_LOGI(tag, "SSD1309 TEST MODE complete, home awake");
                }
#endif
                if (result == Result::Ok) {
                    shown = dashboard;
                    dashboard_shown = true;
                    if (check_health) {
                        health_poll_at = now_ms() + 10000;
                        report_oled_heap();
                    }
                }
            }
            if (result == Result::Ok) schedule.refreshed(now_ms());
        }
        if (result != Result::Ok) {
#if CONFIG_PETFEEDER_SSD1309_SELF_TEST
            if (demo_step != 0 && demo_step <= std::size(demo) + 1) {
                demo_step = std::size(demo) + 2;
                (void)oled.power(false);
                ESP_LOGW(tag, "SSD1309 TEST MODE stopped on an I2C fault");
            }
#endif
            bus.disconnect(Slot::Display);
            valid = false;
            schedule.failed(now_ms());
            ESP_LOGW(tag, "SSD1309 valid=0%s", schedule.exhausted() ? " (reset to retry)" : "");
        }
        report("SSD1309", result, health);
    }
};
#endif

void run(void *)
{
#if CONFIG_PETFEEDER_SSD1309
    {
#if CONFIG_PETFEEDER_BOARD_DEPLOY
        vTaskDelay(pdMS_TO_TICKS(board::deploy_peripheral_settle_ms));
#endif
        EspBackend backend;
        Bus<EspBackend> bus{backend, 0, 0};
        CandidateDisplay display;
        Ssd1309 oled{bus};
        while (!display.schedule.exhausted()) {
            display.poll(bus, oled, now_ms());
            vTaskDelay(pdMS_TO_TICKS(50));
        }
    }
    vTaskDelete(nullptr);
#else
    EspBackend backend;
    Bus<EspBackend> bus{backend, sensor_address, display_address};
#if CONFIG_PETFEEDER_SHT40
    Sensor sensor;
    sensor.state.error = EnvironmentError::Waiting;
    system_state::publish_environment(sensor.state);
#endif
#if CONFIG_PETFEEDER_OLED
    Display display;
    Ssd1306 oled{bus};
#endif
    auto bus_result = bus.init();
    while (bus_result != Result::Ok) {
#if CONFIG_PETFEEDER_SHT40
        record_sensor_failure(bus_result, sensor.state);
        system_state::publish_environment(sensor.state);
#endif
        vTaskDelay(pdMS_TO_TICKS(retry_ms));
        bus_result = bus.init();
    }

#if CONFIG_PETFEEDER_SHT40 && CONFIG_PETFEEDER_OLED
    bool shared_fault = false;
#endif
    for (;;) {
        const auto now = now_ms();
#if CONFIG_PETFEEDER_SHT40
        sensor.poll(bus, now);
#endif
#if CONFIG_PETFEEDER_OLED
#if CONFIG_PETFEEDER_SHT40
        if (!sensor.pending)
#endif
        {
            display.poll(bus, oled, now);
        }
#endif
#if CONFIG_PETFEEDER_SHT40 && CONFIG_PETFEEDER_OLED
        const bool both_timeout = sensor.health == Result::Timeout && display.health == Result::Timeout;
        if (both_timeout && !shared_fault) {
            ESP_LOGW(tag, "Both devices timed out on the shared controller 0 bus");
        }
        shared_fault = both_timeout;
#endif
        vTaskDelay(1);
    }
#endif
}
}

esp_err_t start()
{
    // Called once from app_main after the other owner tasks have been started.
#if CONFIG_PETFEEDER_BOARD_DEPLOY && CONFIG_PETFEEDER_UART_ENVIRONMENT && CONFIG_PETFEEDER_SSD1309
    // H03-C on hardware left only 188 bytes of the 4096-byte stack unused.
    constexpr unsigned stack_bytes = 5120;
#else
    constexpr unsigned stack_bytes = 4096;
#endif
    if (xTaskCreate(run, "environment", stack_bytes, nullptr, 2, nullptr) == pdPASS) {
        return ESP_OK;
    }
#if CONFIG_PETFEEDER_SHT40
    system_state::EnvironmentState state;
    state.error = EnvironmentError::TaskUnavailable;
    system_state::publish_environment(state);
#endif
    return ESP_ERR_NO_MEM;
}
}
