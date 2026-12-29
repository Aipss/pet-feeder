#pragma once
#include "status.hpp"
#include "device.hpp"

namespace petfeeder::integration {

// Call on demand in the vision-enabled profile. Only the existing B producer
// owns the tracker. A concurrent publish may change the frame between reads.
inline VisionReport vision_report(const system_state::VisionSnapshot &raw,
                                  const behavior::Result &checked) {
    using behavior::Reason;
    using behavior::State;
    VisionReport out;
    out.raw = raw;
#ifdef VIS04_STANDALONE
    // A VIS03-only header must fail compilation if the standalone flag leaks in.
    static_assert(sizeof(vis03::BehaviorView) > 0);
    out.source = FusionSource::Vis04Standalone;
#else
    out.source = FusionSource::Vis03Manual;
#endif
    auto &r = out.fusion;
    r = checked;
    const auto &v = out.raw.vision;
    if (r.rule_a_valid && (!v.valid || !v.has_frame || v.state == Presence::Unknown ||
        out.raw.captured_ms < 0 || out.raw.captured_ms != r.captured_ms ||
        v.state != r.pet_in_roi)) {
        r.rule_a_valid = false;
        r.rule_a_reason = r.rule_b_reason = Reason::Vision;
    }
    if (!r.rule_a_valid) {
        r.rule_a_state = r.rule_b_state = State::Unknown;
        r.bowl_low = false;
        r.drop_g = 0;
    }
    return out;
}

// Reuse the caller's raw frame. Read B exactly once for its live validity checks.
inline VisionReport read_vision_report(const system_state::VisionSnapshot &raw) {
    return vision_report(raw, vis03::read());
}

} // namespace petfeeder::integration
