#include "sense_diag.hpp"
#include "network.hpp"

#include "station.hpp"
#include "system_state.hpp"

#include "esp_event.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "esp_wifi_default.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "nvs_flash.h"

#include <algorithm>
#include <atomic>
#include <cstring>

#if __has_include("wifi_credentials.private.hpp")
#include "wifi_credentials.private.hpp"
#else
inline constexpr char wifi_ssid[] = "";
inline constexpr char wifi_password[] = "";
#endif

namespace petfeeder::network {
namespace {
constexpr char tag[] = "sta";
constexpr unsigned queue_capacity = 12;
enum class EventKind { Associated, Disconnected, GotIp, LostIp };
struct Event {
    EventKind kind;
    uint16_t reason;
    uint32_t ipv4;
};
StaticQueue_t event_queue;
alignas(Event) uint8_t event_buffer[queue_capacity * sizeof(Event)];
std::atomic<bool> overflow{false};
std::atomic<bool> stop_requested{false};
std::atomic<bool> started{false};
std::atomic<bool> task_alive{false};

int64_t now_ms() { return esp_timer_get_time() / 1000; }

struct Driver {
    QueueHandle_t queue = nullptr;
    esp_netif_t *netif = nullptr;
    esp_event_handler_instance_t wifi_handler = nullptr;
    esp_event_handler_instance_t ip_handler = nullptr;
    bool initialized = false;
    bool running = false;

    ~Driver()
    {
        if (ip_handler) esp_event_handler_instance_unregister(IP_EVENT, ESP_EVENT_ANY_ID, ip_handler);
        if (wifi_handler) esp_event_handler_instance_unregister(WIFI_EVENT, ESP_EVENT_ANY_ID, wifi_handler);
        if (running) esp_wifi_stop();
        if (initialized) esp_wifi_deinit();
        if (netif) esp_netif_destroy_default_wifi(netif);
    }

    static void event(void *ctx, esp_event_base_t base, int32_t id, void *data)
    {
        const auto &driver = *static_cast<Driver *>(ctx);
        Event e{};
        if (base == WIFI_EVENT && id == WIFI_EVENT_STA_CONNECTED) {
            e.kind = EventKind::Associated;
        } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED && data) {
            e.kind = EventKind::Disconnected;
            e.reason = static_cast<const wifi_event_sta_disconnected_t *>(data)->reason;
        } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP && data) {
            auto &ip = *static_cast<const ip_event_got_ip_t *>(data);
            if (ip.esp_netif != driver.netif) return;
            e.kind = EventKind::GotIp;
            e.ipv4 = ip.ip_info.ip.addr;
        } else if (base == IP_EVENT && id == IP_EVENT_STA_LOST_IP) {
            e.kind = EventKind::LostIp;
        } else {
            return;
        }
        if (xQueueSend(driver.queue, &e, 0) != pdTRUE) overflow.store(true);
    }

    esp_err_t init()
    {
        queue = xQueueCreateStatic(queue_capacity, sizeof(Event), event_buffer, &event_queue);
        auto result = nvs_flash_init();
        if (result != ESP_OK) return result;
        result = esp_netif_init();
        if (result != ESP_OK) return result;
        result = esp_event_loop_create_default();
        if (result != ESP_OK && result != ESP_ERR_INVALID_STATE) return result;
        const esp_netif_config_t netif_config = ESP_NETIF_DEFAULT_WIFI_STA();
        netif = esp_netif_new(&netif_config);
        if (!netif) return ESP_ERR_NO_MEM;
        result = esp_netif_attach_wifi_station(netif);
        if (result != ESP_OK) return result;
        result = esp_wifi_set_default_wifi_sta_handlers();
        if (result != ESP_OK) return result;

        wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
        init.nvs_enable = 0;
        result = esp_wifi_init(&init);
        if (result != ESP_OK) return result;
        initialized = true;
        result = esp_wifi_set_storage(WIFI_STORAGE_RAM);
        if (result != ESP_OK) return result;
        result = esp_wifi_set_mode(WIFI_MODE_STA);
        if (result != ESP_OK) return result;

        wifi_config_t config{};
        std::memcpy(config.sta.ssid, wifi_ssid, std::min(sizeof(config.sta.ssid), sizeof(wifi_ssid) - 1));
        std::memcpy(config.sta.password, wifi_password,
                    std::min(sizeof(config.sta.password), sizeof(wifi_password) - 1));
        config.sta.threshold.authmode = WIFI_AUTH_WPA2_PSK;
        config.sta.pmf_cfg.capable = true;
        config.sta.sae_pwe_h2e = WPA3_SAE_PWE_BOTH;
        result = esp_wifi_set_config(WIFI_IF_STA, &config);
        if (result != ESP_OK) return result;
        result = esp_event_handler_instance_register(WIFI_EVENT, ESP_EVENT_ANY_ID, event,
                                                    this, &wifi_handler);
        if (result != ESP_OK) return result;
        result = esp_event_handler_instance_register(IP_EVENT, ESP_EVENT_ANY_ID, event,
                                                    this, &ip_handler);
        if (result != ESP_OK) return result;
        result = esp_wifi_start();
        running = result == ESP_OK;
        return result;
    }
};

bool auth_failure(uint16_t reason)
{
    return reason == WIFI_REASON_AUTH_FAIL || reason == WIFI_REASON_4WAY_HANDSHAKE_TIMEOUT ||
           reason == WIFI_REASON_HANDSHAKE_TIMEOUT ||
           reason == WIFI_REASON_NO_AP_FOUND_W_COMPATIBLE_SECURITY;
}

