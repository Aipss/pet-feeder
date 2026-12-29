#include "sense_diag.hpp"
#ifdef PF_H05_B
#include "bench_usb.hpp"
#endif
#ifdef PF_H05_A
#include "inhibit.hpp"
#endif
#include "board.hpp"
#include "esp_log.h"
#include "sdkconfig.h"
#include "vision_task.hpp"
#if CONFIG_INT01B
#include "esp_random.h"
#include "integrated.hpp"
#ifdef VIS04_STANDALONE
#include "device.hpp"
#endif
#endif

#if CONFIG_PETFEEDER_ONENET
#include "onenet.hpp"
#if CONFIG_PETFEEDER_SENSE_IOT
#include "driver/gpio.h"
#include "esp_system.h"
#include "system_state.hpp"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#endif
#endif

#if CONFIG_PETFEEDER_NETWORK
#include "network.hpp"
#endif
#if CONFIG_PETFEEDER_TIME_SERVICE
#include "time_service.hpp"
#include "feeding.hpp"
#endif

#if CONFIG_PETFEEDER_FEEDING
#include "feeding_task.hpp"
#endif

#if CONFIG_PETFEEDER_DISPENSE
#include "dispense_task.hpp"
#endif

#if CONFIG_PETFEEDER_SERVO
#include "servo_task.hpp"
#endif

#if CONFIG_PETFEEDER_HX711 || CONFIG_PETFEEDER_HX_CAL
#include "weighing_task.hpp"
#endif

#if CONFIG_PETFEEDER_HX711_CONSOLE || CONFIG_PETFEEDER_SERVO_CONSOLE
#include "esp_console.h"

namespace {
void start_console(bool weight_ready, bool servo_ready)
{
    if (!weight_ready && !servo_ready) return;
    const esp_console_dev_uart_config_t uart = ESP_CONSOLE_DEV_UART_CONFIG_DEFAULT();
    esp_console_repl_config_t settings = ESP_CONSOLE_REPL_CONFIG_DEFAULT();
    settings.prompt = "petfeeder>";
    esp_console_repl_t *repl = nullptr;
    auto result = esp_console_new_repl_uart(&uart, &settings, &repl);
    if (result == ESP_OK) {
        bool registered = false;
#if CONFIG_PETFEEDER_HX711_CONSOLE
        if (weight_ready) {
            result = petfeeder::hx711::register_console_command();
            if (result != ESP_OK) {
                ESP_LOGW("petfeeder", "Weight console command unavailable: %s",
                         esp_err_to_name(result));
            }
            registered = result == ESP_OK;
        }
#endif
#if CONFIG_PETFEEDER_SERVO_CONSOLE
        if (servo_ready) {
            result = petfeeder::servo::register_console_command();
            if (result != ESP_OK) {
                ESP_LOGW("petfeeder", "Servo console command unavailable: %s",
                         esp_err_to_name(result));
            }
            registered = registered || result == ESP_OK;
        }
#endif
        if (registered) result = esp_console_start_repl(repl);
        if (!registered || result != ESP_OK) repl->del(repl);
    }
    if (result != ESP_OK) {
        ESP_LOGW("petfeeder", "UART0 console unavailable: %s", esp_err_to_name(result));
    }
}
}
#endif

#if CONFIG_PETFEEDER_SHT40 || CONFIG_PETFEEDER_OLED || CONFIG_PETFEEDER_SSD1309
#include "peripheral_task.hpp"
#endif

#if CONFIG_PETFEEDER_USB_DEBUG
#include "debug_transport.hpp"
#endif

#if CONFIG_PETFEEDER_UART_PROBE
#include "uart_probe.hpp"
#endif

#if CONFIG_PETFEEDER_UART_ENVIRONMENT
#include "uart_sensor.hpp"
#endif

