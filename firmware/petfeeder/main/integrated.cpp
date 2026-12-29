#include "integrated.hpp"
#include "sense_diag.hpp"
#include "status.hpp"
#include "driver/gpio.h"
#include "driver/usb_serial_jtag.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "freertos/queue.h"
#include "freertos/idf_additions.h"
#include <cstdio>
#include <cstring>
#include <cstdarg>
#if CONFIG_PETFEEDER_SENSE_IOT_FULL
#ifndef VIS04_STANDALONE
#error "FULL requires the frozen standalone observer"
#endif
#include "vision_report.hpp"
#endif

namespace petfeeder::integration {
namespace {
using namespace system_state;
struct Line { char text[320]; };
QueueHandle_t queue{};
std::atomic<unsigned> lost{};
unsigned offline{}, skipped{};
long long ms() { return esp_timer_get_time()/1000; }

// ESP-IDF log V1 sends one formatted record per call. Do not relay arbitrary
// SDK output (identity, IP or SSID). Producers never wait for a console.
int enqueue(const char *fmt, va_list args) {
    if (!strstr(fmt,"PLAN sid=") && !strstr(fmt,"STAT sid=")
        && !strstr(fmt,"MSG sid=") && !strstr(fmt,"STAMP sid=") && !strstr(fmt,"PAIR sid=")
        && !strstr(fmt,"NET reconnects=") && !strstr(fmt,"BOOT reset=")
        && !strstr(fmt,"MEM stage=") && !strstr(fmt,"inhibit readback high")) return 0;
    Line line{};
    const int n = vsnprintf(line.text, sizeof line.text, fmt, args);
    if (n <= 0) return n;
    if (!strstr(line.text, " W2: ")) return n;
    if (size_t(n) >= sizeof line.text || !queue || xQueueSend(queue, &line, 0) != pdTRUE)
        ++lost;
    return n;
}
void send(const char *line) {
    if (!usb_serial_jtag_is_connected()) ++offline;
    if (fputs(line, stdout) < 0 || fflush(stdout)) ++lost;
}
void output(const char *fmt, ...) __attribute__((format(printf,1,2)));
void output(const char *fmt, ...) {
    char line[640];
    va_list args;
    va_start(args,fmt);
    const int n=vsnprintf(line,sizeof line,fmt,args);
    va_end(args);
    if (n<=0 || size_t(n)>=sizeof line) { ++lost; return; }
    send(line);
}

void sample(bool health) {
    const auto weights = read_weight();
    const auto env = read_environment_pair();
    const auto raw = read_vision();
    const auto net = read_network();
    const auto time = read_time();
    const auto cloud = read_cloud();
    const auto feeding = read_feeding();
    const auto dispense = read_dispense();
    const ActuatorReport locked{};
    VisionReport report{};
    report.raw = raw;
    int infer = -1;
    double score = -1;
#if CONFIG_PETFEEDER_SENSE_IOT_FULL
    const auto event = vis03::latest_event();
    // The logged event is immutable. For current display recheck age against
    // the same weight copy as D1, never replace the original event samples.
    report = vision_report(raw, vis03::inspect(event, weights, ms(), -1));
    if (event.frame != raw.vision.frame_id) {
        report.fusion = {};
    } else if (!event.failure && event.captured == raw.captured_ms) {
        infer = int(event.cat + event.dog);
        score = event.best;
    }
    static uint32_t last_seq{};
    if (event.seq != last_seq) {
        skipped += uint32_t(event.seq - last_seq) - 1u;
        last_seq = event.seq;
        const auto v = vis03::behavior_view(event.result);
        const auto &b = event.bowl;
        const auto &h = event.hopper;
        output("@V4 %u %u %u %lld %lld %lld %lld %.6f %d %d %u %lld %.6f %d %d %u "
               "%d %d %d %d %d %u %u %u %u %u %u %u #\n",
               unsigned(event.boot), unsigned(event.seq), unsigned(event.frame),
               (long long)event.captured, (long long)event.inferred, (long long)event.completed,
               (long long)b.sample_time_ms, b.weight_g, b.weight_valid, b.stable, unsigned(b.calibration_revision),
               (long long)h.sample_time_ms, h.weight_g, h.weight_valid, h.stable, unsigned(h.calibration_revision),
               event.vision.valid, event.vision.pet_detected, event.vision.pet_in_roi_raw,
               event.vision.pet_present, v.behavior_valid, unsigned(v.rule_a_state), unsigned(v.rule_b_state),
               unsigned(event.result.rule_a_reason), unsigned(event.result.rule_b_reason),
               event.failure, skipped, unsigned(event.vision.reason));
    }
#endif
    const StatusView s{report,weights,env,net,time,cloud,feeding,dispense,locked};
    const auto &h=s.weight.hopper, &b=s.weight.bowl;
    const auto &r=s.environment.room, &t=s.environment.tank;
    const auto &v=s.vision.raw.vision;
    output("@D1 %lld %u %u %u %d %d %u %d %d %d %d %lld %d %.4f "
           "%.2f %d %d %d %u %lld %ld %.2f %d %d %d %u %lld %ld "
           "%.2f %.2f %d %lld %.2f %.2f %d %lld #\n",
           ms(),unsigned(heap_caps_get_free_size(MALLOC_CAP_INTERNAL)),
           unsigned(heap_caps_get_free_size(MALLOC_CAP_SPIRAM)), lost.load()+offline,
           gpio_get_level(GPIO_NUM_1),gpio_get_level(GPIO_NUM_2),unsigned(v.frame_id),
           v.valid,int(v.state),v.pet_in_roi_raw,int(v.reason),(long long)raw.captured_ms,infer,score,
           h.weight_g,h.weight_valid,h.stable,h.calibrated,unsigned(h.calibration_revision),(long long)h.sample_time_ms,long(h.raw_adc),
           b.weight_g,b.weight_valid,b.stable,b.calibrated,unsigned(b.calibration_revision),(long long)b.sample_time_ms,long(b.raw_adc),
           r.temperature_c,r.humidity_rh,r.valid,(long long)r.sample_time_ms,
           t.temperature_c,t.humidity_rh,t.valid,(long long)t.sample_time_ms);
    if (health) {
        const bool fault = dispense.recovery_required || (feeding.enabled && feeding.fault_locked)
                           || read_servo().fault != servo::Fault::None;
        output("@S1 %u %lld %u %u %u %u %u %u %u %u %u %u %u %u %u %u %u %u %u %u %u %u %u %u %u %u %u %u #\n",
               unsigned(sense::boot_id), ms(), unsigned(esp_reset_reason()), unsigned(s.network.phase),
               sense::wifi_connections.load(), unsigned(net.reconnects), unsigned(s.cloud.phase),
               unsigned(cloud.error), sense::mqtt_connections.load(), sense::tls_failures.load(),
               unsigned(cloud.properties.submitted), unsigned(cloud.properties.broker_ack),
               unsigned(cloud.properties.accepted), unsigned(cloud.properties.rejected),
               unsigned(cloud.properties.timeout), lost.load(), offline, skipped,
               sense::camera_frames.load(), sense::frame_held.load(), sense::camera_errors.load(),
               sense::inferences.load(), unsigned(s.vision.behavior_valid()), unsigned(s.vision.behavior_state()),
               unsigned(s.time.utc_valid), unsigned(fault), unsigned(r.valid), unsigned(t.valid));
        W2_DIAG("monitor");
    }
}
}

void logging_start() {
    queue=xQueueCreateWithCaps(32,sizeof(Line),MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT);
    esp_log_set_vprintf(enqueue);
    if (!queue) ++lost;
}
void drain() {
    Line line;
    for (int i=0; queue && i<8 && xQueueReceive(queue,&line,0)==pdTRUE; ++i) send(line.text);
}
[[noreturn]] void monitor() {
    unsigned tick=0;
    long long due=0;
    for (;;) {
        const auto now=ms();
        if (now>=due) {
            due=now+400;
            sample(tick++%5==0);
        }
        drain();
        vTaskDelay(pdMS_TO_TICKS(40));
    }
}
} // namespace petfeeder::integration
