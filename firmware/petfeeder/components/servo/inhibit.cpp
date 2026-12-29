#include "inhibit.hpp"
#include "board.hpp"
#include "driver/gpio.h"
#include "driver/ledc.h"
#include "esp_log.h"

#if !CONFIG_PETFEEDER_HX_CAL || !CONFIG_PETFEEDER_BOARD_DEPLOY || CONFIG_PETFEEDER_SERVO
#error H05-A requires locked Deploy F
#endif

namespace petfeeder::servo {
namespace {
constexpr auto en = static_cast<gpio_num_t>(board::pins.servo_en);
constexpr auto timer_id = static_cast<ledc_timer_t>(board::servo_ledc_timer);
static_assert(en == GPIO_NUM_1 && board::pins.servo_pwm == 2);
struct Hardware {
    Result reject(const char *request, Result why) {
        ESP_LOGW("H05-A", "%s request denied (%d)", request, static_cast<int>(why));
        return why;
    }
    bool low() {
        gpio_config_t cfg{};
        cfg.pin_bit_mask = 1ULL << en;
        cfg.mode = GPIO_MODE_INPUT_OUTPUT;
        return gpio_set_level(en, 0) == ESP_OK && gpio_config(&cfg) == ESP_OK &&
               gpio_get_level(en) == 0;
    }
    bool timer(Timing t) {
        ledc_timer_config_t cfg{};
        cfg.speed_mode = LEDC_LOW_SPEED_MODE;
        cfg.timer_num = timer_id;
        cfg.duty_resolution = static_cast<ledc_timer_bit_t>(t.bits);
        cfg.freq_hz = t.hz;
        cfg.clk_cfg = LEDC_AUTO_CLK;
        return ledc_timer_config(&cfg) == ESP_OK;
    }
    bool pause() { return ledc_timer_pause(LEDC_LOW_SPEED_MODE, timer_id) == ESP_OK; }
};
}

void initialize_inhibit()
{
    static Hardware hw;
    static Inhibit<Hardware> guard(hw);
    constexpr Timing timing{board::servo_pwm_hz, 14};
    const auto init = guard.init(timing);
    const auto stopped = guard.stop();
    const auto off = guard.off();
    ESP_LOGI("H05-A", "init=%s GPIO1 low/readback=%s GPIO2 reserved, PWM disconnected "
             "timer1=%uHz/%ubit stop=%s rail=unknown lock=closed EN/PWM requests=deny",
             init == Result::ok ? "ok" : "fault", off == Result::ok ? "ok" : "failed",
             timing.hz, timing.bits, stopped == Result::ok ? "ok" : "failed");
    if (guard.fault()) ESP_LOGE("H05-A", "inhibit fault latched");
}
}
