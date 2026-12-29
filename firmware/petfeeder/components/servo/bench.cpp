#include "freertos/FreeRTOS.h"
#include "bench_usb.hpp"
#include "bench_control.hpp"
#include "board.hpp"
#include "driver/gpio.h"
#include "driver/ledc.h"
#include "esp_freertos_hooks.h"
#include "hal/gpio_ll.h"
#include "esp_log.h"
#include "esp_random.h"
#include "esp_system.h"
#include "esp_timer.h"

#if !CONFIG_PETFEEDER_HX_CAL || !CONFIG_PETFEEDER_BOARD_DEPLOY || !CONFIG_PETFEEDER_HX_RAW || \
    !CONFIG_ESP_CONSOLE_SECONDARY_USB_SERIAL_JTAG || CONFIG_PETFEEDER_NETWORK || CONFIG_PETFEEDER_ONENET || \
    !CONFIG_GPIO_CTRL_FUNC_IN_IRAM || !CONFIG_LEDC_CTRL_FUNC_IN_IRAM
#error H05-B requires offline Deploy F and IRAM shutdown support
#endif

namespace petfeeder::bench {
namespace {
constexpr auto en = GPIO_NUM_1;
constexpr auto pwm = GPIO_NUM_2;
constexpr auto speed = LEDC_LOW_SPEED_MODE;
constexpr auto timer = LEDC_TIMER_1;
constexpr auto channel = LEDC_CHANNEL_1;
static_assert(board::pins.servo_en == en && board::pins.servo_pwm == pwm);
static_assert(board::servo_ledc_timer == timer && board::servo_ledc_channel == channel);
static_assert(board::valid_ledc(timer,channel) && board::servo_pwm_hz == 50);
static_assert(configTICK_RATE_HZ >= 100);

struct Pins {
    bool routed = false;
    [[gnu::always_inline]] bool high() const { return gpio_get_level(en) != 0; }
    [[gnu::always_inline]] bool power(bool on) {
        return gpio_set_level(en,on) == ESP_OK && high() == on;
    }
    [[gnu::always_inline]] bool silence() {
        if (!routed || ledc_stop(speed,channel,0) == ESP_OK) return true;
        // Fail closed even if the LEDC driver refuses the stop. R20 biases U3.A.
        gpio_ll_output_disable(&GPIO, pwm);
        return false;
    }
    bool output() { return routed && ledc_update_duty(speed,channel) == ESP_OK; }

    // USB owner only, with EN low and no live trial. No GPIO2 routing for B1.
    bool prepare(unsigned us) {
        if (high() || !silence()) return false;
        if (!us) return true;
        if (!routed) {
            ledc_timer_config_t t{};
            t.speed_mode = speed;
            t.timer_num = timer;
            t.duty_resolution = LEDC_TIMER_14_BIT;
            t.freq_hz = 50;
            t.clk_cfg = LEDC_USE_XTAL_CLK;
            if (ledc_timer_config(&t) != ESP_OK || ledc_get_freq(speed,timer) != 50) return false;
            ledc_channel_config_t c{};
            c.gpio_num = pwm;
            c.speed_mode = speed;
            c.channel = channel;
            c.timer_sel = timer;
            if (ledc_channel_config(&c) != ESP_OK) return false;
            routed = true;
        }
        return silence() && ledc_set_duty(speed,channel,duty(us)) == ESP_OK;
    }
} pins;
Control<Pins> control{pins};
portMUX_TYPE mux = portMUX_INITIALIZER_UNLOCKED;
constexpr char tag[] = "H05-B";

void IRAM_ATTR tick() {
    portENTER_CRITICAL_ISR(&mux);
    control.check(esp_timer_get_time());
    portEXIT_CRITICAL_ISR(&mux);
}
void shutdown() {
    portENTER_CRITICAL(&mux);
    control.stop(esp_timer_get_time(),Reason::hardware);
    portEXIT_CRITICAL(&mux);
}
void report(const char *event) {
    portENTER_CRITICAL(&mux);
    const auto state = control.state;
    const auto reason = control.reason;
    const auto trial = control.trial;
    const auto token = state == State::armed ? control.token : 0;
    const bool high = pins.high();
    portEXIT_CRITICAL(&mux);
    constexpr const char *states[] = {"off","armed","settling","running","fault"};
    constexpr const char *reasons[] = {"idle","done","stopped","lost","expired","invalid","hardware"};
    ESP_LOGI(tag,"%s state=%s reason=%s EN=%d stage=%u us=%u ms=%u token=%u",
             event, states[int(state)], reasons[int(reason)], high, unsigned(trial.stage),
             trial.us,trial.ms,token);
}
}

void initialize() {
    gpio_config_t cfg{};
    cfg.pin_bit_mask = 1ULL << en;
    cfg.mode = GPIO_MODE_INPUT_OUTPUT;
    if (gpio_set_level(en,0) != ESP_OK || gpio_config(&cfg) != ESP_OK || pins.high() ||
        esp_register_shutdown_handler(shutdown) != ESP_OK ||
        esp_register_freertos_tick_hook_for_cpu(tick,0) != ESP_OK) shutdown();
    report("offline-locked");
}

void poll() {
    static State last = State::off;
    portENTER_CRITICAL(&mux);
    control.poll(esp_timer_get_time());
    const auto state = control.state;
    portEXIT_CRITICAL(&mux);
    if (state != last && (state == State::off || state == State::fault)) report("end");
    last = state;
}

bool consume(const char *s) {
    const bool servo = s && !std::strncmp(s,"servo ",6);
    const bool status = servo && !std::strcmp(s,"servo status");
    const bool stop = servo && (!std::strcmp(s,"servo stop") || !std::strcmp(s,"servo power off"));
    const bool go = servo && !std::strncmp(s,"servo go ",9);
    const bool beat = servo && !std::strncmp(s,"servo beat ",11);
    const Trial trial = servo ? parse(s) : Trial{};
    unsigned key = 0;
    const char *arg = (go || beat) ? s + (go ? 9 : 11) : "";
    const bool valid = number(arg,key) && !*arg;
    portENTER_CRITICAL(&mux);
    const auto now = esp_timer_get_time();
    control.check(now);
    const bool idle = control.state == State::off && now >= control.cooldown;
    const bool busy = control.live() || control.state == State::armed;
    bool accepted = false;
    if (stop) control.stop(now,Reason::stopped);
    else if (go && valid) accepted = control.go(key,now);
    else if (beat && valid) control.beat(key,now);
    else if (!status && (busy || (servo && !trial.valid()))) control.stop(now,Reason::invalid);
    portEXIT_CRITICAL(&mux);
    if (!servo) return busy; // Never execute a weight write interleaved with a trial.
    if (idle && trial.valid()) {
        const auto nonce = esp_random() | 1U;
        const bool prepared = pins.prepare(trial.us);
        portENTER_CRITICAL(&mux);
        if (!prepared) control.stop(esp_timer_get_time(),Reason::hardware);
        else accepted = control.arm(trial,nonce,esp_timer_get_time());
        portEXIT_CRITICAL(&mux);
    }
    if (!beat) report(status ? "status" : stop ? "stop" : accepted ? "accepted" : "denied");
    return true;
}
}
