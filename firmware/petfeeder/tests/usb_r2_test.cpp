// No hardware or threads. Drive the same RX, queue, TX and tick code deterministically.
#include <cassert>
#include <cstdint>
#include <cstring>
#include <deque>
#include <string>
#include <iostream>
#include <sstream>

#define CONFIG_PETFEEDER_BOARD_DEPLOY 1
#define CONFIG_PETFEEDER_HX_CAL 1
#define CONFIG_PETFEEDER_HX_RAW 1
#define CONFIG_GPIO_CTRL_FUNC_IN_IRAM 1
#define CONFIG_ESP_CONSOLE_SECONDARY_NONE 1
#define CONFIG_ESP_CONSOLE_UART_DEFAULT 1
#define CONFIG_ESP_MAIN_TASK_AFFINITY 0
#define IRAM_ATTR
#define BIT(n) (1U<<(n))
#define BIT64(n) (1ULL<<(n))
constexpr int GPIO_NUM_1=1, GPIO_NUM_2=2, GPIO_MODE_INPUT=1, GPIO_MODE_INPUT_OUTPUT=3,
    GPIO_PULLDOWN_ENABLE=1, GPIO_OUT_W1TC_REG=0, GPIO_OUT_W1TS_REG=1, GPIO_IN_REG=2,
    IO_MUX_GPIO2_REG=3, GPIO_FUNC2_OUT_SEL_CFG_REG=4, GPIO_ENABLE_REG=5,
    MCU_SEL_M=1, MCU_SEL_S=0, PIN_FUNC_GPIO=1, FUN_IE_M=2,
    GPIO_FUNC2_OEN_SEL=1, GPIO_FUNC2_OEN_INV_SEL=2;
namespace petfeeder::board { constexpr struct { int servo_en, servo_pwm; } pins{1,2}; }
#if CONFIG_PF_R3_DIAG
constexpr unsigned GPIO_OUT_REG=6, IO_MUX_GPIO1_REG=7, GPIO_FUNC1_OUT_SEL_CFG_REG=8,
    GPIO_PIN1_REG=9, RTC_CNTL_PAD_HOLD_REG=10, RTC_CNTL_PWC_REG=11,
    SENS_SAR_PERI_CLK_GATE_CONF_REG=12, RTC_IO_TOUCH_PAD1_REG=13, RTC_IO_TOUCH_PAD2_REG=14,
    RTC_CNTL_TOUCH_PAD1_HOLD_M=2, RTC_CNTL_TOUCH_PAD2_HOLD_M=4, RTC_CNTL_PAD_FORCE_HOLD_M=BIT(21),
    RTC_IO_TOUCH_PAD1_MUX_SEL_M=BIT(19), RTC_IO_TOUCH_PAD2_MUX_SEL_M=BIT(19), SENS_IOMUX_CLK_EN_M=BIT(31),
    FUN_PU_M=256,FUN_PD_M=128,FUN_DRV_M=3072,FUN_DRV_S=10,SIG_GPIO_OUT_IDX=256,
    GPIO_FUNC1_OUT_SEL_M=511, GPIO_PIN1_PAD_DRIVER_M=4;
static unsigned regs[15]={0,0,0,131,1,2,0,2051,256}, highs;
static bool force_input,force_latch;
#else
static unsigned regs[]={0,0,0,3,1,0}, highs;
#endif
static unsigned REG_READ(int i) { return regs[i]; }
static void REG_WRITE(int i,unsigned v) {
    assert(v==2 && (i==0 || i==1));
    highs += i;
#if CONFIG_PF_R3_DIAG
    regs[6]=(i||force_latch)?v:0;
    regs[2]=(i||force_input)?v:0;
#else
    regs[2]=i?v:0;
#endif
}
struct gpio_config_t { unsigned pin_bit_mask, mode, pull_down_en; };
int gpio_config(gpio_config_t *p) {
    assert((p->pin_bit_mask==2 && p->mode==3) ||
           (p->pin_bit_mask==4 && p->mode==1 && p->pull_down_en));
    return 0;
}
constexpr int ESP_OK=0, portMUX_INITIALIZER_UNLOCKED=0, pdTRUE=1, configTICK_RATE_HZ=100,
    MALLOC_CAP_INTERNAL=0, portMAX_DELAY=-1;
