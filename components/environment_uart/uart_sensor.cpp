#include "uart_sensor.hpp"
#include "board.hpp"
#include "parser.hpp"
#include "system_state.hpp"

#include "driver/uart.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"

#include <cinttypes>

namespace petfeeder::environment_uart {
namespace {
using system_state::EnvironmentError;
constexpr char tag[] = "uart_env";
constexpr int64_t retry_ms = 3000;
constexpr int64_t stats_ms = 30000;

struct Port {
    uart_port_t uart;
    int rx;
    const char *name;
    Channel channel{};
    QueueHandle_t events = nullptr;
    int64_t retry_at = 0;
    bool installed = false;
    bool init_failed = false;
    bool had_sample = false;

    void init(int64_t now)
    {
        uart_config_t config{};
        config.baud_rate = board::sht40_baud;
        config.data_bits = UART_DATA_8_BITS;
        config.parity = UART_PARITY_DISABLE;
        config.stop_bits = UART_STOP_BITS_1;
        config.flow_ctrl = UART_HW_FLOWCTRL_DISABLE;
        config.source_clk = UART_SCLK_DEFAULT;
        auto result = uart_driver_install(uart, 1024, 0, 12, &events, 0);
        if (result == ESP_OK) {
            result = uart_param_config(uart, &config);
            if (result == ESP_OK) {
                result = uart_set_pin(uart, UART_PIN_NO_CHANGE, rx,
                                      UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE);
            }
            if (result != ESP_OK) {
                uart_driver_delete(uart);
                events = nullptr;
            }
        }
        installed = result == ESP_OK;
        if (installed) {
            channel.waiting(now);
            ESP_LOGI(tag, "%s UART%d RX%d ready", name, uart, rx);
        } else {
            channel.transport_error(EnvironmentError::Bus);
            retry_at = now + retry_ms;
            if (!init_failed) ESP_LOGW(tag, "%s initialization: %s", name, esp_err_to_name(result));
        }
        init_failed = !installed;
    }

    void poll(int64_t now)
    {
        if (!installed) {
            if (now >= retry_at) init(now);
            return;
        }

        const auto before = channel.state();
        uart_event_t event{};
        for (int i = 0; i < 12 && xQueueReceive(events, &event, 0) == pdTRUE; ++i) {
            if (event.type == UART_FIFO_OVF || event.type == UART_BUFFER_FULL ||
                event.type == UART_FRAME_ERR || event.type == UART_PARITY_ERR ||
                event.type == UART_BREAK) {
                const bool overflow = event.type == UART_FIFO_OVF || event.type == UART_BUFFER_FULL;
                channel.transport_error(overflow ? EnvironmentError::Overflow : EnvironmentError::Bus);
                uart_flush_input(uart);
                break;
            }
        }

        uint8_t bytes[128];
        const int count = uart_read_bytes(uart, bytes, sizeof(bytes), 0);
        if (count < 0) {
            channel.transport_error(EnvironmentError::Bus);
            uart_driver_delete(uart);
            events = nullptr;
            installed = false;
            retry_at = now + retry_ms;
        }
        for (int i = 0; i < count; ++i) channel.push(bytes[i], now);
        channel.tick(now, CONFIG_PETFEEDER_UART_ENV_STALE_MS);
        const auto &after = channel.state();
        if (after.valid && !before.valid) {
            ESP_LOGI(tag, "%s %s", name, had_sample ? "recovered" : "first valid frame");
            had_sample = true;
        } else if (!after.valid && after.error != before.error &&
                   (before.valid || before.error == EnvironmentError::Waiting)) {
            ESP_LOGW(tag, "%s invalid, error=%u", name, static_cast<unsigned>(after.error));
        }
    }
};

void run(void *)
{
    Port room{static_cast<uart_port_t>(board::environment_uart), board::deploy.environment_rx, "ROOM"};
    Port tank{static_cast<uart_port_t>(board::hopper_uart), board::deploy.hopper_rx, "TANK"};
    vTaskDelay(pdMS_TO_TICKS(board::deploy_peripheral_settle_ms));
    int64_t next_stats = esp_timer_get_time() / 1000 + stats_ms;
    uint32_t previous_room_errors = 0, previous_tank_errors = 0;
    for (;;) {
        const auto now = esp_timer_get_time() / 1000;
        room.poll(now);
        tank.poll(now);
        system_state::publish_environment_pair({room.channel.state(), tank.channel.state()});
        if (now >= next_stats) {
            const auto room_errors = room.channel.errors();
            const auto tank_errors = tank.channel.errors();
            if (room_errors != previous_room_errors || tank_errors != previous_tank_errors) {
                ESP_LOGW(tag, "errors total ROOM=%" PRIu32 " TANK=%" PRIu32, room_errors, tank_errors);
            }
            previous_room_errors = room_errors;
            previous_tank_errors = tank_errors;
            next_stats = now + stats_ms;
        }
        vTaskDelay(pdMS_TO_TICKS(20));
    }
}
}

esp_err_t start()
{
    system_state::EnvironmentState state;
    state.error = EnvironmentError::Waiting;
    system_state::publish_environment_pair({state, state});
    if (xTaskCreate(run, "uart_environment", 3072, nullptr, 2, nullptr) == pdPASS) return ESP_OK;
    state.error = EnvironmentError::TaskUnavailable;
    system_state::publish_environment_pair({state, state});
    return ESP_ERR_NO_MEM;
}

}
