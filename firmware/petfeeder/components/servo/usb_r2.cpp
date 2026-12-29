#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "bench_usb.hpp"
#include "usb_r2.hpp"
#include "board.hpp"
#include "driver/gpio.h"
#include "driver/usb_serial_jtag_select.h"
#include "esp_freertos_hooks.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_random.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "soc/io_mux_reg.h"
#include "soc/gpio_reg.h"
#if CONFIG_PF_R3_DIAG
#include "gpio_diag.hpp"
#endif
#include <atomic>
#include <cstdio>
#include <cinttypes>

#if !CONFIG_PETFEEDER_BOARD_DEPLOY || !CONFIG_PETFEEDER_HX_CAL || !CONFIG_PETFEEDER_HX_RAW || \
    !CONFIG_ESP_CONSOLE_SECONDARY_NONE || !CONFIG_ESP_CONSOLE_UART_DEFAULT || CONFIG_PETFEEDER_USB_DEBUG || \
    CONFIG_PETFEEDER_NETWORK || CONFIG_PETFEEDER_ONENET || !CONFIG_GPIO_CTRL_FUNC_IN_IRAM || \
    CONFIG_PETFEEDER_SERVO || CONFIG_PETFEEDER_DISPENSE || CONFIG_PETFEEDER_FEEDING
#error R2 requires locked offline Deploy F and exclusive USB
#endif