void publish(const NetworkState &state, NetworkState &previous)
{
    system_state::publish_network(state);
    if (state.changed_ms != previous.changed_ms || state.phase != previous.phase) {
        const esp_ip4_addr_t address{state.ipv4};
        ESP_LOGI(tag, "phase=%u error=%u ip=" IPSTR " reconnects=%lu retry_ms=%lu reason=%u",
                 static_cast<unsigned>(state.phase), static_cast<unsigned>(state.error),
                 IP2STR(&address), static_cast<unsigned long>(state.reconnects),
                 static_cast<unsigned long>(state.retry_ms), static_cast<unsigned>(state.disconnect_reason));
        if (state.phase == Phase::Online || state.phase == Phase::RetryWait) {
            constexpr auto caps = MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT;
            ESP_LOGI(tag, "internal free=%u min=%u largest=%u PSRAM free=%u",
                     static_cast<unsigned>(heap_caps_get_free_size(caps)),
                     static_cast<unsigned>(heap_caps_get_minimum_free_size(caps)),
                     static_cast<unsigned>(heap_caps_get_largest_free_block(caps)),
                     static_cast<unsigned>(heap_caps_get_free_size(MALLOC_CAP_SPIRAM)));
        }
    }
    previous = state;
}

void run_station()
{
    if (stop_requested.load()) return;
    Station station;
    NetworkState previous;
    station.start(true, valid_credentials({wifi_ssid, sizeof(wifi_ssid) - 1},
                                         {wifi_password, sizeof(wifi_password) - 1}), now_ms());
    publish(station.state(), previous);
    if (station.state().phase == Phase::Unconfigured) {
        ESP_LOGW(tag, "Missing or invalid private STA credentials");
        return;
    }
    Driver driver;
    W2_DIAG("wifi_before");
    const auto init = driver.init();
    W2_DIAG("wifi_after");
    if (init != ESP_OK) {
        ESP_LOGE(tag, "STA initialization: %s", esp_err_to_name(init));
        station.fail(Error::Initialization, now_ms());
        publish(station.state(), previous);
        return;
    }
    int64_t rssi_due = 0;
    while (!stop_requested.load()) {
        Event e;
        const bool have = xQueueReceive(driver.queue, &e, pdMS_TO_TICKS(100)) == pdTRUE;
        const auto now = now_ms();
        if (stop_requested.load()) break;
        if (overflow.exchange(false)) {
            xQueueReset(driver.queue);
            station.retry(Error::EventOverflow, now);
            esp_wifi_disconnect();
        } else if (have) {
            switch (e.kind) {
            case EventKind::Associated: station.associated(now); break;
            case EventKind::GotIp:
                station.got_ip(e.ipv4, now);
#if CONFIG_INT01B
                ++sense::wifi_connections;
#endif
                W2_DIAG("wifi_ip");
                break;
            case EventKind::LostIp: station.lost_ip(now); break;
            case EventKind::Disconnected:
                station.disconnected(e.reason, auth_failure(e.reason), now);
                break;
            }
        }
        switch (station.poll(now)) {
        case Action::Connect: {
            W2_DIAG("wifi_connect");
            const auto result = esp_wifi_connect();
            if (result == ESP_ERR_WIFI_SSID || result == ESP_ERR_WIFI_PASSWORD ||
                result == ESP_ERR_WIFI_MODE || result == ESP_ERR_WIFI_NOT_INIT) {
                station.fail(Error::Driver, now);
            } else if (result != ESP_OK) {
                station.retry(Error::Driver, now);
            }
            break;
        }
        case Action::Disconnect: esp_wifi_disconnect(); break;
        case Action::None: break;
        }
        if (station.state().phase == Phase::Online &&
            (now >= rssi_due || previous.phase != Phase::Online)) {
            wifi_ap_record_t ap{};
            const bool ok = esp_wifi_sta_get_ap_info(&ap) == ESP_OK;
            station.set_rssi(ap.rssi, ok);
            rssi_due = now + 5000;
        }
        publish(station.state(), previous);
        if (station.state().phase == Phase::Fault) return;
    }
    station.stop(now_ms());
    publish(station.state(), previous);
}

void mark_stopped()
{
    auto snapshot = system_state::read_network();
    if (snapshot.phase == Phase::Disabled) return;
    snapshot.enabled = snapshot.ip_valid = snapshot.rssi_valid = false;
    snapshot.phase = Phase::Disabled;
    snapshot.error = Error::None;
    snapshot.ipv4 = 0;
    snapshot.retry_ms = 0;
    snapshot.changed_ms = now_ms();
    system_state::publish_network(snapshot);
}

void task(void *)
{
    run_station();
    task_alive.store(false);
    if (stop_requested.load()) mark_stopped();
    vTaskDelete(nullptr);
}
}

esp_err_t start()
{
    if (started.exchange(true)) return ESP_ERR_INVALID_STATE;
    task_alive.store(true);
    if (xTaskCreate(task, "sta", 4096, nullptr, 3, nullptr) == pdPASS) return ESP_OK;
    task_alive.store(false);
    NetworkState state;
    state.enabled = true;
    state.phase = Phase::Fault;
    state.error = Error::Initialization;
    state.changed_ms = now_ms();
    system_state::publish_network(state);
    return ESP_ERR_NO_MEM;
}

void stop()
{
    stop_requested.store(true);
    if (!task_alive.load()) mark_stopped();
}
}
