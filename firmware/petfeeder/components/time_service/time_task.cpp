#include "sense_diag.hpp"
#include "time_service.hpp"
#include "trust.hpp"
#include "system_state.hpp"

#include "esp_log.h"
#include "esp_netif_sntp.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "sdkconfig.h"

#include <sys/time.h>

namespace petfeeder::time_service {
namespace {
constexpr char tag[] = "utc";
portMUX_TYPE clock_lock = portMUX_INITIALIZER_UNLOCKED;
Trust trust(true, {int64_t{CONFIG_PETFEEDER_TIME_MAX_AGE_S} * 1000, 5000});

int64_t now_ms() { return esp_timer_get_time() / 1000; }

int64_t millis(const timeval &tv)
{
    return int64_t{tv.tv_sec} * 1000 + tv.tv_usec / 1000;
}

void synced(timeval *tv)
{
    if (!tv) return;
    const auto now = now_ms();
    const auto utc = millis(*tv);
    portENTER_CRITICAL(&clock_lock);
    trust.synchronized(now, utc);
    portEXIT_CRITICAL(&clock_lock);
}

void service(bool running, bool failed = false)
{
    portENTER_CRITICAL(&clock_lock);
    trust.service(running, failed);
    portEXIT_CRITICAL(&clock_lock);
}

esp_err_t launch_sntp()
{
    if (!CONFIG_PETFEEDER_NTP_SERVER[0]) return ESP_ERR_INVALID_ARG;
    esp_sntp_config_t config = ESP_NETIF_SNTP_DEFAULT_CONFIG(CONFIG_PETFEEDER_NTP_SERVER);
    config.wait_for_sync = false;
    config.start = false;
    config.sync_cb = synced;
#if CONFIG_LWIP_SNTP_MAX_SERVERS > 1
    if (CONFIG_PETFEEDER_NTP_FALLBACK[0]) {
        config.servers[1] = CONFIG_PETFEEDER_NTP_FALLBACK;
        config.num_of_servers = 2;
    }
#endif
    auto result = esp_netif_sntp_init(&config);
    if (result != ESP_OK) return result;
    service(true);
    result = esp_netif_sntp_start();
    if (result != ESP_OK) esp_netif_sntp_deinit();
    return result;
}

void task(void *)
{
    bool running = false;
    uint32_t ip = 0;
    int64_t retry_due = 0;
    int64_t report_due = 0;
    TimeState previous;
    for (;;) {
        const auto net = system_state::read_network();
        const auto now = now_ms();
        if (running && (!net.ip_valid || net.ipv4 != ip)) {
            service(false);
            esp_netif_sntp_deinit();
            running = false;
            retry_due = 0;
        }
        if (!running && net.ip_valid && now >= retry_due) {
            const auto result = launch_sntp();
            running = result == ESP_OK;
            ip = net.ipv4;
            if (!running) {
                service(false, true);
                retry_due = now + 30000;
                ESP_LOGW(tag, "SNTP initialization: %s", esp_err_to_name(result));
            }
        }

        const auto state = system_state::read_time();
        if (state.phase != previous.phase || state.error != previous.error ||
            state.last_sync_ms != previous.last_sync_ms || now >= report_due) {
            W2_DIAG(state.utc_valid ? "utc_ok" : "utc_wait");
            ESP_LOGI(tag, "phase=%u error=%u valid=%d utc=%lld sync_age_ms=%lld",
                     static_cast<unsigned>(state.phase), static_cast<unsigned>(state.error),
                     state.utc_valid, static_cast<long long>(state.utc_seconds),
                     static_cast<long long>(state.sync_age_ms));
            report_due = now + 60000;
        }
        previous = state;
        vTaskDelay(pdMS_TO_TICKS(100));
    }
}

TimeState sample()
{
    timeval raw{};
    const auto now = now_ms();
    gettimeofday(&raw, nullptr);
    portENTER_CRITICAL(&clock_lock);
    auto state = trust.sample(now, millis(raw));
    portEXIT_CRITICAL(&clock_lock);
    return state;
}
}

esp_err_t start()
{
    if (xTaskCreate(task, "time_service", 4096, nullptr, 2, nullptr) == pdPASS) return ESP_OK;
    service(false, true);
    return ESP_ERR_NO_MEM;
}

bool trusted_utc(int64_t &utc)
{
    const auto state = sample();
    if (!state.utc_valid) return false;
    utc = state.utc_seconds;
    return true;
}
}

namespace petfeeder::system_state {
time_service::TimeState read_time()
{
    return time_service::sample();
}
}
