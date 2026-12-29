#include "freertos/FreeRTOS.h"
#include "bench_usb.hpp"
#include "power_control.hpp"
#include "board.hpp"
#include "driver/gpio.h"
#include "driver/usb_serial_jtag.h"
#include "esp_freertos_hooks.h"
#include "esp_log.h"
#include "esp_random.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "soc/io_mux_reg.h"
#include "soc/gpio_reg.h"

#if !CONFIG_PETFEEDER_BOARD_DEPLOY || !CONFIG_PETFEEDER_HX_CAL || !CONFIG_PETFEEDER_HX_RAW || \
    !CONFIG_ESP_CONSOLE_SECONDARY_USB_SERIAL_JTAG || CONFIG_PETFEEDER_NETWORK || \
    CONFIG_PETFEEDER_ONENET || !CONFIG_GPIO_CTRL_FUNC_IN_IRAM || CONFIG_PETFEEDER_SERVO
#error Power diagnostic requires locked offline Deploy F with IRAM GPIO
#endif

namespace petfeeder::bench {
namespace {
using namespace power;
constexpr auto en = GPIO_NUM_1;
constexpr auto sense = GPIO_NUM_2;
static_assert(board::pins.servo_en == en && board::pins.servo_pwm == sense);
static_assert(configTICK_RATE_HZ >= 100);
constexpr char tag[] = "H05-B1-PWR";
struct Pins {
    [[gnu::always_inline]] int64_t time() const { return esp_timer_get_time(); }
    [[gnu::always_inline]] bool read() const { return gpio_get_level(en) != 0; }
    [[gnu::always_inline]] bool write(bool high) const { return gpio_set_level(en,high) == ESP_OK; }
    // S3 register reads only: GPIO mux, input on, OE software-controlled and disabled.
    [[gnu::always_inline]] bool input_only() const {
        const auto mux = REG_READ(IO_MUX_GPIO2_REG);
        const auto route = REG_READ(GPIO_FUNC2_OUT_SEL_CFG_REG);
        return ((mux & MCU_SEL_M) >> MCU_SEL_S) == PIN_FUNC_GPIO && (mux & FUN_IE_M) &&
               (route & GPIO_FUNC2_OEN_SEL) && !(route & GPIO_FUNC2_OEN_INV_SEL) &&
               !(REG_READ(GPIO_ENABLE_REG) & BIT(2)) && gpio_get_level(sense) == 0;
    }
} pins;
Guard<Pins> guard{pins};
portMUX_TYPE lock = portMUX_INITIALIZER_UNLOCKED;

void IRAM_ATTR tick() {
    portENTER_CRITICAL_ISR(&lock);
    guard.check(pins.time());
    portEXIT_CRITICAL_ISR(&lock);
}

void shutdown() {
    portENTER_CRITICAL(&lock);
    guard.off(pins.time(),Cause::hardware);
    portEXIT_CRITICAL(&lock);
}

// Take a consistent snapshot, never print from the ISR or inside a critical section.
void report(const char *event, bool prompt = false) {
    portENTER_CRITICAL(&lock);
    const auto now = pins.time();
    const auto g = guard;
    const int level = pins.read();
    const int input = gpio_get_level(sense);
    portEXIT_CRITICAL(&lock);
    gpio_io_config_t config{};
    const bool known = gpio_get_io_config(sense,&config) == ESP_OK;
    const char *mode = !known ? "unknown" : config.ie && !config.oe &&
        !config.oe_ctrl_by_periph && !config.oe_inv && config.fun_sel == PIN_FUNC_GPIO
        ? "input" : "unsafe";
    constexpr const char *phases[] = {"off","armed","on","fault"};
    constexpr const char *causes[] = {"idle","manual","done","expired","lost","rejected","hardware","reboot"};
    ESP_LOGI(tag,"%s stage=B1 state=%s GPIO1=%d GPIO2=%s/%d SW=%d fault=%d reason=%s "
             "ms=%u auth_ms=%u left_ms=%u high_us=%lld high_read=%d off_us=%lld low_read=%d rail=unknown",
             event, phases[int(g.phase)],level,mode,input,g.phase == Phase::on,
             g.phase == Phase::fault,causes[int(g.cause)],unsigned(g.ms),
             g.phase == Phase::armed && g.deadline > now ? unsigned((g.deadline-now)/1000) : 0U,
             g.phase == Phase::on && g.deadline > now ? unsigned((g.deadline-now)/1000) : 0U,
             (long long)g.started,g.high_seen,(long long)g.stopped,g.low_seen);
    if (prompt && g.phase == Phase::armed)
        ESP_LOGI(tag,"DISCONNECT SERVO. Confirm once within 15s: GO %u",unsigned(g.token));
}
}

void initialize() {
    const bool preset = pins.write(false);
    gpio_config_t cfg{};
    cfg.pin_bit_mask = BIT64(en);
    cfg.mode = GPIO_MODE_INPUT_OUTPUT;
    const bool enabled = gpio_config(&cfg) == ESP_OK;
    cfg.pin_bit_mask = BIT64(sense);
    cfg.mode = GPIO_MODE_INPUT;
    cfg.pull_down_en = GPIO_PULLDOWN_ENABLE;
    const bool input = gpio_config(&cfg) == ESP_OK;
    const bool safe = preset && enabled && input && !pins.read() && pins.input_only();
    guard.off(pins.time(),safe ? Cause::idle : Cause::hardware);
    if (esp_register_shutdown_handler(shutdown) != ESP_OK ||
        esp_register_freertos_tick_hook_for_cpu(tick,0) != ESP_OK) shutdown();
    report("boot");
}

void poll() {
    static unsigned seen = 0;
    const bool link = usb_serial_jtag_is_connected();
    portENTER_CRITICAL(&lock);
    guard.link(link,pins.time());
    const bool changed = seen != guard.events;
    seen = guard.events;
    portEXIT_CRITICAL(&lock);
    if (changed) report("end");
}

bool consume(const char *line) {
    const bool servo = line && !std::strncmp(line,"servo",5);
    const auto r = parse(line);
    const auto nonce = r.op == Op::arm ? esp_random() : 0U;
    const bool link = r.op != Op::off && usb_serial_jtag_is_connected();
    portENTER_CRITICAL(&lock);
    const bool busy = guard.busy();
    const bool ok = guard.request(r,nonce,link,pins.time());
    portEXIT_CRITICAL(&lock);
    if (!servo) return busy;
    if (r.op != Op::beat) {
        const char *event = !ok ? "denied" : r.op == Op::status ? "status" :
            r.op == Op::off ? "off" : r.op == Op::arm ? "challenge" : "enabled";
        report(event,ok && r.op == Op::arm);
    }
    return true;
}
}
