#include "behavior.hpp"
#include <cmath>

namespace petfeeder::behavior {
Reason Tracker::validate(const Input &i) const
{
    const auto &v = i.vision.vision;
    const auto &b = i.bowl;
    const auto t = i.vision.captured_ms;
    const auto s = b.sample_time_ms;
    if (i.vision_session != i.bowl_session || (now_ >= 0 && session_ != i.vision_session))
        return Reason::Session;
    if (!v.valid || !v.has_frame || (v.state != Presence::Present && v.state != Presence::Absent))
        return Reason::Vision;
    if (t < 0 || s < 0 || t > i.now_ms || s > i.now_ms || i.now_ms < now_ ||
        t < capture_ || s < sample_) return Reason::Time;
    if (now_ >= 0) {
        const uint32_t step = v.frame_id - frame_;
        if (step >= 0x80000000u || (step == 0 && (t != capture_ ||
            (v.state == Presence::Present) != in_area_))) return Reason::Sequence;
    }
    if (i.now_ms - t >= 2000) return Reason::VisionStale;
    if (i.now_ms - s >= system_state::weight_stale_ms) return Reason::WeightStale;
    if (t - s > 750 || s - t > 750) return Reason::Skew;
    if (!b.raw_valid || b.error != system_state::WeightError::None) return Reason::Raw;
    if (!b.calibrated || b.calibration != system_state::CalibrationStatus::Calibrated)
        return Reason::Calibration;
    if (!i.net_confirmed) return Reason::Tare;
    if (!b.weight_valid) return Reason::Weight;
    if (!std::isfinite(b.weight_g)) return Reason::NonFinite;
    if (b.weight_g < 0 || b.weight_g > 100000) return Reason::Range;
    if (!b.stable) return Reason::Unstable;
    if (s == sample_ && b.weight_g != last_g_) return Reason::Sequence;
    return Reason::Valid;
}

Result Tracker::update(const Input &i, bool observe_drop)
{
    Result r{i.now_ms, i.vision.captured_ms, i.bowl.sample_time_ms,
             i.vision.vision.state, i.bowl.weight_g};
    r.rule_a_reason = validate(i);
    if (r.rule_a_reason != Reason::Valid) {
        count_ = 0;
        r.rule_b_reason = r.rule_a_reason;
        return r;
    }
    r.rule_a_valid = true;
    r.bowl_low = r.bowl_weight_g < r.threshold_g;
    r.rule_a_state = r.pet_in_roi == Presence::Present && r.bowl_low
                         ? State::Eating : State::NotEating;
    if (observe_drop) candidate(i, r);
    else count_ = 0;
    now_ = r.timestamp;
    capture_ = r.captured_ms;
    sample_ = r.sample_ms;
    session_ = i.vision_session;
    frame_ = i.vision.vision.frame_id;
    revision_ = i.bowl.calibration_revision;
    last_g_ = r.bowl_weight_g;
    in_area_ = r.pet_in_roi == Presence::Present;
    return r;
}

void Tracker::candidate(const Input &i, Result &r)
{
    if (i.disturbed || r.pet_in_roi != Presence::Present) {
        count_ = 0;
        r.rule_b_reason = i.disturbed ? Reason::Interference : Reason::Valid;
        if (!i.disturbed) r.rule_b_state = State::NotEating;
        return;
    }
    if (!in_area_ || revision_ != i.bowl.calibration_revision ||
        r.sample_ms - sample_ > 1500 || r.captured_ms - capture_ >= 2000 ||
        i.vision.vision.frame_id - frame_ > 1) count_ = 0;
    if (count_ && (r.bowl_weight_g - last_g_ > 0.75f || last_g_ - r.bowl_weight_g > 4.0f)) {
        count_ = 0;
        r.rule_b_reason = Reason::Step;
        return;
    }
    // Unsigned differences are safe across low-word wrap (continuous short window).
    const uint32_t ms = static_cast<uint32_t>(r.sample_ms);
    unsigned best = 501;
    for (unsigned j = 0; j < count_; ++j) {
        const auto age = ms - samples_[j].ms;
        const auto distance = age > 3000 ? age - 3000 : 3000 - age;
        if (distance < best) {
            best = distance;
            r.drop_g = samples_[j].grams - r.bowl_weight_g;
        }
    }
    if (best <= 500) {
        r.rule_b_reason = Reason::Valid;
        r.rule_b_state = r.drop_g >= 2.0f ? State::Eating : State::NotEating;
    }
    if (!count_) next_ = 0;
    if (!count_ || ms - samples_[(next_ + 9) % 10].ms >= 400) {
        samples_[next_] = {ms, r.bowl_weight_g};
        next_ = (next_ + 1) % 10;
        if (count_ < 10) ++count_;
    }
}
}
