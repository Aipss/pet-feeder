#include "board.hpp"
#include "system_state.hpp"
#include "driver/gpio.h"
#include "driver/usb_serial_jtag.h"
#include "esp_heap_caps.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include <atomic>
#include <cstring>
#include <cstdio>
#if !CONFIG_PETFEEDER_HX_CAL || CONFIG_PETFEEDER_SERVO || CONFIG_PETFEEDER_FEEDING || CONFIG_PETFEEDER_DISPENSE || CONFIG_PETFEEDER_USB_DEBUG || CONFIG_PF_R2_USB || !CONFIG_ESP_CONSOLE_SECONDARY_NONE || CONFIG_PETFEEDER_ONENET || CONFIG_PETFEEDER_NETWORK
#error Sense requires locked offline F
#endif
static_assert(petfeeder::board::pins.servo_en==1 && petfeeder::board::pins.servo_pwm==2);
namespace {
using namespace petfeeder::system_state;
constexpr size_t limit=32768;
uint8_t *photo;
std::atomic<size_t> ready{};
unsigned image_id, dropped;
int64_t next_image;
struct Metrics {unsigned id; int us; float score;};
Metrics metrics{};
portMUX_TYPE lock=portMUX_INITIALIZER_UNLOCKED;
bool send(const char *line,int n){
    if(n<=0 || n>=800 || usb_serial_jtag_write_bytes(line,n,0)!=n){++dropped;return false;}
    return true;
}
void tx(void*){
    static char line[800];
    int64_t due=0;
    size_t pos=0;
    while(true){
        auto now=esp_timer_get_time();
        if(now>=due){
            due=now+400000;
            auto w=read_weight();
            auto e=read_environment_pair();
            auto vs=read_vision();
            auto v=vs.vision;
            portENTER_CRITICAL(&lock);
            auto m=metrics;
            portEXIT_CRITICAL(&lock);
            auto h=w.hopper,b=w.bowl;
            auto r=e.room,t=e.tank;
            int n=snprintf(line,sizeof line,
              "\n@D1 %lld %u %u %u %d %d %u %d %d %d %d %lld %d %.4f "
              "%.2f %d %d %d %u %lld %ld %.2f %d %d %d %u %lld %ld "
              "%.2f %.2f %d %lld %.2f %.2f %d %lld #\n",
              (long long)(esp_timer_get_time()/1000),unsigned(heap_caps_get_free_size(MALLOC_CAP_INTERNAL)),
              unsigned(heap_caps_get_free_size(MALLOC_CAP_SPIRAM)),dropped,gpio_get_level(GPIO_NUM_1),gpio_get_level(GPIO_NUM_2),
              unsigned(v.frame_id),v.valid,int(v.state),v.pet_in_roi_raw,int(v.reason),(long long)vs.captured_ms,
              m.id==v.frame_id?m.us:-1,m.id==v.frame_id?m.score:-1,
              h.weight_g,h.weight_valid,h.stable,h.calibrated,unsigned(h.calibration_revision),(long long)h.sample_time_ms,long(h.raw_adc),
              b.weight_g,b.weight_valid,b.stable,b.calibrated,unsigned(b.calibration_revision),(long long)b.sample_time_ms,long(b.raw_adc),
              r.temperature_c,r.humidity_rh,r.valid,(long long)r.sample_time_ms,
              t.temperature_c,t.humidity_rh,t.valid,(long long)t.sample_time_ms);
            send(line,n);
        }else if(size_t len=ready.load()){
            size_t chunk=(len-pos>320)?320:len-pos;
            int n=snprintf(line,sizeof line,"\n@J %u %u %u ",image_id,unsigned(pos),unsigned(len));
            for(size_t i=0;i<chunk;i++){
                static const char hex[]="0123456789abcdef";
                unsigned c=photo[pos+i];line[n++]=hex[c>>4];line[n++]=hex[c&15];
            }
            line[n++]='\n';
            pos+=chunk;
            if(!send(line,n)||pos==len){pos=0;ready.store(0);}
        }
        vTaskDelay(1);
    }
}
}
void demo_image(const unsigned char *p,size_t n,uint32_t id){
    if(!photo||!p||n>limit||!n||ready.load()||esp_timer_get_time()<next_image)return;
    next_image=esp_timer_get_time()+2000000;
    memcpy(photo,p,n);
    image_id=id;
    ready.store(n);
}
void demo_metrics(uint32_t id,int us,float score){
    portENTER_CRITICAL(&lock);
    metrics={id,us,score};
    portEXIT_CRITICAL(&lock);
}
void demo_start(){
    gpio_config_t c{};
    c.pin_bit_mask=2;c.mode=GPIO_MODE_INPUT_OUTPUT;
    ESP_ERROR_CHECK(gpio_set_level(GPIO_NUM_1,0));
    ESP_ERROR_CHECK(gpio_config(&c));
    c.pin_bit_mask=4;c.mode=GPIO_MODE_INPUT;c.pull_down_en=GPIO_PULLDOWN_ENABLE;
    ESP_ERROR_CHECK(gpio_config(&c));
    usb_serial_jtag_driver_config_t usb{.tx_buffer_size=4096,.rx_buffer_size=256};
    if(usb_serial_jtag_driver_install(&usb)!=ESP_OK)return;
    photo=(uint8_t*)heap_caps_malloc(limit,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT);
    static StaticTask_t task;
    static StackType_t stack[5120/sizeof(StackType_t)];
    xTaskCreateStatic(tx,"demo_tx",sizeof stack,nullptr,2,stack,&task);
}
