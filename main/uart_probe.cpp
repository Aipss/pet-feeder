#include "probe_frame.hpp"
#include "uart_probe.hpp"
#include "board.hpp"
#include "driver/uart.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include <cinttypes>

namespace petfeeder::probe {
namespace {
constexpr char tag[] = "sht40_probe";
constexpr int64_t duration_us = 120000000;
constexpr unsigned capture_limit = 8192;

struct Port {
    uart_port_t uart;
    int rx;
    const char *name;
    unsigned captured = 0;
    bool installed = false;

    Frame frame{};

    void init()
    {
        uart_config_t config{};
        config.baud_rate = board::sht40_baud;
        config.data_bits = UART_DATA_8_BITS;
        config.parity = UART_PARITY_DISABLE;
        config.stop_bits = UART_STOP_BITS_1;
        config.flow_ctrl = UART_HW_FLOWCTRL_DISABLE;
        config.source_clk = UART_SCLK_DEFAULT;
        auto error = uart_driver_install(uart, 1024, 0, 0, nullptr, 0);
        if (error == ESP_OK) {
            error = uart_param_config(uart, &config);
            if (error == ESP_OK) {
                error = uart_set_pin(uart, UART_PIN_NO_CHANGE, rx,
                                     UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE);
            }
            if (error != ESP_OK) uart_driver_delete(uart);
        }
        installed = error == ESP_OK;
        ESP_LOGI(tag, "%s UART%d RX=%d 9600 8N1 status=%s", name, uart, rx, esp_err_to_name(error));
    }

    void capture()
    {
        if (!installed || captured >= capture_limit) return;
        const auto now = esp_timer_get_time() / 1000;
        frame.tick(now);
        uint8_t bytes[64];
        const auto remaining = capture_limit - captured;
        const int count = uart_read_bytes(uart, bytes, remaining < sizeof(bytes) ? remaining : sizeof(bytes), 0);
        if (count <= 0) return;
        constexpr char digits[] = "0123456789abcdef";
        for (int i = 0; i < count; ++i) {
            frame.push(bytes[i], now, [&](const uint8_t *data, unsigned n, int64_t dt, int delimiter) {
                // Shared by both ports on this task only.
                static char hex[257], ascii[129];
                for (unsigned j = 0; j < n; ++j) {
                    const auto b = data[j];
                    hex[2*j] = digits[b >> 4];
                    hex[2*j+1] = digits[b & 15];
                    ascii[j] = b >= 32 && b <= 126 ? b : '.';
                }
                hex[2*n] = ascii[n] = 0;
                ESP_LOGI(tag, "%s t_ms=%" PRId64 " dt_ms=%" PRId64 " n=%u end=%02x ascii=[%s] hex=%s",
                         name, now, dt, n, delimiter, ascii, hex);
            });
        }
        captured += count;
    }

    void finish()
    {
        ESP_LOGI(tag, "%s frames=%u bad=%u overflow=%u timeout=%u suppressed=%u partial=%u stack_min=%u",
                 name, frame.frames, frame.bad, frame.overflow, frame.timeout, frame.suppressed,
                 frame.used, unsigned(uxTaskGetStackHighWaterMark(nullptr)));
        if (installed) uart_driver_delete(uart);
        ESP_LOGI(tag, "%s UART%d complete bytes=%u limit=%u", name, uart, captured, capture_limit);
    }
};

void run(void *)
{
    vTaskDelay(pdMS_TO_TICKS(board::deploy_peripheral_settle_ms));
    static Port room{static_cast<uart_port_t>(board::environment_uart), board::deploy.environment_rx, "room"};
    static Port tank{static_cast<uart_port_t>(board::hopper_uart), board::deploy.hopper_rx, "tank"};
    room.init();
    tank.init();
    const int64_t end = esp_timer_get_time() + duration_us;
    while ((room.installed || tank.installed) && esp_timer_get_time() < end &&
           ((room.installed && room.captured < capture_limit) ||
            (tank.installed && tank.captured < capture_limit))) {
        room.capture();
        tank.capture();
        vTaskDelay(1);
    }
    room.finish();
    tank.finish();
    vTaskDelete(nullptr);
}
}

esp_err_t start()
{
    return xTaskCreate(run, "sht40_probe", 3072, nullptr, 2, nullptr) == pdPASS ? ESP_OK : ESP_ERR_NO_MEM;
}
}
