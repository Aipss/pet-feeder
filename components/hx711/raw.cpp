#include "board.hpp"
#include "hx711.hpp"
#include "raw.hpp"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/task.h"

namespace petfeeder::hx711 {
namespace {
struct Channel {
    const char *name;
    Hx711 device;
    RawStats stats{};
    bool online = false;

    void sample()
    {
        if (!online) return;
        int32_t code = 0;
        auto result = device.poll(esp_timer_get_time()/1000, code);
        stats.update(result, code, esp_timer_get_time());
    }

    void report()
    {
        auto &s = stats;
        ESP_LOGI("hx_raw", "%s init=%d raw=%ld us=%lld raw_valid=%d n=%u timeout=%u fault=%u dt_us=%lld mSPS=%u win=%u range=%ld..%ld stack=%u",
                 name, online, long(s.raw), (long long)s.stamp, s.valid, s.count,
                 s.timeouts, s.faults, (long long)s.interval, s.milli_sps(), s.window,
                 long(s.low), long(s.high), unsigned(uxTaskGetStackHighWaterMark(nullptr)));
        s.clear_window();
    }
};

void raw_task(void *)
{
    vTaskDelay(pdMS_TO_TICKS(board::deploy_peripheral_settle_ms));
    Channel channels[] = {
        {"TANK", Hx711(board::HOPPER_HX711_SCK, board::HOPPER_HX711_DOUT)},
        {"BOWL", Hx711(board::BOWL_HX711_SCK, board::BOWL_HX711_DOUT)}
    };
    for (auto &c : channels) c.online = c.device.init(esp_timer_get_time()/1000) == ESP_OK;
    auto last = esp_timer_get_time();
    for (;;) {
        for (auto &c : channels) c.sample();
        auto now = esp_timer_get_time();
        if (now - last >= 1000000) {
            for (auto &c : channels) c.report();
            last = now;
        }
        vTaskDelay(1);
    }
}
}

void start_raw()
{
    static StackType_t stack[4096 / sizeof(StackType_t)];
    static StaticTask_t task;
    if (!xTaskCreateStatic(raw_task, "hx_raw", sizeof(stack), nullptr, 3, stack, &task))
        ESP_LOGE("hx_raw", "task creation failed");
}
}
