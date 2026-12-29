#include "capture.hpp"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_attr.h"
#include "driver/gpio.h"
#include "driver/mcpwm_cap.h"
#include "esp_timer.h"
#include "esp_rom_gpio.h"
#include "soc/io_mux_reg.h"
#include "soc/gpio_reg.h"
#include "soc/gpio_sig_map.h"
#include "soc/rtc_cntl_reg.h"

#if !CONFIG_IDF_TARGET_ESP32S3 || CONFIG_PM_ENABLE || !CONFIG_MCPWM_ISR_CACHE_SAFE
#error Only audited on ESP32-S3 fixed clock with cache-safe callbacks
#endif
#include "fence.hpp"
namespace {
static_assert(PWM0_CAP0_IN_IDX==166 && PWM0_CAP1_IN_IDX==167);
constexpr unsigned matrix[]={GPIO_FUNC166_IN_SEL_CFG_REG,GPIO_FUNC167_IN_SEL_CFG_REG};
static DRAM_ATTR pad2::Report data;
static portMUX_TYPE lock=portMUX_INITIALIZER_UNLOCKED;
mcpwm_cap_timer_handle_t timer;
mcpwm_cap_channel_handle_t channels[2];
unsigned mux, route, pin, oe, old[2];
bool used, attached, enabled[2], timer_enabled, running;
int64_t start;

bool IRAM_ATTR edge(mcpwm_cap_channel_handle_t, const mcpwm_capture_event_data_t *e,void*) {
    portENTER_CRITICAL_ISR(&lock);
    if (e->cap_edge==MCPWM_CAP_EDGE_NEG) on_fall();
    if (data.count < 40) {
        auto &slot=data.edges[data.count++];
        slot.ticks=e->cap_value;
        slot.rise=e->cap_edge==MCPWM_CAP_EDGE_POS;
    } else data.overflow=true;
    portEXIT_CRITICAL_ISR(&lock);
    return false;
}
bool intact() {
    return REG_READ(IO_MUX_GPIO2_REG)==mux && REG_READ(GPIO_FUNC2_OUT_SEL_CFG_REG)==route &&
        REG_READ(GPIO_PIN2_REG)==pin && (REG_READ(GPIO_ENABLE_REG)&BIT(2))==oe &&
        !(REG_READ(RTC_CNTL_PAD_HOLD_REG)&RTC_CNTL_TOUCH_PAD2_HOLD_M) &&
        !(REG_READ(RTC_CNTL_PWC_REG)&RTC_CNTL_PAD_FORCE_HOLD_M);
}
bool mapped() {
    return (REG_READ(matrix[0])&255)==(BIT(7)|2) && (REG_READ(matrix[1])&255)==(BIT(7)|2);
}
bool cleanup() {
    bool ok=true;
    if (running) ok &= mcpwm_capture_timer_stop(timer)==ESP_OK;
    for (int i=1;i>=0;i--) {
        if (enabled[i]) ok &= mcpwm_capture_channel_disable(channels[i])==ESP_OK;
        if (channels[i]) {
            // IDF deletion routes the input to constant zero. Restore the
            // previously unused input selection, never the output matrix.
            ok &= mcpwm_del_capture_channel(channels[i])==ESP_OK;
            REG_WRITE(matrix[i],old[i]);
            ok &= REG_READ(matrix[i])==old[i];
        }
    }
    if (timer_enabled) ok &= mcpwm_capture_timer_disable(timer)==ESP_OK;
    if (timer) ok &= mcpwm_del_capture_timer(timer)==ESP_OK;
    attached=false;
    if(ok && intact()){
        running=timer_enabled=enabled[0]=enabled[1]=false;
        timer=nullptr;
        channels[0]=channels[1]=nullptr;
        used=false;
        return true;
    }
    return false;
}
bool setup() {
    mcpwm_capture_timer_config_t t{};
    t.group_id=0;
    t.clk_src=MCPWM_CAPTURE_CLK_SRC_APB;
    if (mcpwm_new_capture_timer(&t,&timer)!=ESP_OK ||
        mcpwm_capture_timer_get_resolution(timer,&data.hz)!=ESP_OK || data.hz!=80000000) return false;
    // IDF 5.5.4 reserves the first free channel in ascending order on a fresh timer.
    // gpio_num=-1 avoids gpio_func_sel, output enabling and all pull changes.
    for (int i=0;i<2;i++) {
        mcpwm_capture_channel_config_t c{};
        c.gpio_num=-1;
        c.prescale=1;
        c.flags.pos_edge=i==0;
        c.flags.neg_edge=i==1;
        mcpwm_capture_event_callbacks_t cb{};
        cb.on_cap=edge;
        if (mcpwm_new_capture_channel(timer,&c,&channels[i])!=ESP_OK ||
            mcpwm_capture_channel_register_event_callbacks(channels[i],&cb,nullptr)!=ESP_OK) return false;
        esp_rom_gpio_connect_in_signal(2,PWM0_CAP0_IN_IDX+i,false);
    }
    if (!intact() || !mapped() || mcpwm_capture_timer_enable(timer)!=ESP_OK) return false;
    timer_enabled=true;
    for (int i=0;i<2;i++) {
        if (mcpwm_capture_channel_enable(channels[i])!=ESP_OK) return false;
        enabled[i]=true;
    }
    if (mcpwm_capture_timer_start(timer)!=ESP_OK) return false;
    running=true;
    start=esp_timer_get_time();
    data.before_low=!(REG_READ(GPIO_IN_REG)&BIT(2));
    return data.before_low && intact() && mapped();
}
}
extern "C" bool act02_capture_begin() {
    if (used || xPortGetCoreID()!=0) return false;
    data={};
    used=true;
    mux=REG_READ(IO_MUX_GPIO2_REG);
    pin=REG_READ(GPIO_PIN2_REG);
    oe=REG_READ(GPIO_ENABLE_REG)&BIT(2);
    route=REG_READ(GPIO_FUNC2_OUT_SEL_CFG_REG);
    for (int i=0;i<2;i++) old[i]=REG_READ(matrix[i]);
    // Require input enabled by the pin owner. An unconfigured pin is not a test.
    if ((mux&(MCU_SEL_M|FUN_IE_M))!=((PIN_FUNC_GPIO<<MCU_SEL_S)|FUN_IE_M) ||
        oe || (route&0xfff)!=(LEDC_LS_SIG_OUT1_IDX|GPIO_FUNC2_OEN_SEL) || ((old[0]|old[1])&BIT(7)) ||
        (REG_READ(GPIO_IN_REG)&BIT(2)) || !intact()) return false;
    if (!setup()) { cleanup(); return false; }
    attached=true;
    return true;
}
extern "C" bool act02_capture_end(pad2::Report *out) {
    if (!attached || xPortGetCoreID()!=0) return false;
    const auto elapsed=esp_timer_get_time()-start;
    const bool low=!(REG_READ(GPIO_IN_REG)&BIT(2));
    const bool same=intact() && mapped();
    const bool restored=cleanup();
    if (!out) return false;
    portENTER_CRITICAL(&lock);
    *out=data;
    portEXIT_CRITICAL(&lock);
    out->after_low=low;
    out->unchanged=same && restored;
    out->elapsed_us=elapsed;
    return out->unchanged && low && !out->overflow && elapsed>0 && elapsed<=500000;
}
