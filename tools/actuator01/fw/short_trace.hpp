#pragma once
#include <cstdint>

namespace petfeeder::bench {
struct Pair { uint32_t start, in, out, end; };
struct Burst {
    Pair raw[4]{};
    unsigned n{}, before{}, writes{}, cpu{}, mhz{};
    bool isr{};
    // One shot. Never wait for a particular elapsed time. The caller already
    // rewrote LOW if necessary. Leave immediately on a new unsafe observation.
    template<class Pins, class Guard>
    [[gnu::always_inline]] void capture(Pins &io, Guard &g, int64_t t) {
        if (n || !g.trace.samples) return;
        before = g.trace.retries;
        for (auto &r : raw) {
            const auto a = io.cycles();
            const auto in = io.input_word();
            const auto out = io.output_word();
            const auto b = io.cycles();
            if ((in|out)&2) {
                g.retry_low();
                ++writes;
                g.fault(t);
            }
            r = {a,in,out,b};
            ++n;
            if ((in|out)&2) break;
        }
        cpu = io.core();
        mhz = io.mhz();
        isr = io.isr();
    }
    template<class Trace>
    const char *classify(const Trace &d, bool config, bool complete) const {
        if (!config || d.bad_config) return "CONFIG_FAULT";
        if (d.latch_bits) return "OUTPUT_LATCH_HIGH";
        bool low = !(d.input_bits & 1), high = !low, rebound = d.rebound;
        for (unsigned i=0; i<n; ++i) {
            if (raw[i].out & 2) return "OUTPUT_LATCH_HIGH";
            if (raw[i].in & 2) { rebound |= low; high = true; }
            else low = true;
        }
        for (unsigned i=1; i<d.samples; ++i) {
            if (d.input_bits & (1u<<i)) { rebound |= low; high = true; }
            else low = true;
        }
        if (rebound) return "REBOUND_HIGH";
        if (!complete || !n || d.samples != 5 || d.pre_fault || (high && !before && !writes))
            return "SHUTDOWN_UNCONFIRMED";
        if (!low) return "PERSISTENT_HIGH";
        return high ? "TRANSIENT_READBACK_HIGH" : "IMMEDIATE_LOW";
    }
};
}