namespace petfeeder::bench {
namespace {
using namespace usb;
#if CONFIG_PF_R2_DRY
constexpr bool dry = true;
#if CONFIG_PF_R3_DIAG
constexpr char profile[] = "H05-B1-PWR-R3-DRY";
#else
constexpr char profile[] = "H05-B1-PWR-R2-DRY";
#endif
#else
constexpr bool dry = false;
#if CONFIG_PF_R3_DIAG
constexpr char profile[] = "H05-B1-PWR-R3";
#else
constexpr char profile[] = "H05-B1-PWR-R2";
#endif
#endif
constexpr auto en = GPIO_NUM_1;
constexpr auto sense = GPIO_NUM_2;
static_assert(board::pins.servo_en == en && board::pins.servo_pwm == sense);
static_assert(configTICK_RATE_HZ == 100 && CONFIG_ESP_MAIN_TASK_AFFINITY == 0);

struct Pins {
#if CONFIG_PF_R3_DIAG
    mutable bool requested{};
    [[gnu::always_inline]] Registers registers() const { return Registers::capture(); }
    [[gnu::always_inline]] bool latch() const { return REG_READ(GPIO_OUT_REG) & BIT(1); }
#endif
    [[gnu::always_inline]] int64_t time() const { return esp_timer_get_time(); }
    [[gnu::always_inline]] bool read() const { return REG_READ(GPIO_IN_REG) & BIT(1); }
    [[gnu::always_inline]] bool write(bool high) const {
#if CONFIG_PF_R3_DIAG
        requested = high;
#endif
        // W1TC never modifies other pins. The dry image has no W1TS path.
        if constexpr (!dry) {
            if (high) {
                REG_WRITE(GPIO_OUT_W1TS_REG, BIT(1));
                return true;
            }
        }
        REG_WRITE(GPIO_OUT_W1TC_REG, BIT(1));
        return !high;
    }
    [[gnu::always_inline]] bool input_only() const {
        const auto mux = REG_READ(IO_MUX_GPIO2_REG);
        const auto route = REG_READ(GPIO_FUNC2_OUT_SEL_CFG_REG);
        return ((mux & MCU_SEL_M) >> MCU_SEL_S) == PIN_FUNC_GPIO && (mux & FUN_IE_M) &&
               (route & GPIO_FUNC2_OEN_SEL) && !(route & GPIO_FUNC2_OEN_INV_SEL) &&
               !(REG_READ(GPIO_ENABLE_REG) & BIT(2)) && !(REG_READ(GPIO_IN_REG) & BIT(2));
    }
} pins;
Guard<Pins,dry,true> guard{pins};
portMUX_TYPE lock = portMUX_INITIALIZER_UNLOCKED;

void IRAM_ATTR tick() {
    portENTER_CRITICAL_ISR(&lock);
#if CONFIG_PF_R3_DIAG
    guard.check(pins.time(),true);
#else
    guard.check(pins.time());
#endif
    portEXIT_CRITICAL_ISR(&lock);
}

void shutdown() {
    portENTER_CRITICAL(&lock);
    guard.off(pins.time(),Cause::internal);
    portEXIT_CRITICAL(&lock);
}

template<class T, unsigned N>
struct Queue {
    StaticQueue_t control;
    uint8_t storage[sizeof(T)*N];
    QueueHandle_t handle{};
    void init() { handle = xQueueCreateStatic(N,sizeof(T),storage,&control); }
    bool put(const T &item) { return xQueueSend(handle,&item,0) == pdTRUE; }
    bool take(T &item) { return handle && xQueueReceive(handle,&item,0) == pdTRUE; }
};

struct Metrics {
    unsigned bytes{}, commands{}, bad{}, backlog{}, peak{}, rejected{};
    int64_t service{};
} rx;
struct Snapshot {
    const char *event;
    Phase phase;
    Cause cause;
    bool level, input, high, low, quiet;
    unsigned id, ms, beats, valid, invalid, seq, missing;
    int64_t start, stop, gap, at;
    Metrics metrics;
#if CONFIG_PF_R3_DIAG
    Registers reg;
    decltype(guard.trace) trace;
    bool requested;
#endif
};
struct Log { char line[384]; };
Queue<Weight,4> weights;
Queue<Snapshot,6> replies;
Queue<Log,8> logs;
std::atomic<unsigned> log_drop{}, lost{}, truncated{}, weight_gap{};
std::atomic<bool> quiet{}, reserved{};
TaskHandle_t reader;
unsigned seen;

// RX is the sole producer of control snapshots. Only the tick can change
// the guard during a command. Snapshot before accepting the next command.
void report(const char *event = nullptr) {
    portENTER_CRITICAL(&lock);
    const auto g = guard;
#if CONFIG_PF_R3_DIAG
    const auto reg = pins.registers();
    const bool level = reg.in & 2, input = reg.gpio2() && !(reg.in & 4);
    const bool requested = pins.requested;
#else
    const bool level = pins.read(), input = pins.input_only();
#endif
    const auto at = pins.time();
    portEXIT_CRITICAL(&lock);
    if (seen != g.events) {
        seen = g.events;
        if (!event) event = "end";
    }
    if (!event) return;
    Snapshot s{event,g.phase,g.cause,level,input,g.high_seen,g.low_seen,quiet.load(),
               g.previous,g.ms,g.received,g.valid,g.invalid,g.last_seq,g.missing,
               g.started,g.stopped,g.max_gap,at,rx
#if CONFIG_PF_R3_DIAG
               ,reg,g.trace,requested
#endif
    };
    if (!g.busy()) quiet = false;
    if (!replies.put(s)) ++lost;
}

int log_sink(const char *fmt, va_list args) {
    if (quiet) { ++log_drop; return 0; }
    Log msg{};
    int n = vsnprintf(msg.line,sizeof msg.line,fmt,args);
    if (n <= 0 || size_t(n) >= sizeof msg.line || !logs.put(msg)) ++log_drop;
    return n;
}

void transmit(void *) {
    constexpr const char *phases[] = {"off","armed","on","fault"};
    constexpr const char *causes[] = {"idle","manual_stop","deadline","authorization_expired",
        "heartbeat_timeout","invalid_request","gpio_readback_fault","internal_fault",
        "usb_disconnected","internal_fault"};
    static unsigned failures = 0;
    static int64_t max_write = 0;
    for (;;) {
        Snapshot s;
        Log msg;
#if CONFIG_PF_R3_DIAG
        static char frame[1952]; // one TX owner, below driver ring capacity
#else
        char frame[832];
#endif
        const bool control = replies.take(s);
        const char *data = frame;
        int n;
        if (control) {
#if CONFIG_PF_R2_DRY
            if (!strcmp(s.event,"stall")) { vTaskDelay(pdMS_TO_TICKS(250)); continue; }
#endif
            const auto &m = s.metrics;
            n = snprintf(frame,sizeof frame,
                "\n@R2 %s %s id=%u state=%s GPIO1=%u GPIO2=%s fault=%u reason=%s ms=%u "
                "start_us=%" PRId64 " off_us=%" PRId64 " high_read=%u low_read=%u at_us=%" PRId64 " "
                "beats=%u valid=%u invalid=%u seq=%u missing=%u gap_us=%" PRId64 " "
                "rx=%u cmds=%u malformed=%u service_us=%" PRId64 " backlog=%u peak=%u reject=%u "
                "weight_us=%u tx_fail=%u tx_us=%" PRId64 " lost=%u trunc=%u log_drop=%u "
                "rx_stack=%u tx_stack=%u heap_min=%u quiet=%u rail=unknown #\n",
                profile,s.event,s.id,phases[int(s.phase)],s.level,s.input?"input/0":"unsafe",
                s.phase==Phase::fault,causes[int(s.cause)],s.ms,s.start,s.stop,s.high,s.low,s.at,
                s.beats,s.valid,s.invalid,s.seq,s.missing,s.gap,m.bytes,m.commands,m.bad,
                m.service,m.backlog,m.peak,m.rejected,weight_gap.load(),failures,max_write,
                lost.load(),truncated.load(),log_drop.load(),unsigned(uxTaskGetStackHighWaterMark(reader)),
                unsigned(uxTaskGetStackHighWaterMark(nullptr)),
                unsigned(heap_caps_get_minimum_free_size(MALLOC_CAP_INTERNAL)),s.quiet);
#if CONFIG_PF_R3_DIAG
            if (n < 3 || size_t(n) >= sizeof frame) { ++truncated; continue; }
            n -= 2; // replace final "#\n" in the same bounded frame
            const auto &r = s.reg;
            const auto &d = s.trace;
            int extra = snprintf(frame+n,sizeof frame-n,
                "requested_level=%u output_latch=%u input_level=%u input_enable=%u output_enable=%u "
                "gpio_function=%u gpio_matrix_output=%u gpio_hold=%u drive_strength=%u gpio2_mode=%s "
                "config_ok=%u raw_in=%u raw_out=%u raw_oe=%u mux1=%u route1=%u pin1=%u mux2=%u route2=%u "
                "hold=%u pwc=%u rtc_valid=%u rtc1=%u rtc2=%u "
                "off_applied=%u low_now=%u trigger=%s result=%s pending=%u inject=%u "
                "samples=%u first_input=%u first_latch=%u first_physical=%u input_bits=%u latch_bits=%u "
                "first_us=%" PRId64 " anomaly_us=%" PRId64 " first_low_us=%" PRId64 " first_low_n=%u "
                "last_us=%" PRId64 " rebound=%u retries=%u extra_off=%u pre_fault=%u #\n",
                s.requested,!!(r.out&2),!!(r.in&2),!!(r.mux&FUN_IE_M),!!(r.oe&2),
                unsigned((r.mux&MCU_SEL_M)>>MCU_SEL_S),unsigned(r.route&GPIO_FUNC1_OUT_SEL_M),
                r.held(RTC_CNTL_TOUCH_PAD1_HOLD_M),unsigned((r.mux&FUN_DRV_M)>>FUN_DRV_S),
                r.gpio2()?"input_pd":"unsafe",r.configured(),r.in,r.out,r.oe,r.mux,r.route,r.pin,
                r.mux2,r.route2,r.hold,r.pwc,!!(r.clk&SENS_IOMUX_CLK_EN_M),r.rtc1,r.rtc2,
                !strcmp(s.event,"off"),!(r.in&2),causes[int(d.trigger)],d.result(),d.pending(),d.inject,
                d.samples,d.input_bits&1,d.latch_bits&1,d.first_physical,d.input_bits,d.latch_bits,
                d.first_us,d.anomaly_us,d.first_low_us,d.first_low_n,d.last_us,d.rebound,d.retries,
                d.extra_off,d.pre_fault);
            if (extra <= 0) { ++truncated; continue; }
            n += extra;
#endif
            if (n <= 0 || size_t(n) >= sizeof frame) { ++truncated; continue; }
        } else if (logs.take(msg)) {
            data = msg.line;
            n = strlen(data);
        } else {
            vTaskDelay(1);
            continue;
        }
        const auto before = pins.time();
        int written = usb_serial_jtag_write_bytes(data,n,1);
        const auto elapsed = pins.time()-before;
        if (elapsed > max_write) max_write = elapsed;
        if (written != n) {
            ++failures;
            if (!control) ++log_drop;
            else if (written) ++truncated;
            else ++lost;
        }
    }
}

void dispatch(const char *line) {
    ++rx.commands;
    if (!line) ++rx.bad;
    const auto r = decode<dry>(line);
    const bool link = usb_serial_jtag_is_connected();
    portENTER_CRITICAL(&lock);
    guard.link(link,pins.time());
    const bool busy = guard.busy();
    portEXIT_CRITICAL(&lock);
    report();
    if (line && !strncmp(line,"weight ",7)) {
        Weight item;
        item.reserved = !readonly(line);
        if (item.reserved && (busy || reserved.exchange(true))) {
            ++rx.rejected;
            report("busy");
            return;
        }
        strcpy(item.text,line); // Line limits payload to 63 printable bytes
        if (!weights.put(item)) {
            if (item.reserved) reserved = false;
            ++rx.rejected;
            report("full");
        } else {
            unsigned depth = uxQueueMessagesWaiting(weights.handle);
            if (depth > rx.peak) rx.peak = depth;
        }
        return;
    }
#if CONFIG_PF_R2_DRY
#if CONFIG_PF_R3_DIAG
    if (line && busy && !strncmp(line,"usb bench inject ",17)) {
        const char *mode = line + 17;
        unsigned id = !strcmp(mode,"delayed") ? 1 : !strcmp(mode,"stuck") ? 2 :
                      !strcmp(mode,"rebound") ? 3 : 0;
        if (id) {
            portENTER_CRITICAL(&lock);
            if (guard.busy() && !guard.trace.inject) guard.trace.inject = id;
            portEXIT_CRITICAL(&lock);
            return;
        }
    }
#endif
    if (line && busy && !strcmp(line,"usb bench quiet")) { quiet = true; return; }
    if (line && busy && !strcmp(line,"usb bench stall")) { report("stall"); return; }
#endif
    if ((r.op == Op::arm || r.op == Op::simulate) && reserved) {
        report("busy");
        return;
    }
    const uint32_t nonce = r.op == Op::arm ? esp_random() : r.seq;
    portENTER_CRITICAL(&lock);
    bool ok = guard.request(r,nonce,link,pins.time());
    portEXIT_CRITICAL(&lock);
    if (r.op == Op::beat) { report(); return; }
    report(!ok ? "denied" : r.op == Op::off ? "off" : r.op == Op::status ? "status" :
           r.op == Op::arm ? "challenge" : "enabled");
}

void receive(void *) {
    ulTaskNotifyTake(pdTRUE,portMAX_DELAY); // wait for complete TX and RX initialization
    Line line;
    uint8_t bytes[128];
    int64_t last = pins.time();
    unsigned burst = 0;
    for (;;) {
        int n = usb_serial_jtag_read_bytes(bytes,sizeof bytes,1);
        const auto now = pins.time();
        if (now-last > rx.service) rx.service = now-last;
        last = now;
        const unsigned backlog = n + usb_serial_jtag_get_read_bytes_available();
        if (backlog > rx.backlog) rx.backlog = backlog;
        rx.bytes += n;
        const bool link = usb_serial_jtag_is_connected();
        portENTER_CRITICAL(&lock);
        guard.link(link,now);
        portEXIT_CRITICAL(&lock);
        report();
        if (!link) { line = {}; continue; }
        for (int i=0; i<n; ++i) line.feed(bytes[i],now,dispatch);
        if (!n) burst = 0;
        else if (++burst == 8) { burst = 0; vTaskDelay(1); }
    }
}
}

bool take_weight(usb::Weight &cmd) {
    static int64_t last;
    auto now = pins.time();
    if (last && now-last > weight_gap.load()) weight_gap = unsigned(now-last);
    last = now;
    return weights.take(cmd);
}

void release_weight() { reserved = false; }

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
    guard.off(pins.time(),preset && enabled && input && !pins.read() && pins.input_only()
              ? Cause::idle : Cause::hardware);
    if (esp_register_shutdown_handler(shutdown) != ESP_OK ||
        esp_register_freertos_tick_hook_for_cpu(tick,0) != ESP_OK) return shutdown();

    weights.init();
    replies.init();
    logs.init();
    usb_serial_jtag_driver_config_t cfg_usb{.tx_buffer_size=2048,.rx_buffer_size=2048};
    if (usb_serial_jtag_is_driver_installed() ||
        usb_serial_jtag_driver_install(&cfg_usb) != ESP_OK) return shutdown();

    static StaticTask_t tasks[2];
    static StackType_t in[3584/sizeof(StackType_t)], out[5120/sizeof(StackType_t)];
    reader = xTaskCreateStaticPinnedToCore(receive,"usb_rx",sizeof in,nullptr,6,in,&tasks[0],0);
    if (!reader || !xTaskCreateStatic(transmit,"usb_tx",sizeof out,nullptr,5,out,&tasks[1]))
        return shutdown();
    esp_log_set_vprintf(log_sink);
    xTaskNotifyGive(reader);
}
}