using portMUX_TYPE=int;
using StaticTask_t=int;
using StackType_t=uint8_t;
using TaskHandle_t=void*;
void portENTER_CRITICAL(int *v){assert(!(*v)++);}
void portEXIT_CRITICAL(int *v){assert(!--(*v));}
#define portENTER_CRITICAL_ISR portENTER_CRITICAL
#define portEXIT_CRITICAL_ISR portEXIT_CRITICAL
struct StaticQueue_t { unsigned cap, size; std::deque<std::string> items; };
using QueueHandle_t=StaticQueue_t*;
auto xQueueCreateStatic(unsigned n,unsigned size,void*,StaticQueue_t *q){
    q->cap=n; q->size=size; return q;
}
int xQueueSend(QueueHandle_t q,const void *p,int ticks){
    assert(!ticks);
    if(q->items.size()==q->cap) return 0;
    q->items.emplace_back(static_cast<const char*>(p),q->size);
    return 1;
}
int xQueueReceive(QueueHandle_t q,void *p,int ticks){
    assert(!ticks);
    if(q->items.empty()) return 0;
    memcpy(p,q->items.front().data(),q->size);
    q->items.pop_front(); return 1;
}
unsigned uxQueueMessagesWaiting(QueueHandle_t q){return q->items.size();}
int esp_register_shutdown_handler(void(*)()){return 0;}
int esp_register_freertos_tick_hook_for_cpu(void(*)(),int cpu){return cpu;}
int esp_random(){return 77;}
static long long now=1000;
long long esp_timer_get_time(){return now;}
int heap_caps_get_minimum_free_size(int){return 42000;}
int uxTaskGetStackHighWaterMark(void*){return 512;}
void esp_log_set_vprintf(int(*)(const char*,va_list)){}
void xTaskNotifyGive(void*){}
void ulTaskNotifyTake(int,int){}
int pdMS_TO_TICKS(int ms){return ms/10;}
struct Yield{};
static long long stalled;
void vTaskDelay(int ticks){if(ticks>1) stalled=now+ticks*10000; throw Yield{};}
template<class... Args> void *xTaskCreateStaticPinnedToCore(Args...){return &now;}
template<class... Args> void *xTaskCreateStatic(Args...){return &now;}
struct usb_serial_jtag_driver_config_t { int tx_buffer_size,rx_buffer_size; };
static bool connected=true, blocked=false;
static unsigned installs;
static std::string input,output;
bool usb_serial_jtag_is_driver_installed(){return installs;}
int usb_serial_jtag_driver_install(usb_serial_jtag_driver_config_t*){assert(++installs==1);return 0;}
bool usb_serial_jtag_is_connected(){return connected;}
int usb_serial_jtag_get_read_bytes_available(){return input.size();}
int usb_serial_jtag_read_bytes(void *p,size_t n,int ticks){
    assert(ticks==1);
    if(input.empty()) throw Yield{};
    auto len=std::min(n,input.size());
    memcpy(p,input.data(),len); input.erase(0,len); return len;
}
int usb_serial_jtag_write_bytes(const char *p,int n,int ticks){
    assert(ticks==1);
    if(blocked) { now+=10000; return 0; }
    output.append(p,n); return n;
}

