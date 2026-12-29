"""Stage only an interlocked PAD review image, never modify the field baseline."""
from pathlib import Path
import shutil
root=Path('firmware/petfeeder/build')
d=root/'act02b-r1'
shutil.copytree(root/'act02b',d,dirs_exist_ok=True)
s=d/'components/servo'
(s/'variant.hpp').write_text('#define PROFILE 1\n')
def edit(x,a,b):
    assert x.count(a)==1,a
    return x.replace(a,b)
x=Path('tools/act02b/usb_r2.cpp').read_text()
x='#include "soc/ledc_reg.h"\n'+x
x=edit(x,'return PROFILE==1;', 'static_assert(PROFILE==1);return false;')
x=edit(x,'(r.route2&4095)==LEDC_LS_SIG_OUT1_IDX','''!(r.oe&4) &&
       (r.route2&4095)==(LEDC_LS_SIG_OUT1_IDX | (st.phase==running?0:GPIO_FUNC2_OEN_SEL))''')
x=edit(x,'    if(wave && st.route && ledc_stop','''    if(st.route){
        REG_WRITE(GPIO_ENABLE_W1TC_REG,4);
        REG_SET_BIT(GPIO_FUNC2_OUT_SEL_CFG_REG,GPIO_FUNC2_OEN_SEL);
    }
    if(wave && st.route && ledc_stop''')
x=edit(x,'    return ledc_channel_config(&c)==ESP_OK && ledc_stop(mode,channel,0)==ESP_OK &&','''    if(ledc_channel_config(&c)!=ESP_OK || ledc_stop(mode,channel,0)!=ESP_OK)return false;
    // Keep Matrix data source, select software OE=0 throughout pre-roll.
    REG_WRITE(GPIO_ENABLE_W1TC_REG,4);
    REG_SET_BIT(GPIO_FUNC2_OUT_SEL_CFG_REG,GPIO_FUNC2_OEN_SEL);
    return''')
x=edit(x,'                st.begin=now;', '''                ok=ledc_update_duty(mode,channel)==ESP_OK && ledc_timer_resume(mode,timer)==ESP_OK;
            }
            if(ok){
                st.begin=now;''')
x=edit(x,'void poll_once(bool link){','''// Called with lock held. Never expose a channel still loading or already HIGH.
// Readback is a start interlock only. MCPWM still has to see ten real PAD edges.
bool expose(){
    if(ledc_timer_pause(mode,timer)!=ESP_OK)return false;
    const auto phase=REG_READ(LEDC_LSTIMER1_VALUE_REG)&LEDC_LSTIMER1_CNT_M;
    if(phase>=9600 || (REG_READ(LEDC_LSCH1_DUTY_R_REG)>>4)!=duty(st.us) ||
       ledc_timer_rst(mode,timer)!=ESP_OK ||
       (REG_READ(LEDC_LSTIMER1_VALUE_REG)&LEDC_LSTIMER1_CNT_M) ||
       !valid(Registers::capture()) || (REG_READ(GPIO_IN_REG)&6) ||
       st.window.due(esp_timer_get_time())!=idle)return false;
    REG_CLR_BIT(GPIO_FUNC2_OUT_SEL_CFG_REG,GPIO_FUNC2_OEN_SEL);
    if((REG_READ(GPIO_FUNC2_OUT_SEL_CFG_REG)&4095)!=LEDC_LS_SIG_OUT1_IDX ||
       (REG_READ(GPIO_IN_REG)&6))return false;
    return ledc_timer_resume(mode,timer)==ESP_OK;
}
void poll_once(bool link){''')
x=edit(x,'else if(ledc_update_duty(mode,channel)!=ESP_OK || ledc_timer_resume(mode,timer)!=ESP_OK)','else if(!expose())')
(s/'usb_r2.cpp').write_text(x)
c=s/'capture.cpp'
c.write_text(edit(c.read_text(),'(route&0xfff)!=LEDC_LS_SIG_OUT1_IDX','oe || (route&0xfff)!=(LEDC_LS_SIG_OUT1_IDX|GPIO_FUNC2_OEN_SEL)'))
