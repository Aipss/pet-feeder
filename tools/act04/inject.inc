using esp_timer_handle_t=int;
struct esp_timer_create_args_t{void(*callback)(void*);const char *name;};
int esp_timer_create(esp_timer_create_args_t*,int*){return 0;}
bool timer_fail=false;
int esp_timer_start_once(int,unsigned n){assert(n==185000);return timer_fail;}
bool esp_timer_is_active(int){return false;}
constexpr int GPIO_ENABLE_W1TC_REG=17,LEDC_LSTIMER1_VALUE_REG=15,LEDC_LSTIMER1_CNT_M=16383,LEDC_LSCH1_DUTY_R_REG=16;
#define REG_SET_BIT(i,v) (regs[i]|=(v))
#define REG_CLR_BIT(i,v) (regs[i]&=~(v))
// Signature primitive is substituted only in this host harness.
static bool verify_signature(const unsigned char *s,size_t n,unsigned id,const unsigned char *){
    return n==71 && id==77 && s[0]==0xaa;
}
#include "usb_r2.cpp"
using namespace petfeeder::bench;
int main(int argc,char**argv){
    assert(argc==2);
    std::string test=argv[1];
    if(test=="panic")cause=4;
    initialize();
    assert(!playing && !highs && !authorized());
    usb::Line parser;
    auto cmd=[&](std::string line){
        for(char c:line+"\n")parser.feed(c,now,dispatch);
        poll_once(true);
        std::cout<<output<<std::flush; output.clear();
    };
    if(test!="locked")cmd("D permit "+std::string(206,test=="bad_sig"?'b':'a'));
    cmd("B status");
    if(!authorized()){
        assert(test=="locked"||test=="panic"||test=="bad_sig");
        cmd("D arm 42 3 1500 77");assert(!st.used && !highs && !playing);return 0;
    }
    if(test=="wrong_boot"||test=="wrong_arg"||test=="first_jog"){
        cmd(test=="wrong_boot"?"D arm 42 3 1500 76":test=="first_jog"?"D arm 42 3 1480 77":"D arm 42 3 1800 77");
        assert(!st.used && !highs);return 0;
    }
    bool again=test=="jog_lo"||test=="jog_hi"||test=="transient";
    for(unsigned round=0;round<=unsigned(again);round++){
        auto sid=std::to_string(42+round);
        if(round){pulse=test=="jog_lo"?1480:1520;cmd("B status");}
        cmd("D arm "+sid+" 3 "+std::to_string(pulse)+" 77");
        assert(st.phase==armed);
        if(test=="expire"){now+=15000000;tick();assert(st.fault&&!playing&&!highs);return 0;}
        timer_fail=test=="timer_fail";
        cmd("D GO 77 "+sid);
        if(timer_fail){assert(st.fault && !highs);return 0;}
        assert(st.live() && highs==round+1 && playing && regs[4]==75 && !(regs[5]&4));
        regs[16]=duty(st.us)<<4;
        if(test=="unloaded")regs[16]=0;
        if(test=="phase")regs[15]=10240;
        if(test=="mask")regs[4]=74;
        if(test=="early_stop")cmd("STOP");
        if(test!="no_beat" && st.live())cmd("D beat 77 1");
        for(unsigned j=1;j<=30;j++){
            now+=10000;
            if(j==8){
                if(test=="duplicate")cmd("D GO 77 42");
                if(test=="backup")backup_cut(nullptr);
                if(test=="disconnect")poll_once(false);
                if(test=="stop")cmd("\x03");
                if(test=="bad")cmd("D beat 77 5");
                if(test=="unsafe")regs[7]=0;
                if(test=="usb"){blocked=true;cmd("B status");blocked=false;}
            }
            if(st.live() && now>=st.window.limit){
                first_only=test=="transient" && !round;
                force_input=first_only||test=="persistent"||test=="stuck_fast";
                force_latch=test=="latch";
            }
            if(j==17 && test=="rebound")regs[2]=2;
            tick();poll_once(true);
            if(test=="stuck_fast"){force_input=false;regs[2]=0;}
            if(test=="incomplete" && st.t.n)st.t.m=0;
            if(st.live() && j%4==0 && j<12 && test!="timeout" && test!="no_beat")
                cmd("D beat 77 "+std::to_string(j/4+1));
            if(st.phase==running && j>=7 && j<=15 && j%2){
                now+=4000;
                if(j!=15 || test!="missing")on_fall();
                if(j==15 && test=="extra")on_fall();
                if(test=="normal")assert(regs[4]==(j==15?75:74));
                now-=4000;
            }
            if(complete)break;
        }
        assert(complete && !playing && (!(regs[6]&2)||test=="latch"));
        if(test!="no_stop")cmd("STOP");
        bool good=again||test=="normal"||test=="no_stop"||test=="wrong_review"||test=="late_high";
        assert(eligible==good);
        assert(pass==(good && !first_only));
        if(first_only)assert(st.fault && st.t.writes==1 && !st.hard);
        if(test=="persistent")assert(std::string(audit::grade(st.t,true,true).event)=="PERSISTENT_HIGH");
        if(test=="late_high")regs[2]=2;
        if(test=="normal"||round){cmd("D arm 43 3 1500 77");assert(st.phase==finished && highs==round+1);break;}
        cmd(test=="wrong_review"?"D review 77 42 99":"D review 77 42 77");
        assert(highs==round+1);
        if(again)assert(!st.used && st.phase==safe && reviewed==1 && anomalies==unsigned(first_only));
        else assert(st.phase==finished && st.hard);
    }
}