#include "usb_r2.cpp"
using namespace petfeeder::bench;
void drain(){
    if(now>=stalled) try { transmit(nullptr); } catch(Yield&) {}
}
void feed(std::string data){
    input+=data;
    try { receive(nullptr); } catch(Yield&) {}
}
#if CONFIG_PF_R3_DIAG
#include "gpio_r3_test.inc"
#endif
int main(int argc,[[maybe_unused]] char** argv) {
    initialize();
    assert(!highs && !pins.read() && pins.input_only() && installs==1);
#if CONFIG_PF_R3_DIAG
    if(argc>1 && strcmp(argv[1],"peer")) return scenario(argv[1]);
#endif
    if(argc>1 && dry) { // PTY peer. Advance only at explicit host timestamps.
        std::string line;
        while(std::getline(std::cin,line)) {
            std::istringstream stream(line);
            stream>>now;
            std::getline(stream,line);
            tick(); report();
            if(line.size()>1) feed(line.substr(1)+"\n");
            drain();
            assert(!highs);
            std::cout<<output<<"~\n"<<std::flush;
            output.clear();
        }
        return 0;
    }
    const std::string start=dry?"usb bench start 60000 77":"servo power on 2000";
    feed("weight bowl tare\n"+start+"\n");
    assert(!guard.busy() && reserved);
    usb::Weight cmd;
    assert(take_weight(cmd) && cmd.reserved && !strcmp(cmd.text,"weight bowl tare"));
    release_weight();
    feed("servo arm B2\nfeed\nservo pwm 1500\nservo power GO 77\n");
    assert(!guard.busy() && !highs);
    drain();
    if(dry) feed("servo power on 500\nservo power GO 77\n");
    else feed("usb bench start 60000 77\n");
    assert(!guard.busy() && !highs);
    drain();
    usb::Line parser;
    for(char c:start) parser.feed(c,now,dispatch);
    assert(!guard.busy());
    parser.feed('\n',now+10000,dispatch);
    if(!dry) feed("servo power GO 77\n");
    assert(guard.phase==power::Phase::on && highs==unsigned(!dry));
    feed("weight hopper clear CONFIRM\n");
    assert(!reserved && !take_weight(cmd));
    for(int i=0;i<15;i++) feed("weight status\r\n");
    assert(rx.peak==4 && rx.rejected==12 && lost && guard.busy());
    const std::string beat=dry?"usb bench beat 77 ":"servo power beat 77 ";
    now+=41000; feed(beat+"1\n");
    now+=40000; feed(beat+"3\n");
    assert(guard.valid==2 && guard.missing==1 && guard.last_seq==3 && guard.max_gap==41000);
    blocked=true; drain();
    assert(guard.busy());
    now=guard.lease;
    tick();
    assert(!guard.busy() && !pins.read() && guard.cause==power::Cause::lost);
    feed("STOP\n"+beat+"4\n");
    assert(guard.invalid==1 && guard.cause==power::Cause::lost);
    blocked=false; drain();
    assert(output.find("reason=heartbeat_timeout")!=std::string::npos);
    assert(output.find("tx_fail=6 ")!=std::string::npos);
    if(dry) {
        for(int run=0;run<4;run++){
            std::string id=std::to_string(100+run);
            feed("usb bench start 60000 "+id+"\n");
            for(int i=1;i<1500;i++){
                now+=40000; tick();
                feed("usb bench beat "+id+" "+std::to_string(i)+"\n");
            }
            now+=40000; tick();
            assert(guard.cause==power::Cause::done && guard.valid==1499 && !highs);
        }
        feed("usb bench start 1000 123\nusb bench beat 123 1\nusb bench beat 123 1\n");
        assert(!guard.busy() && guard.invalid==1);
        feed("usb bench start 1000 124\n");
        connected=false; guard.link(connected,now); connected=true;
        feed("STOP\n");
        assert(guard.cause==power::Cause::disconnected && !guard.busy());
        feed("usb bench start 1000 125\npartial\003");
        assert(!guard.busy() && guard.cause==power::Cause::manual);
        feed(std::string(64,'x')+"\nabc\t\n");
        assert(rx.bad==2);
        feed("usb bench start 1000 126\n");
        regs[5]=4; tick(); feed("STOP\n");
        assert(guard.cause==power::Cause::hardware && guard.phase==power::Phase::fault && !highs);
    }
    std::cout<<"PASS R2 dispatch, framing, interlocks, queue pressure, TX failure and tick\n";
}
