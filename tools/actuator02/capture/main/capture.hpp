#pragma once
#include <cstdint>
namespace pad2 {
struct Edge { uint32_t ticks; bool rise; };
struct Report {
    Edge edges[40]{};
    uint32_t hz{}, count{}, high[15]{}, period[14]{};
    bool overflow{}, before_low{}, after_low{}, unchanged{};
    int64_t elapsed_us{};
};
// Convert no clocks in the ISR. Modulo subtraction is valid in this short window.
// Tolerances in ticks must come from the independent waveform review.
inline bool check(Report &r, unsigned pulse_us, unsigned frames, unsigned width_tol, unsigned period_tol) {
    if (!r.before_low || !r.after_low || !r.unchanged || r.overflow ||
        r.elapsed_us<static_cast<int64_t>(frames)*20000+20000 || r.elapsed_us>500000 ||
        frames<3 || frames>15 || r.count!=2*frames || r.hz!=80000000 ||
        pulse_us<1300 || pulse_us>1700 || width_tol>=pulse_us*80 || period_tol>=1600000)
        return false;
    bool ok=true;
    auto near=[](uint32_t x,uint32_t y,unsigned t){return (x>y ? x-y : y-x)<=t;};
    for (unsigned i=0;i<frames;i++) {
        const auto a=r.edges[i*2], b=r.edges[i*2+1];
        r.high[i]=b.ticks-a.ticks;
        ok &= a.rise && !b.rise && near(r.high[i],pulse_us*80,width_tol);
        if (i) {
            r.period[i-1]=a.ticks-r.edges[i*2-2].ticks;
            ok &= near(r.period[i-1],1600000,period_tol) && r.high[i-1]<r.period[i-1];
        }
    }
    return ok;
}
}
// Single owner, CPU0. Attach with output already configured idle LOW; finish
// after independent shutdown and a full quiet frame. No PWM or EN API.
extern "C" bool act02_capture_begin();
extern "C" bool act02_capture_end(pad2::Report *out);
