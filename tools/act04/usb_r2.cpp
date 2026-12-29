#include "soc/ledc_reg.h"
#include "variant.hpp"
#include "engine.hpp"
#include "capture.hpp"
#include "esp_cpu.h"
#include "esp_rom_gpio.h"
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
#include "fence.hpp"
#include "interlock.hpp"
namespace petfeeder::bench {
namespace {
constexpr auto en=GPIO_NUM_1, pwm=GPIO_NUM_2;
constexpr auto mode=LEDC_LOW_SPEED_MODE;
constexpr auto timer=LEDC_TIMER_1;
constexpr auto channel=LEDC_CHANNEL_1;
static_assert(board::pins.servo_en==en && board::pins.servo_pwm==pwm);
static_assert(board::servo_ledc_timer==timer && board::servo_ledc_channel==channel &&
              board::valid_ledc(timer,channel) && board::servo_pwm_hz==50 && configTICK_RATE_HZ==100);

using namespace audit;
static_assert(PROFILE==3 && CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ==240);
constexpr bool powered=PROFILE!=1, wave=PROFILE!=2;
unsigned boot,reset,session;
bool released,acknowledged,eligible;
unsigned reviewed,anomalies,last_sid;
[[gnu::noipa]] bool authorized(){return released && (reset==1 || reset==11);}
enum Phase {safe,armed,settling,running,finished};
struct State {
    Phase phase{};
    audit::Reason reason{};
    Window window{};
    Trace t{};
    bool hard{},fault{},route{},setup{},used{};
    unsigned token{},us{},ms{};
    int64_t begin{},first{},end{},expires{};
    [[gnu::always_inline]] bool live()const{return phase==running||phase==settling;}
} st;
portMUX_TYPE lock=portMUX_INITIALIZER_UNLOCKED;
esp_timer_handle_t backup_timer;
constexpr unsigned power_us=1000000, servo_limit_us=185000;
static_assert(power_us < 1980000);
std::atomic<unsigned> drops{};
struct Metrics {unsigned log,usb,control,parse,beat;};
Metrics counts{},base{};
bool captured,complete,pass,restored;
pad2::Report result;
[[gnu::always_inline]] inline bool valid(Registers r){
    if(!st.route && !st.setup) return r.configured() && !(r.in&4);
    bool good=st.setup||(!(r.oe&4) &&
       (r.route2&4095)==(LEDC_LS_SIG_OUT1_IDX | (st.phase==running && !fenced?0:GPIO_FUNC2_OEN_SEL)) &&
       (r.mux2&(MCU_SEL_M|FUN_IE_M|FUN_PD_M|FUN_PU_M))==((PIN_FUNC_GPIO<<MCU_SEL_S)|FUN_IE_M|FUN_PD_M)
       && !r.held(RTC_CNTL_TOUCH_PAD2_HOLD_M) && !(r.rtc2&RTC_IO_TOUCH_PAD2_MUX_SEL_M));
    return good && (r.oe&2) && (r.route&4095)==SIG_GPIO_OUT_IDX &&
        (r.mux&(MCU_SEL_M|FUN_IE_M|FUN_PD_M|FUN_PU_M))==((PIN_FUNC_GPIO<<MCU_SEL_S)|FUN_IE_M) &&
        !(r.pin&GPIO_PIN1_PAD_DRIVER_M) && !(r.rtc1&RTC_IO_TOUCH_PAD1_MUX_SEL_M) &&
        !r.held(RTC_CNTL_TOUCH_PAD1_HOLD_M);
}
void IRAM_ATTR __attribute__((noinline)) cut(audit::Reason reason){
    REG_WRITE(GPIO_OUT_W1TC_REG,2);
    const unsigned in=REG_READ(GPIO_IN_REG),out=REG_READ(GPIO_OUT_REG);
    const bool unsafe=(in|out)&2;
    if(unsafe) REG_WRITE(GPIO_OUT_W1TC_REG,2);
    const auto now=esp_timer_get_time();
    auto &t=st.t;
    if(unsafe){++t.writes; st.fault=true;}
    if(!t.n){
        t.before=t.writes;
        t.add(now,in&2,out&2,valid(Registers::capture()));
        for(auto &p:t.fast){
            unsigned a=esp_cpu_get_cycle_count(),i=REG_READ(GPIO_IN_REG),o=REG_READ(GPIO_OUT_REG),b=esp_cpu_get_cycle_count();
            if((i|o)&2){REG_WRITE(GPIO_OUT_W1TC_REG,2); ++t.writes; st.fault=true;}
            t.low_seen |= !(i&2);
            p={a,i,o,b}; ++t.m;
            if((i|o)&2) break;
        }
        t.isr=xPortInIsrContext();
        st.end=now; st.reason=reason;
    }else t.extra(in&2,out&2);
    if(st.route){
        REG_WRITE(GPIO_ENABLE_W1TC_REG,4);
        REG_SET_BIT(GPIO_FUNC2_OUT_SEL_CFG_REG,GPIO_FUNC2_OEN_SEL);
    }
    if(wave && st.route && ledc_stop(mode,channel,0)!=ESP_OK){
        gpio_ll_output_disable(&GPIO,pwm); st.hard=true;
    }
    st.phase=finished;
    rtc.phase=finished;
    st.hard|=t.bad || reason!=deadline;
    st.fault|=st.hard;
}
void IRAM_ATTR check(int64_t now,bool sample){
    if(st.live()){
        auto why=st.window.due(now);
        if(why!=idle){cut(why);return;}
    }
    if(st.phase==armed && now>=st.expires){cut(timeout);return;}
    auto r=Registers::capture();
    bool cfg=valid(r),on=powered&&st.live();
    if(st.phase==finished && sample && now>st.end) st.t.add(now,r.in&2,r.out&2,cfg);
    if((st.phase==running && fenced && (r.in&4)) || !cfg || bool(r.in&2)!=on || bool(r.out&2)!=on || (!st.setup && st.phase!=running && (r.in&4))){
        if(st.t.n) st.t.extra(r.in&2,r.out&2);
        st.t.bad|=!cfg;
        cut(hardware);
    }
}
// Task timer backs up both the USB loop and the CPU0 tick. Each shot must drain its backup before manual review.
void backup_cut(void*){
    portENTER_CRITICAL(&lock);
    if(st.live()){
        const auto due=st.window.due(esp_timer_get_time());
        cut(due==idle?timeout:due);
    }else if(st.phase==armed)cut(timeout);
    portEXIT_CRITICAL(&lock);
}
void IRAM_ATTR tick(){
    portENTER_CRITICAL_ISR(&lock);
    check(esp_timer_get_time(),true);
    portEXIT_CRITICAL_ISR(&lock);
}
void halt(audit::Reason why){
    portENTER_CRITICAL(&lock);
    if(st.phase!=finished || why!=stop) cut(why);
    else {
        REG_WRITE(GPIO_OUT_W1TC_REG,2);
        check(esp_timer_get_time(),false);
    }
    portEXIT_CRITICAL(&lock);
}
void shutdown(){halt(hardware);}
bool restore(){
    gpio_config_t cfg{};
    cfg.pin_bit_mask=BIT64(pwm); cfg.mode=GPIO_MODE_INPUT; cfg.pull_down_en=GPIO_PULLDOWN_ENABLE;
    return gpio_config(&cfg)==ESP_OK && Registers::capture().configured() && !(REG_READ(GPIO_IN_REG)&6);
}
bool prepare(){
    ledc_timer_config_t t{};
    t.speed_mode=mode;t.timer_num=timer;t.freq_hz=50;t.duty_resolution=LEDC_TIMER_14_BIT;t.clk_cfg=LEDC_USE_XTAL_CLK;
    if(ledc_timer_config(&t)!=ESP_OK || ledc_get_freq(mode,timer)!=50 || ledc_timer_pause(mode,timer)!=ESP_OK ||
       ledc_timer_rst(mode,timer)!=ESP_OK) return false;
    ledc_channel_config_t c{};
    c.gpio_num=pwm;c.speed_mode=mode;c.channel=channel;c.timer_sel=timer;
    if(ledc_channel_config(&c)!=ESP_OK || ledc_stop(mode,channel,0)!=ESP_OK)return false;
    // Keep Matrix data source, select software OE=0 throughout pre-roll.
    REG_WRITE(GPIO_ENABLE_W1TC_REG,4);
    REG_SET_BIT(GPIO_FUNC2_OUT_SEL_CFG_REG,GPIO_FUNC2_OEN_SEL);
    return
        gpio_input_enable(pwm)==ESP_OK && gpio_set_pull_mode(pwm,GPIO_PULLDOWN_ONLY)==ESP_OK &&
        ledc_set_duty_with_hpoint(mode,channel,duty(st.us),10240)==ESP_OK &&
        !(REG_READ(GPIO_IN_REG)&6) && act02_capture_begin();
}
bool clean(){
    return counts.usb==base.usb && counts.control==base.control && counts.parse==base.parse && counts.beat==base.beat;
}
void report(const char *event){
    static char text[2400];
    portENTER_CRITICAL(&lock);
    auto s=st;
    auto r=Registers::capture();
    bool cfg=valid(r);
    auto now=esp_timer_get_time();
    portEXIT_CRITICAL(&lock);
    auto &t=s.t;
    auto v=grade(t,complete&&clean(),s.fault);
    counts.log=drops.load();
    int n=snprintf(text,sizeof text,
        "\n@B %s rev=400 profile=%u release=%u boot=%u reset=%u time=%lld sid=%u token=%u phase=%u why=%u fault=%u "
        "hard=%u eligible=%u reviews=%u anomalies=%u stack=%u crash=%u,%u,%u,%u,%u,%u,%u "
        "en=%u out=%u pad=%u cfg=%u routed=%u used=%u us=%u ms=%u start=%lld pwm=%lld end=%lld seq=%u "
        "base=%u,%u,%u,%u,%u total=%u,%u,%u,%u,%u delta=%u,%u,%u,%u,%u "
        "complete=%u event=%s low=%s confirmed=%u rail=UNKNOWN next=0 review=1 "
        "n=%u inbits=%u outbits=%u rewrites=%u before=%u isr=%u bad=%u late=%u extra_latch=%u untracked=%u ticks=%lld,%lld,%lld,%lld,%lld pairs=%u "
        "hz=%u count=%u overflow=%u elapsed=%lld intact=%u pre=%u post=%u restored=%u pass=%u falls=%u fenced=%u fence_us=%lld",
        event,unsigned(PROFILE),unsigned(authorized()),boot,reset,(long long)now,session,s.token,unsigned(s.phase),unsigned(s.reason),s.fault,
        s.hard,eligible && !s.hard,reviewed,anomalies,unsigned(uxTaskGetStackHighWaterMark(nullptr)),
        previous.magic,previous.boot,previous.phase,previous.sid,previous.core,previous.exception,previous.pc,
        !!(r.in&2),!!(r.out&2),!!(r.in&4),cfg,s.route,s.used,s.us,s.ms,(long long)s.begin,(long long)s.first,(long long)s.end,s.window.seq,
        base.log,base.usb,base.control,base.parse,base.beat,counts.log,counts.usb,counts.control,counts.parse,counts.beat,
        counts.log-base.log,counts.usb-base.usb,counts.control-base.control,counts.parse-base.parse,counts.beat-base.beat,
        complete,v.event,v.low,v.confirmed,t.n,t.inputs,t.outputs,t.writes,t.before,t.isr,t.bad,t.late,t.extra_latch,t.untracked,
        (long long)t.time[0],(long long)t.time[1],(long long)t.time[2],(long long)t.time[3],(long long)t.time[4],t.m,
        unsigned(result.hz),unsigned(result.count),result.overflow,(long long)result.elapsed_us,result.unchanged,result.before_low,result.after_low,restored,pass,unsigned(falls),unsigned(fenced),(long long)fence_us);
    for(unsigned i=0;i<t.m && n>0 && n<2300;i++){
        auto p=t.fast[i];n+=snprintf(text+n,sizeof text-n," p%u=%u,%u,%u,%u",i,p.a,p.in,p.out,p.b);
    }
    for(unsigned i=0;i<result.count && n>0 && n<2300;i++)
        n+=snprintf(text+n,sizeof text-n," e%u=%u,%u",i,result.edges[i].rise,unsigned(result.edges[i].ticks));
    if(n<=0 || n>=2300){++counts.control;halt(transport);return;}
    memcpy(text+n," #\n",3);
    if(usb_serial_jtag_write_bytes(text,n+3,1)!=n+3){++counts.usb;++counts.control;halt(transport);}
}
void dispatch(const char *line){
    if(line && !strcmp(line,"STOP")){
        halt(stop);report("stop");
        acknowledged=complete && clean();
        return;
    }
    if(line && !strcmp(line,"B status")){report("status");return;}
    // Only an offline signature for this build and boot can open the first arm.
    if(line && !strncmp(line,"D permit ",9)){
        bool ok=!released && !session && usb_serial_jtag_is_connected() &&
            (reset==1 || reset==11) && permit(line+9,boot);
        portENTER_CRITICAL(&lock);
        check(esp_timer_get_time(),false);
        ok &= st.phase==safe && !st.used && !st.fault;
        if(ok)released=true;
        portEXIT_CRITICAL(&lock);
        report(ok?"permitted":"denied");return;
    }
    if(line && !strncmp(line,"D review ",9)){
        const char *q=line+9;
        unsigned id=usb::number(q);
        unsigned sid=*q==' ' ? usb::number(++q):0;
        unsigned nonce=*q==' ' ? usb::number(++q):0;
        bool ok=authorized() && id==boot && sid && sid==session && nonce==st.token && !*q &&
            acknowledged && complete && eligible && clean() && usb_serial_jtag_is_connected() &&
            !esp_timer_is_active(backup_timer);
        portENTER_CRITICAL(&lock);
        check(esp_timer_get_time(),false);
        ok &= st.phase==finished && !st.hard && st.reason==deadline &&
              !st.t.late && !st.t.extra_latch && !st.t.untracked && !st.t.bad &&
              esp_timer_get_time()>=st.begin+servo_limit_us;
        if(ok){
            ++reviewed;
            anomalies+=st.fault;
            last_sid=session; session=0;
            st={}; result={};
            falls=0; fenced=0; fence_us=0;
            complete=captured=pass=restored=eligible=acknowledged=false;
            rtc.phase=safe;rtc.sid=0;
        }
        portEXIT_CRITICAL(&lock);
        if(!ok)halt(invalid);
        report(ok?"reviewed":"denied");return;
    }
    const char *p=line?line:"";
    bool arm=!strncmp(p,"D arm ",6),go=!strncmp(p,"D GO ",5),beat=!strncmp(p,"D beat ",7);
    p+=arm?6:go?5:beat?7:0;
    auto arg=[&](){unsigned x=usb::number(p);return x;};
    auto next=[&](){if(*p!=' ')return 0u;++p;return arg();};
    unsigned a=arg(),b=next(),c=arm?next():0,identity=arm?next():0;
    bool link=usb_serial_jtag_is_connected();
    bool ok=link && a && b && !*p && authorized() && (arm||go||beat);
    if(arm){
        const unsigned nonce=esp_random()|1u;
        portENTER_CRITICAL(&lock);
        check(esp_timer_get_time(),false);
        ok &= st.phase==safe && !st.used && !st.fault && !session && a!=last_sid && (reviewed || c==1500) && b==PROFILE && identity==boot &&
              (PROFILE==2?c==power_us/1000:c>=1480&&c<=1520);
        if(ok){
            counts.log=drops.load();base=counts;session=a;st.token=nonce;st.used=true;
            st.us=wave?c:0;st.ms=wave?100:power_us/1000;st.phase=armed;rtc.phase=armed;rtc.sid=session;st.expires=esp_timer_get_time()+15000000;
        }
        portEXIT_CRITICAL(&lock);
        if(ok){report("challenge");return;}
    }else if(go||beat){
        portENTER_CRITICAL(&lock);
        auto now=esp_timer_get_time();
        check(now,false);
        ok &= a==st.token && clean();
        if(beat){
            ok &= st.live();
            if(ok) ok=st.window.beat(b,now);
        }else{
            ok &= st.phase==armed && session==b;
            if(ok) st.setup=wave;
        }
        portEXIT_CRITICAL(&lock);
        if(beat && ok)return;
        if(go && ok){
            captured=wave && prepare();
            const auto reserve=esp_timer_get_time();
            const bool timer_ok=esp_timer_start_once(backup_timer,wave?servo_limit_us:power_us)==ESP_OK;
            link=usb_serial_jtag_is_connected();
            portENTER_CRITICAL(&lock);
            st.route=captured; st.setup=false;
            now=esp_timer_get_time();
            check(now,false);
            ok=timer_ok && now>=reserve && now-reserve<1000 && link && st.phase==armed && (!wave||captured) && valid(Registers::capture());
            if(ok){
                ok=!wave || (ledc_update_duty(mode,channel)==ESP_OK && ledc_timer_resume(mode,timer)==ESP_OK);
            }
            if(ok){
                st.begin=now;
                st.window={wave?now+71000:reserve+power_us,now+130000,0};
                st.phase=wave?settling:running;rtc.phase=st.phase;
                if constexpr(powered) REG_WRITE(GPIO_OUT_W1TS_REG,2);
                check(esp_timer_get_time(),false);
                ok=st.live();
            }
            if(!ok) cut(hardware);
            portEXIT_CRITICAL(&lock);
            report(ok?"enabled":"denied");
            return;
        }
    }
    if(beat)++counts.beat;else ++counts.parse;
    halt(invalid);report("denied");
}
// Called with lock held. Never expose a channel still loading or already HIGH.
// Readback is a start interlock only. MCPWM still has to see ten real PAD edges.
bool expose(){
    if(ledc_timer_pause(mode,timer)!=ESP_OK)return false;
    const auto phase=REG_READ(LEDC_LSTIMER1_VALUE_REG)&LEDC_LSTIMER1_CNT_M;
    if(falls || (phase>=9600 && phase<12500) || (REG_READ(LEDC_LSCH1_DUTY_R_REG)>>4)!=duty(st.us) ||
       ledc_timer_rst(mode,timer)!=ESP_OK ||
       (REG_READ(LEDC_LSTIMER1_VALUE_REG)&LEDC_LSTIMER1_CNT_M) ||
       !valid(Registers::capture()) || (REG_READ(GPIO_IN_REG)&6)!=(powered?2u:0u) ||
       st.window.due(esp_timer_get_time())!=idle)return false;
    REG_CLR_BIT(GPIO_FUNC2_OUT_SEL_CFG_REG,GPIO_FUNC2_OEN_SEL);
    if((REG_READ(GPIO_FUNC2_OUT_SEL_CFG_REG)&4095)!=LEDC_LS_SIG_OUT1_IDX ||
       (REG_READ(GPIO_IN_REG)&6)!=(powered?2u:0u))return false;
    return ledc_timer_resume(mode,timer)==ESP_OK;
}
void poll_once(bool link){
    portENTER_CRITICAL(&lock);
    auto now=esp_timer_get_time();
    check(now,false);
    if(!link && (st.live()||st.phase==armed))cut(disconnect);
    if(wave && st.phase==settling && now>=st.begin+60000){
        if(!st.window.seq || now>=st.begin+71000)cut(timeout);
        else if(!expose())cut(hardware);
        else{
            st.first=esp_timer_get_time();
            st.phase=running;rtc.phase=running;st.window.limit=st.first+st.ms*1000;
        }
    }
    bool done=st.phase==finished && !complete && st.t.n==5 && now>=st.end+40000;
    if(done)st.setup=wave;
    portEXIT_CRITICAL(&lock);
    if(!done)return;
    bool measurement=wave && captured && act02_capture_end(&result);
    bool reset_ok=!wave||restore();
    portENTER_CRITICAL(&lock);
    st.route=st.setup=false;
    restored=reset_ok && Registers::capture().configured() && !(REG_READ(GPIO_IN_REG)&6);
    complete=true;
    const auto duration=st.end-st.begin;
    const bool bounded=wave ? (duration>0 && duration<=servo_limit_us) :
        (duration>=power_us-1000 && duration<=power_us+11000 && !st.first && !fenced && !falls);
    // Any first high stays fault=1 in result/stop. Only this exact trace
    // may be independently reviewed, never a latch, rebound or second rewrite.
    const auto &t=st.t;
    const bool transient=t.inputs==1 && !t.outputs && t.before==1 && t.writes==1 && t.m==4;
    eligible=bounded && restored && !st.hard && st.reason==deadline && clean() && st.window.seq &&
        st.first-st.begin>=60000 && st.first-st.begin<71000 &&
        st.end-st.first>=100000 && st.end-st.first<=111000 &&
        grade(t,true,st.fault).confirmed && (transient || (!st.fault && !t.inputs && !t.writes)) &&
        measurement && fenced && falls==5 && fence_us-st.first>=93000 && fence_us-st.first<100000 &&
        pad2::check(result,st.us,5,240,800);
    pass=eligible && !st.fault;
    st.hard|=!eligible;
    st.fault|=!pass;
    portEXIT_CRITICAL(&lock);
    report("result");
}
void rx(void*){
    usb::Line parser;
    uint8_t buf[128];
    for(;;){
        int n=usb_serial_jtag_read_bytes(buf,sizeof buf,1);
        bool link=usb_serial_jtag_is_connected();
        if(!link)parser={};
        if(link && n>0)for(int i=0;i<n;i++)parser.feed(buf[i],esp_timer_get_time(),dispatch);
        poll_once(link);
    }
}
int sink(const char *,va_list){++drops;return 0;}
}
bool take_weight(usb::Weight &){return false;}
void release_weight(){}
void initialize(){
    REG_WRITE(GPIO_OUT_W1TC_REG,2);
    gpio_config_t cfg{};
    cfg.pin_bit_mask=BIT64(en);cfg.mode=GPIO_MODE_INPUT_OUTPUT;
    if(gpio_config(&cfg)!=ESP_OK || !restore())return shutdown();
    reset=esp_reset_reason();boot=esp_random()|1u;crash_init(boot,reset);
    esp_timer_create_args_t args{};
    args.callback=backup_cut;args.name="act04_cut";
    if(esp_timer_create(&args,&backup_timer)!=ESP_OK)return shutdown();
    if(esp_register_shutdown_handler(shutdown)!=ESP_OK ||
       esp_register_freertos_tick_hook_for_cpu(tick,0)!=ESP_OK)return shutdown();
    usb_serial_jtag_driver_config_t usb{.tx_buffer_size=4096,.rx_buffer_size=1024};
    if(usb_serial_jtag_driver_install(&usb)!=ESP_OK)return shutdown();
    esp_log_set_vprintf(sink);
    if(xTaskCreatePinnedToCore(rx,"bench",12288,nullptr,6,nullptr,0)!=pdPASS)shutdown();
}
}
