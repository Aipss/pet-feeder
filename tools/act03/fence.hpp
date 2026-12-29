#pragma once
// RX task, tick hook and capture ISR all run on CPU0. No cross-core callback.
// No driver calls, logging or allocation on the last falling edge.
inline volatile unsigned falls=0;
inline volatile unsigned fenced=0;
inline volatile int64_t fence_us=0;
inline void IRAM_ATTR on_fall(){
    unsigned n=falls+1;
    falls=n;
    if(n==5){
        REG_SET_BIT(GPIO_FUNC2_OUT_SEL_CFG_REG,GPIO_FUNC2_OEN_SEL);
        fence_us=esp_timer_get_time();
        fenced=1;
    }
}
