#include "device.hpp"
#include "esp_timer.h"
#include "esp_random.h"
#ifndef VIS04_STANDALONE
#include "driver/usb_serial_jtag.h"
#endif
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

namespace petfeeder::vis03 {
namespace {
Observer observer;
#ifdef VIS04_STANDALONE
Event latest;
#else
Buffer buffer;
Consent consent;
#endif
uint32_t boot,session,seq;
portMUX_TYPE mux=portMUX_INITIALIZER_UNLOCKED;
int64_t ms() {return esp_timer_get_time()/1000;}

#ifndef VIS04_STANDALONE
// Optional metadata only for an independent supervised session. No control API.
// The read-only D02 collector sends nothing and leaves confirmation unavailable.
void metadata(bool connected) {
    static char input[80];
    static size_t used;
    static bool overflow;
    if(!connected) {used=0;overflow=false;return;}
    char bytes[48];
    const int n=usb_serial_jtag_read_bytes(bytes,sizeof bytes,0);
    for(int j=0;j<n;++j) {
        const char ch=bytes[j];
        if(ch!='\n') {
            if(used<sizeof input-1 && ch>=32 && ch<=126) input[used++]=ch;
            else overflow=true;
            continue;
        }
        Event last;
        portENTER_CRITICAL(&mux);
        last=buffer.last;
        portEXIT_CRITICAL(&mux);
        char expected[80];
        std::snprintf(expected,sizeof expected,"VIS03 EMPTY %u %u %u",
            unsigned(boot),unsigned(session),unsigned(last.seq));
        input[used]=0;
        Consent replacement;
        if(!overflow && !std::strcmp(input,expected)) replacement.confirm(last,ms());
        portENTER_CRITICAL(&mux);
        if(buffer.last.seq!=last.seq)replacement.since=-1;
        consent=replacement;
        portEXIT_CRITICAL(&mux);
        used=0;
        overflow=false;
    }
}
#endif
}

void start() {boot=esp_random();session=esp_random();}
#ifdef VIS04_STANDALONE
void start(uint32_t boot_id) {boot=boot_id;session=esp_random();}
Event latest_event() {
    portENTER_CRITICAL(&mux);
    const Event copy=latest;
    portEXIT_CRITICAL(&mux);
    return copy;
}
#endif

// Single writer: the vision task. All formatting and USB work stays in demo_tx.
void emit(uint32_t frame,unsigned failure,int64_t captured,int64_t inferred,
          int64_t roi,int64_t cat,int64_t dog,float best) {
    const auto v=read_vision();
    const auto w=read_weight();
    Event e;
    e.boot=boot;e.session=session;e.frame=frame;e.failure=failure;
    e.captured=captured;e.inferred=inferred;e.roi=roi;e.published=v.published_ms;
    e.best=best;e.cat=cat;e.dog=dog;e.vision=v.vision;e.bowl=w.bowl;e.hopper=w.hopper;
#ifndef VIS04_STANDALONE
    const bool connected=usb_serial_jtag_is_connected();
    portENTER_CRITICAL(&mux);
    consent.check(w,ms(),connected);
    e.confirmed_at=consent.since;
    portEXIT_CRITICAL(&mux);
#endif
    const auto begin=esp_timer_get_time();
    if(!observer.update(e,begin/1000))return;
    const auto end=esp_timer_get_time();
    e.completed=end/1000;e.fusion=end-begin;e.seq=++seq;
    portENTER_CRITICAL(&mux);
#ifdef VIS04_STANDALONE
    latest=e;
#else
    buffer.push(e);
#endif
    portEXIT_CRITICAL(&mux);
}

Result read() {
    Event e;
#ifdef VIS04_STANDALONE
    portENTER_CRITICAL(&mux);
    e=latest;
    portEXIT_CRITICAL(&mux);
    const auto w=read_weight();
    return inspect(e,w,ms(),-1);
#else
    int64_t since;
    portENTER_CRITICAL(&mux);
    e=buffer.last;since=consent.since;
    portEXIT_CRITICAL(&mux);
    const auto w=read_weight();
    return inspect(e,w,ms(),usb_serial_jtag_is_connected()?since:-1);
#endif
}

// Called only by the existing USB transmitter, after giving @D1 priority.
bool service(char *line,size_t capacity) {
#ifdef VIS04_STANDALONE
    (void)line;
    (void)capacity;
    return false;
#else
    const bool connected=usb_serial_jtag_is_connected();
    metadata(connected);
    Event e;
    uint32_t drops;
    const auto w=read_weight();
    portENTER_CRITICAL(&mux);
    consent.check(w,ms(),connected);
    const bool have=buffer.pop(e);
    drops=buffer.dropped;
    portEXIT_CRITICAL(&mux);
    if(!have)return false;
    const int n=encode(line,capacity,e,drops);
    if(!connected || !n || usb_serial_jtag_write_bytes(line,n,0)!=n) {
        portENTER_CRITICAL(&mux);
        ++buffer.dropped;
        portEXIT_CRITICAL(&mux);
    }
    return true;
#endif
}
}