#if CONFIG_PETFEEDER_HX_RAW && !CONFIG_PETFEEDER_HX_CAL
namespace petfeeder::hx711 { void start_raw(); }
#endif
extern "C" void app_main()
{
#if CONFIG_PETFEEDER_SENSE_IOT
    // Same passive pin states as DEMO-01-SENSE. Never attach a PWM channel.
    gpio_config_t safe{};
    safe.pin_bit_mask = 1ULL << GPIO_NUM_1;
    safe.mode = GPIO_MODE_INPUT_OUTPUT;
    ESP_ERROR_CHECK(gpio_set_level(GPIO_NUM_1, 0));
    ESP_ERROR_CHECK(gpio_config(&safe));
    safe.pin_bit_mask = 1ULL << GPIO_NUM_2;
    safe.mode = GPIO_MODE_INPUT;
    safe.pull_down_en = GPIO_PULLDOWN_ENABLE;
    ESP_ERROR_CHECK(gpio_config(&safe));
    ESP_ERROR_CHECK(heap_caps_register_failed_alloc_callback(petfeeder::sense::failed));
#if CONFIG_INT01B
    petfeeder::integration::logging_start();
    petfeeder::sense::boot_id = esp_random() | 1U;
#ifdef VIS04_STANDALONE
    petfeeder::vis03::start(petfeeder::sense::boot_id);
#endif
#endif
    const auto reset = esp_reset_reason();
    ESP_LOGI("W2","BOOT reset=%d watchdog=%d", int(reset),
             reset == ESP_RST_INT_WDT || reset == ESP_RST_TASK_WDT || reset == ESP_RST_WDT);
    W2_DIAG("boot");
    if (gpio_get_level(GPIO_NUM_1) || gpio_get_level(GPIO_NUM_2)) {
        ESP_LOGE("W2", "inhibit readback high, startup blocked");
#if CONFIG_INT01B
        petfeeder::integration::drain();
#endif
        return;
    }
#endif
#ifdef PF_H05_B
    petfeeder::bench::initialize();
#endif
#ifdef PF_H05_A
    petfeeder::servo::initialize_inhibit();
#endif
    ESP_LOGI("petfeeder", "Board profile: %s, actuation and feeding locked",
             petfeeder::board::profile_name);
#if CONFIG_PETFEEDER_USB_DEBUG
    const auto debug_error = petfeeder::debug_transport::start();
    if (debug_error != ESP_OK) {
        ESP_LOGW("petfeeder", "USB debug unavailable: %s", esp_err_to_name(debug_error));
    }
#endif
#if CONFIG_PETFEEDER_UART_PROBE
    if (const auto error = petfeeder::probe::start(); error != ESP_OK) {
        ESP_LOGW("petfeeder", "UART probe unavailable: %s", esp_err_to_name(error));
    }
#endif
#if CONFIG_PETFEEDER_UART_ENVIRONMENT
    if (const auto error = petfeeder::environment_uart::start(); error != ESP_OK) {
        ESP_LOGW("petfeeder", "UART environment unavailable: %s", esp_err_to_name(error));
    }
#endif
#if CONFIG_PETFEEDER_HX_RAW && !CONFIG_PETFEEDER_HX_CAL
    petfeeder::hx711::start_raw();
#endif
#if !CONFIG_PETFEEDER_SENSE_IOT || CONFIG_PETFEEDER_SENSE_IOT_FULL
    const auto vision_error = petfeeder::vision::start();
    if (vision_error != ESP_OK) {
        ESP_LOGE("petfeeder", "Vision task unavailable: %s", esp_err_to_name(vision_error));
    }
#endif
#if CONFIG_PETFEEDER_HX711 || CONFIG_PETFEEDER_HX_CAL
    const auto weight_error = petfeeder::hx711::start();
    if (weight_error != ESP_OK) {
        ESP_LOGE("petfeeder", "Weighing task unavailable: %s", esp_err_to_name(weight_error));
    }
#endif
#if CONFIG_PETFEEDER_SERVO
    const auto servo_error = petfeeder::servo::start();
    if (servo_error != ESP_OK) {
        ESP_LOGE("petfeeder", "Servo task unavailable: %s", esp_err_to_name(servo_error));
    }
#endif
#if CONFIG_PETFEEDER_SHT40 || CONFIG_PETFEEDER_OLED || CONFIG_PETFEEDER_SSD1309
    const auto peripheral_error = petfeeder::peripheral::start();
    if (peripheral_error != ESP_OK) {
        ESP_LOGW("petfeeder", "Peripheral I2C task unavailable: %s",
                 esp_err_to_name(peripheral_error));
    }
#endif
#if CONFIG_PETFEEDER_DISPENSE
    const auto dispense_error = petfeeder::dispense::start();
    if (dispense_error != ESP_OK) {
        ESP_LOGE("petfeeder", "Dispense task unavailable: %s", esp_err_to_name(dispense_error));
    }
#endif
#if CONFIG_PETFEEDER_NETWORK
#if CONFIG_PETFEEDER_SENSE_IOT
    // Stagger NVS/sensor startup and first inference before Wi-Fi/TLS allocation.
    for (int i = 0; i < 100; ++i) {
        vTaskDelay(pdMS_TO_TICKS(100));
#if CONFIG_INT01B
        petfeeder::integration::drain();
#endif
        const auto w = petfeeder::system_state::read_weight();
        if (!w.hopper.raw_valid || !w.bowl.raw_valid) continue;
#if CONFIG_PETFEEDER_SENSE_IOT_FULL
        if (petfeeder::system_state::read_vision().captured_ms < 0) continue;
#endif
        break;
    }
#endif
    W2_DIAG("sensors_ready");
    const auto network_error = petfeeder::network::start();
    if (network_error != ESP_OK) {
        ESP_LOGW("petfeeder", "Network task unavailable: %s", esp_err_to_name(network_error));
    }
#endif
#if CONFIG_PETFEEDER_TIME_SERVICE
    const auto time_error = petfeeder::time_service::start();
    if (time_error == ESP_OK) {
        petfeeder::feeding::install_clock(petfeeder::time_service::trusted_utc);
    } else {
        ESP_LOGW("petfeeder", "Time task unavailable: %s", esp_err_to_name(time_error));
    }
#endif
#if CONFIG_PETFEEDER_FEEDING
    const auto feeding_error = petfeeder::feeding::start();
    if (feeding_error != ESP_OK) {
        ESP_LOGE("petfeeder", "Feeding task unavailable: %s", esp_err_to_name(feeding_error));
    }
#endif
#if CONFIG_PETFEEDER_ONENET
    W2_DIAG("startup");
    const auto cloud_error = petfeeder::onenet::start();
    if (cloud_error != ESP_OK) {
        ESP_LOGW("petfeeder", "OneNET task unavailable: %s", esp_err_to_name(cloud_error));
    }
#endif
#if CONFIG_PETFEEDER_HX711_CONSOLE || CONFIG_PETFEEDER_SERVO_CONSOLE
    start_console(
#if CONFIG_PETFEEDER_HX711_CONSOLE
        weight_error == ESP_OK,
#else
        false,
#endif
#if CONFIG_PETFEEDER_SERVO_CONSOLE
        servo_error == ESP_OK
#else
        false
#endif
    );
#endif
#if CONFIG_INT01B
    petfeeder::integration::monitor();
#endif
}
