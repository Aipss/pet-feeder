#define CONFIG_LEDC_CTRL_FUNC_IN_IRAM 1
#include "capture.hpp"
namespace petfeeder::board {
constexpr int servo_ledc_timer=1,servo_ledc_channel=1,servo_pwm_hz=50;
constexpr bool valid_ledc(int,int){return true;}
}
constexpr int LEDC_LOW_SPEED_MODE=0,LEDC_TIMER_1=1,LEDC_CHANNEL_1=1,LEDC_LS_SIG_OUT1_IDX=74,
 GPIO_PULLDOWN_ONLY=0,LEDC_TIMER_14_BIT=14,LEDC_USE_XTAL_CLK=1,pdPASS=1,GPIO=0;
struct ledc_timer_config_t {int speed_mode,timer_num,freq_hz,duty_resolution,clk_cfg;};
struct ledc_channel_config_t {int gpio_num,speed_mode,channel,timer_sel;};
bool playing;
int gpio_input_enable(int){return 0;}
int gpio_set_pull_mode(int,int){return 0;}
void gpio_ll_output_disable(const int*,int){}
int ledc_timer_config(ledc_timer_config_t*){return 0;}
int ledc_timer_pause(int,int){return 0;}
int ledc_timer_rst(int,int){return 0;}
int ledc_get_freq(int,int){return 50;}
int ledc_stop(int,int,int){playing=false;return 0;}
int ledc_channel_config(ledc_channel_config_t*){regs[4]=74;return 0;}
int ledc_set_duty_with_hpoint(int,int,int,int){return 0;}
int ledc_update_duty(int,int){return 0;}
int ledc_timer_resume(int,int){playing=true;return 0;}
int esp_reset_reason(){return 1;}
template<class...Args>int xTaskCreatePinnedToCore(Args...){return 1;}
extern "C" bool act02_capture_begin(){return true;}
extern "C" bool act02_capture_end(pad2::Report*r){
    r->before_low=r->after_low=r->unchanged=true;r->elapsed_us=200000;r->hz=80000000;
    for(unsigned i=0;i<5;i++){
        r->edges[r->count++]={i*1600000,true};
        r->edges[r->count++]={i*1600000+120000,false};
    }
    return true;
}
#include "usb_r2.cpp"
using namespace petfeeder::bench;
int main(int argc,char**argv){
    assert(argc==2);
    std::string test=argv[1];
    initialize();
    assert(!playing && !highs);
    auto cmd=[](std::string line){
        if(line=="ETX")line="STOP";
        dispatch(line.c_str());poll_once(true);
        std::cout<<output<<std::flush; output.clear();
    };
    cmd("B status");
    cmd(std::string("B arm 42 ")+std::to_string(PROFILE)+(PROFILE==2?" 1":" 1500"));
    if(test=="locked"){assert(!st.used && !highs && !playing);return 0;}
    assert(st.phase==armed);
    if(test=="expire"){now+=15000000;tick();assert(st.fault&&!playing&&!highs);return 0;}
    cmd("B GO 77 42");
    assert(st.live() && highs==unsigned(PROFILE!=1));
    cmd("B beat 77 1");
    for(unsigned j=1;j<=60;j++){
        now+=10000;
        if(j==8){
            if(test=="disconnect")poll_once(false);
            if(test=="stop")cmd("STOP");
            if(test=="bad")cmd("B beat 77 3");
            if(test=="unsafe")regs[7]=0;
            if(test=="usb"){blocked=true;cmd("B status");blocked=false;}
        }
        if(test=="persistent" && now>=st.window.limit)force_input=true;
        if(test=="transient" && now>=st.window.limit && st.live())force_input=true;
        tick();poll_once(true);
        if(force_input && test!="persistent"){force_input=false;regs[2]=0;}
        if(st.live() && j%4==0 && test!="timeout") cmd("B beat 77 "+std::to_string(j/4+1));
        if(complete)break;
    }
    assert(complete && !playing && !(regs[6]&2));
    cmd("STOP");
    assert(pass==(test=="normal"));
    if(test=="persistent")assert(std::string(audit::grade(st.t,true,true).event)=="PERSISTENT_HIGH");
    cmd("B arm 42 1 1500");
    assert(st.phase==finished && highs==unsigned(PROFILE!=1));
}
