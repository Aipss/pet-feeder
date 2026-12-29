#include "vision_state.hpp"

namespace petfeeder {

VisionStateTracker::VisionStateTracker(VisionConfig config)
    : config_(config), config_valid_(valid_config(config))
{
    reset();
}

bool VisionStateTracker::valid_config(const VisionConfig &config)
{
    return config.window_size > 0 && config.window_size <= max_window_size &&
           config.enter_required_frames > 0 && config.enter_required_frames <= config.window_size &&
           config.exit_consecutive_frames > 0 && config.stale_timeout_ms > 0;
}

void VisionStateTracker::reset()
{
    state_ = {};
    now_ms_ = -1;
    invalidate(VisionReason::Initial);
}

VisionState VisionStateTracker::invalidate(VisionReason reason)
{
    next_ = 0;
    accepted_ms_ = -1;
    const bool has_frame = state_.has_frame;
    const uint32_t frame_id = state_.frame_id;
    const auto exit_epoch = state_.exit_epoch;
    state_ = {};
    state_.has_frame = has_frame;
    state_.frame_id = frame_id;
    state_.exit_epoch = exit_epoch;
    state_.reason = config_valid_ ? reason : VisionReason::InvalidConfig;
    return state_;
}

bool VisionStateTracker::advance_time(int64_t now_ms)
{
    if (!config_valid_) {
        return false;
    }
    if (now_ms < 0 || now_ms < now_ms_) {
        invalidate(VisionReason::InvalidTime);
        return false;
    }
    now_ms_ = now_ms;
    if (accepted_ms_ >= 0 && now_ms - accepted_ms_ >= config_.stale_timeout_ms) {
        invalidate(VisionReason::Stale);
    }
    return true;
}

VisionState VisionStateTracker::tick(int64_t now_ms)
{
    advance_time(now_ms);
    return state_;
}

VisionState VisionStateTracker::update(RoiFrameResult roi, uint32_t frame_id,
                                       int64_t captured_ms, int64_t now_ms)
{
    if (!advance_time(now_ms)) {
        return state_;
    }
    if (roi.pet_in_roi_raw && !roi.pet_detected) {
        return invalidate(VisionReason::InconsistentRoiFlags);
    }

    auto reason = VisionReason::Accumulating;
    if (state_.has_frame) {
        const uint32_t step = frame_id - state_.frame_id;
        if (step == 0 || step >= 0x80000000u) {
            return state_;
        }
        if (step > 1) {
            invalidate(VisionReason::FrameGap);
            reason = VisionReason::FrameGap;
        }
    }
    if (reason == VisionReason::Accumulating && state_.reason == VisionReason::Stale) {
        reason = VisionReason::StaleRecovery;
    }

    state_.has_frame = true;
    state_.frame_id = frame_id;
    if (!roi.valid) {
        return invalidate(VisionReason::InvalidRoi);
    }
    if (captured_ms < 0 || captured_ms > now_ms || captured_ms < accepted_ms_) {
        return invalidate(VisionReason::InvalidTime);
    }
    if (now_ms - captured_ms >= config_.stale_timeout_ms) {
        return invalidate(VisionReason::Stale);
    }

    if (state_.window_count == config_.window_size) {
        state_.positive_count -= window_[next_];
    } else {
        ++state_.window_count;
    }
    window_[next_] = roi.pet_in_roi_raw;
    next_ = (next_ + 1) % config_.window_size;
    state_.positive_count += roi.pet_in_roi_raw;

    int negatives = 0;
    bool present = state_.pet_present;
    if (present) {
        negatives = roi.pet_in_roi_raw ? 0 : state_.consecutive_negative + 1;
        present = negatives < config_.exit_consecutive_frames;
        reason = present ? VisionReason::Present : VisionReason::ExitConfirmed;
        if (!present && !++state_.exit_epoch) ++state_.exit_epoch;
    } else if (state_.window_count == config_.window_size &&
               state_.positive_count >= config_.enter_required_frames) {
        present = true;
        reason = VisionReason::EnterConfirmed;
    }

    accepted_ms_ = captured_ms;
    state_.valid = true;
    state_.state = present ? Presence::Present : Presence::Absent;
    state_.pet_present = present;
    state_.pet_detected = roi.pet_detected;
    state_.pet_in_roi_raw = roi.pet_in_roi_raw;
    state_.consecutive_negative = negatives;
    state_.reason = reason;
    return state_;
}
}
