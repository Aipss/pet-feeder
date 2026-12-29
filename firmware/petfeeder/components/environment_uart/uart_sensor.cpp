#include "sense_diag.hpp"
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

struct Port {
    uart_port_t uart;
    int rx;
    const char *name;
    Channel channel{};
    QueueHandle_t events = nullptr;
    int64_t retry_at = 0;
    bool installed = false;
    uint32_t reads = 0, rx_bytes = 0;
    uint32_t fifo_overflow = 0, buffer_full = 0, frame_error = 0, parity_error = 0, breaks = 0;
    uint32_t parsed = 0, bad = 0;
    int first_count = 0;
    bool stale_logged = false;

    void log(const char *reason, int read_result, bool before_read = false) const
    {
        ESP_LOGI(tag, "%s %s read_pending=%d read_ret=%d reads=%" PRIu32 " bytes=%" PRIu32
                 " first_n=%d fifo_ovf=%" PRIu32 " buf_full=%" PRIu32
                 " frame_err=%" PRIu32 " parity_err=%" PRIu32 " break=%" PRIu32
                 " parsed=%" PRIu32 " bad=%" PRIu32 " partial=%zu",
                 name, reason, before_read, read_result, reads, rx_bytes, first_count,
                 fifo_overflow, buffer_full, frame_error, parity_error, breaks,
                 parsed, bad, channel.partial_length());
    }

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
        } else {
            channel.transport_error(EnvironmentError::Bus);
            retry_at = now + retry_ms;

        }
    }

    void poll(int64_t now)
    {
        if (!installed) {
            if (now >= retry_at) init(now);
            return;
        }

        uart_event_t event{};
        for (int i = 0; i < 12 && xQueueReceive(events, &event, 0) == pdTRUE; ++i) {
            switch (event.type) {
            case UART_FIFO_OVF: ++fifo_overflow; break;
            case UART_BUFFER_FULL: ++buffer_full; break;
            case UART_FRAME_ERR: ++frame_error; break;
            case UART_PARITY_ERR: ++parity_error; break;
            case UART_BREAK: ++breaks; break;
            default: continue;
            }
            std::size_t buffered = 0;
            const auto buffered_status = uart_get_buffered_data_len(uart, &buffered);
            const bool overflow = event.type == UART_FIFO_OVF || event.type == UART_BUFFER_FULL;
            const auto flush_status = uart_flush_input(uart);
            ESP_LOGW(tag, "%s hw_event=%d buffered_before_flush=%zu buffered_status=%s flush=%s",
                     name, event.type, buffered, esp_err_to_name(buffered_status),
                     esp_err_to_name(flush_status));
            log("hardware_error_before_read", 0, true);
            channel.transport_error(overflow ? EnvironmentError::Overflow : EnvironmentError::Bus);
            break;
        }

        uint8_t bytes[128];
        ++reads;
        const int count = uart_read_bytes(uart, bytes, sizeof(bytes), 0);
        if (count < 0) {
            log("read_error", count);
            channel.transport_error(EnvironmentError::Bus);
            uart_driver_delete(uart);
            events = nullptr;
            installed = false;
            retry_at = now + retry_ms;
        }
        if (count > 0) {
            rx_bytes += count;
            if (first_count == 0) {
                first_count = count;
                const auto prefix_size = count < 32 ? count : 32;
                ESP_LOGI(tag, "%s first_rx read_ret=%d first_n=%d", name, count, first_count);
                ESP_LOG_BUFFER_HEX_LEVEL(tag, bytes, prefix_size, ESP_LOG_INFO);
                log("first_rx_stats", count);
            }
        }
        for (int i = 0; i < count; ++i) {
            const auto result = channel.push(bytes[i], now);
            if (result == FrameResult::Sample) {
                if (++parsed == 1) log("first_valid_frame", count);
            } else if (result == FrameResult::Invalid || result == FrameResult::Overflow) {
                if (++bad == 1) {
                    log(result == FrameResult::Overflow ? "first_parser_overflow" :
                                                         "first_parser_invalid", count);
                }
            }
        }
        channel.tick(now, CONFIG_PETFEEDER_UART_ENV_STALE_MS);
        if (!stale_logged && channel.state().error == EnvironmentError::Stale) {
            stale_logged = true;
            log("first_stale", count);
        }
    }
};

void run(void *)
{
    Port room{static_cast<uart_port_t>(board::environment_uart), board::deploy.environment_rx, "ROOM"};
    Port tank{static_cast<uart_port_t>(board::hopper_uart), board::deploy.hopper_rx, "TANK"};
    int64_t report_at = 10000;
    vTaskDelay(pdMS_TO_TICKS(board::deploy_peripheral_settle_ms));
    for (;;) {
        const auto now = esp_timer_get_time() / 1000;
        room.poll(now);
        tank.poll(now);
        if (now >= report_at) {
            for (const Port *port : {&room, &tank}) {
                const auto &s = port->channel.state();
                ESP_LOGI(tag, "%s sample_time_ms=%" PRId64 " valid=%d parsed=%" PRIu32 " bad=%" PRIu32,
                         port->name, s.sample_time_ms, s.valid, port->parsed, port->bad);
            }
            W2_DIAG("uart");
            report_at = now + 10000;
        }
        system_state::publish_environment_pair({room.channel.state(), tank.channel.state()});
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
