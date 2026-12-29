#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "board.hpp"
#include "bench_usb.hpp"
#include "usb_r2.hpp"
#include "pwm.hpp"
#include "driver/gpio.h"
#include "driver/ledc.h"
#include "hal/gpio_ll.h"
#include "driver/usb_serial_jtag_select.h"
#include "esp_freertos_hooks.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "esp_system.h"
#include "esp_log.h"
#include "soc/gpio_reg.h"
#include "soc/io_mux_reg.h"
#include "gpio_diag.hpp"
#include <cstdio>
#include <atomic>

#if !CONFIG_PF_R3_DIAG || !CONFIG_PETFEEDER_BOARD_DEPLOY || CONFIG_PETFEEDER_NETWORK || \
    CONFIG_PETFEEDER_SERVO || CONFIG_PETFEEDER_FEEDING || CONFIG_PETFEEDER_DISPENSE || \
    !CONFIG_LEDC_CTRL_FUNC_IN_IRAM || !CONFIG_GPIO_CTRL_FUNC_IN_IRAM || !CONFIG_ESP_CONSOLE_SECONDARY_NONE
#error Requires locked offline deploy with IRAM cutoff and exclusive USB
#endif
namespace petfeeder::bench {
namespace {
constexpr auto en=GPIO_NUM_1, pwm=GPIO_NUM_2;
constexpr auto mode=LEDC_LOW_SPEED_MODE;
constexpr auto timer=LEDC_TIMER_1;
constexpr auto channel=LEDC_CHANNEL_1;
static_assert(board::pins.servo_en==en && board::pins.servo_pwm==pwm);
static_assert(board::servo_ledc_timer==timer && board::servo_ledc_channel==channel &&
              board::valid_ledc(timer,channel) && board::servo_pwm_hz==50 && configTICK_RATE_HZ==100);

// Separate release boundary. Keep hardware paths in the linked audit image,
// even though no bench permission is granted via firmware, host or NVS.
[[gnu::noipa]] motion::Permit release() { return {}; }
struct Hardware {
    // Preparation runs outside the critical section while EN is inhibited.
    std::atomic<bool> routed{}, configuring{};
    unsigned pending{};
    bool first_in{}, first_out{}, rewritten{};
    [[gnu::always_inline]] bool expected(bool on) const {
        const auto r=Registers::capture();
        const bool route = routed ?
            ((r.route2&0xfff)==LEDC_LS_SIG_OUT1_IDX && !r.held(RTC_CNTL_TOUCH_PAD2_HOLD_M)) :
            r.gpio2() && !(r.in&4);
        return (route || (configuring && !on)) && bool(r.in&2)==on && bool(r.out&2)==on &&
            (r.oe&2) && (r.mux&(MCU_SEL_M|FUN_IE_M|FUN_PD_M|FUN_PU_M))==
            ((PIN_FUNC_GPIO<<MCU_SEL_S)|FUN_IE_M) && (r.route&0xfff)==SIG_GPIO_OUT_IDX &&
            !(r.pin&GPIO_PIN1_PAD_DRIVER_M) && !(r.rtc1&RTC_IO_TOUCH_PAD1_MUX_SEL_M) &&
            !r.held(RTC_CNTL_TOUCH_PAD1_HOLD_M);
    }
    [[gnu::always_inline]] bool cut() {
        REG_WRITE(GPIO_OUT_W1TC_REG,2);
        const bool in=REG_READ(GPIO_IN_REG)&2;
        const bool out=REG_READ(GPIO_OUT_REG)&2;
        if (in || out) {
            REG_WRITE(GPIO_OUT_W1TC_REG,2);
            if (!rewritten) { first_in=in; first_out=out; rewritten=true; }
            return false;
        }
        return true;
    }
    [[gnu::always_inline]] bool silence() {
        if (!routed || ledc_stop(mode,channel,0)==ESP_OK) return true;
        gpio_ll_output_disable(&GPIO,pwm);
        return false;
    }
    bool init() {
        gpio_config_t cfg{};
        cfg.pin_bit_mask=BIT64(en);
        cfg.mode=GPIO_MODE_INPUT_OUTPUT;
        const bool ok=gpio_set_level(en,0)==ESP_OK && gpio_config(&cfg)==ESP_OK;
        cfg.pin_bit_mask=BIT64(pwm);
        cfg.mode=GPIO_MODE_INPUT;
        cfg.pull_down_en=GPIO_PULLDOWN_ENABLE;
        return gpio_config(&cfg)==ESP_OK && ok && Registers::capture().configured() && expected(false);
    }
    // Called by the sole USB owner before arming. No active power or pulses.
    bool prepare(unsigned us) {
        if (!motion::range(us) || !expected(false) || routed) return false;
        ledc_timer_config_t t{};
        t.speed_mode=mode;
        t.timer_num=timer;
        t.freq_hz=50;
        t.duty_resolution=LEDC_TIMER_14_BIT;
        t.clk_cfg=LEDC_USE_XTAL_CLK;
        if (ledc_timer_config(&t)!=ESP_OK || ledc_get_freq(mode,timer)!=50 ||
            ledc_timer_pause(mode,timer)!=ESP_OK || ledc_timer_rst(mode,timer)!=ESP_OK) return false;
        ledc_channel_config_t c{};
        c.gpio_num=pwm;
        c.speed_mode=mode;
        c.channel=channel;
        c.timer_sel=timer;
        configuring=true;
        routed=ledc_channel_config(&c)==ESP_OK;
        configuring=false;
        if (!routed) return false;
        // Start the high portion 12.5 ms into each frame, leaving a low margin
        // at the nominal start/end. A safety stop never waits for an edge.
        if (!silence() || ledc_set_duty_with_hpoint(mode,channel,duty(us),10240)!=ESP_OK) return false;
        pending=us;
        return expected(false);
    }
    bool prepared(unsigned us) const { return routed && pending==us && expected(false); }
    bool enable() {
        if (!expected(false)) return false;
        REG_WRITE(GPIO_OUT_W1TS_REG,2);
        return expected(true);
    }
    bool start() {
        return expected(true) && ledc_update_duty(mode,channel)==ESP_OK &&
               ledc_timer_resume(mode,timer)==ESP_OK;
    }
} io;
motion::Servo<Hardware> servo(io);
portMUX_TYPE lock=portMUX_INITIALIZER_UNLOCKED;
void IRAM_ATTR tick() {
    portENTER_CRITICAL_ISR(&lock);
    servo.tick(esp_timer_get_time());
    portEXIT_CRITICAL_ISR(&lock);
}
void shutdown() {
    portENTER_CRITICAL(&lock);
    servo.servo_shutdown(esp_timer_get_time(),motion::End::hardware);
    portEXIT_CRITICAL(&lock);
}
struct Message { char data[384]; };
QueueHandle_t events, logs;
std::atomic<bool> quiet{};
int sink(const char *fmt, va_list args) {
    if (quiet) return 0;
    Message msg{};
    int n=vsnprintf(msg.data,sizeof msg.data,fmt,args);
    return n>0 && size_t(n)<sizeof msg.data && xQueueSend(logs,&msg,0)==pdTRUE ? n : 0;
}
void tx(void*) {
    Message msg;
    for (;;) {
        bool control=xQueueReceive(events,&msg,0)==pdTRUE;
        if (!control && xQueueReceive(logs,&msg,0)!=pdTRUE) { vTaskDelay(1); continue; }
        const int n=strlen(msg.data);
        if (usb_serial_jtag_write_bytes(msg.data,n,1)!=n && control) shutdown();
    }
}
void report(const char *event) {
    portENTER_CRITICAL(&lock);
    auto s=servo.servo_get_status();
    bool level=REG_READ(GPIO_IN_REG)&2;
    bool in=io.first_in, out=io.first_out, rewrite=io.rewritten;
    quiet=servo.live();
    portEXIT_CRITICAL(&lock);
    Message msg{};
    snprintf(msg.data,sizeof msg.data,
        "\n@ACT ACT01-PWM-HOLD %s state=%u reason=%u token=%u us=%u ms=%u seq=%u GPIO1=%u "
        "first_bad_in=%u first_bad_out=%u rewrite=%u begin=%lld end=%lld rail=unknown #\n",
        event,unsigned(s.state),unsigned(s.end),s.token,s.pulse_us,s.duration_ms,s.seq,
        level,in,out,rewrite,(long long)s.first,(long long)s.last);
    if (xQueueSend(events,&msg,0)!=pdTRUE) shutdown();
}
void dispatch(const char *line) {
    if (line && (!strcmp(line,"STOP") || !strcmp(line,"servo stop") || !strcmp(line,"servo power off"))) {
        portENTER_CRITICAL(&lock);
        servo.servo_stop(esp_timer_get_time());
        portEXIT_CRITICAL(&lock);
        return report("stop");
    }
    if (line && !strcmp(line,"pwm status")) return report("status");
    const bool arm=line && !strncmp(line,"pwm arm ",8);
    const bool go=line && !strncmp(line,"pwm GO ",7);
    const bool beat=line && !strncmp(line,"pwm beat ",9);
    const char *p=arm?line+8:go?line+7:beat?line+9:"";
    unsigned a=usb::number(p), b=(!go && a && *p==' ')?usb::number(++p):0;
    bool valid=a && !*p && (go || b);
    const auto permit=release();
    const unsigned nonce=arm ? esp_random()|1u : 0;
    portENTER_CRITICAL(&lock);
    auto state=servo.servo_get_status();
    portEXIT_CRITICAL(&lock);
    const bool prepare=valid && arm && !state.used && state.state==motion::State::off && permit.allows(a,b);
    bool prepared=prepare && io.prepare(a);
    const bool link=usb_serial_jtag_is_connected();
    portENTER_CRITICAL(&lock);
    const auto now=esp_timer_get_time();
    bool ok=false;
    if (prepare && !prepared) servo.servo_shutdown(now,motion::End::hardware);
    else if (prepared && link) ok=servo.servo_set_pulse_us(permit,a,b,nonce,now);
    else if (valid && link && go) ok=servo.go(a,now);
    else if (valid && link && beat) ok=servo.beat(a,b,now);
    else if (servo.live() || state.state==motion::State::armed) servo.servo_shutdown(now,motion::End::invalid);
    quiet=servo.live();
    portEXIT_CRITICAL(&lock);
    if (!beat || !ok) report(!ok?"denied":arm?"challenge":"enabled");
}
void rx(void*) {
    usb::Line parser;
    uint8_t data[128];
    auto previous=motion::State::off;
    for (;;) {
        int n=usb_serial_jtag_read_bytes(data,sizeof data,1);
        bool link=usb_serial_jtag_is_connected();
        portENTER_CRITICAL(&lock);
        const auto now=esp_timer_get_time();
        servo.poll(now,link);
        auto state=servo.servo_get_status().state;
        portEXIT_CRITICAL(&lock);
        if (state!=previous && (state==motion::State::off || state==motion::State::fault)) report("end");
        previous=state;
        if (!link) { parser={}; continue; }
        for (int i=0;i<n;++i) parser.feed(data[i],now,dispatch);
    }
}
}
bool take_weight(usb::Weight &) { return false; }
void release_weight() {}
void initialize() {
    if (!servo.servo_init_safe() || esp_register_shutdown_handler(shutdown)!=ESP_OK ||
        esp_register_freertos_tick_hook_for_cpu(tick,0)!=ESP_OK) return shutdown();
    usb_serial_jtag_driver_config_t cfg{.tx_buffer_size=2048,.rx_buffer_size=2048};
    events=xQueueCreate(6,sizeof(Message));
    logs=xQueueCreate(8,sizeof(Message));
    if (!events || !logs || usb_serial_jtag_driver_install(&cfg)!=ESP_OK ||
        xTaskCreatePinnedToCore(tx,"usb_tx",4096,nullptr,5,nullptr,0)!=pdPASS ||
        xTaskCreatePinnedToCore(rx,"usb_rx",5120,nullptr,6,nullptr,0)!=pdPASS) return shutdown();
    esp_log_set_vprintf(sink);
}
}
