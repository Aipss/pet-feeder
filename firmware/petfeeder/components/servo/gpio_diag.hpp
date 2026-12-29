#pragma once
#include "soc/rtc_cntl_reg.h"
#include "soc/rtc_io_reg.h"
#include "soc/sens_reg.h"
#include "soc/gpio_sig_map.h"

namespace petfeeder::bench {
// S3 only. Read the active digital mux and RTC hold registers without changing
// the pad or clocks. RTC mux data is unavailable when its clock is gated.
struct Registers {
    unsigned in, out, oe, mux, route, pin, mux2, route2, hold, pwc, clk, rtc1, rtc2;
    [[gnu::always_inline]] static Registers capture() {
        Registers r{REG_READ(GPIO_IN_REG), REG_READ(GPIO_OUT_REG), REG_READ(GPIO_ENABLE_REG),
            REG_READ(IO_MUX_GPIO1_REG), REG_READ(GPIO_FUNC1_OUT_SEL_CFG_REG), REG_READ(GPIO_PIN1_REG),
            REG_READ(IO_MUX_GPIO2_REG), REG_READ(GPIO_FUNC2_OUT_SEL_CFG_REG),
            REG_READ(RTC_CNTL_PAD_HOLD_REG), REG_READ(RTC_CNTL_PWC_REG),
            REG_READ(SENS_SAR_PERI_CLK_GATE_CONF_REG),0,0};
        if (r.clk & SENS_IOMUX_CLK_EN_M) {
            r.rtc1 = REG_READ(RTC_IO_TOUCH_PAD1_REG);
            r.rtc2 = REG_READ(RTC_IO_TOUCH_PAD2_REG);
        }
        return r;
    }
    [[gnu::always_inline]] bool held(unsigned mask) const {
        return (hold & mask) || (pwc & RTC_CNTL_PAD_FORCE_HOLD_M);
    }
    [[gnu::always_inline]] bool gpio2() const {
        return (mux2 & (MCU_SEL_M|FUN_IE_M|FUN_PD_M|FUN_PU_M)) ==
                   ((PIN_FUNC_GPIO<<MCU_SEL_S)|FUN_IE_M|FUN_PD_M) &&
               (route2 & (GPIO_FUNC2_OEN_SEL|GPIO_FUNC2_OEN_INV_SEL)) == GPIO_FUNC2_OEN_SEL &&
               !(oe & BIT(2)) && !held(RTC_CNTL_TOUCH_PAD2_HOLD_M) && !(rtc2 & RTC_IO_TOUCH_PAD2_MUX_SEL_M);
    }
    [[gnu::always_inline]] bool configured() const {
        return (mux & (MCU_SEL_M|FUN_IE_M|FUN_PU_M|FUN_PD_M)) ==
                   ((PIN_FUNC_GPIO<<MCU_SEL_S)|FUN_IE_M) &&
               (route & 0xfff) == SIG_GPIO_OUT_IDX && (oe & BIT(1)) &&
               !(pin & GPIO_PIN1_PAD_DRIVER_M) && !held(RTC_CNTL_TOUCH_PAD1_HOLD_M) &&
               !(rtc1 & RTC_IO_TOUCH_PAD1_MUX_SEL_M) && gpio2();
    }
};
}
