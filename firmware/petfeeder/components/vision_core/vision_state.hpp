#pragma once

#include "roi.hpp"

#include <array>

namespace petfeeder {

enum class Presence : uint8_t { Unknown, Absent, Present };
enum class VisionReason : uint8_t {
    Initial, Accumulating, EnterConfirmed, Present, ExitConfirmed, InvalidRoi,
    Stale, StaleRecovery, FrameGap, InvalidTime, InconsistentRoiFlags, InvalidConfig,
    CaptureError, DecodeError, InferenceError
};

struct VisionConfig {
    int window_size = 5;
    int enter_required_frames = 3;
    int exit_consecutive_frames = 5;
    int64_t stale_timeout_ms = 2000;
};

struct VisionState {
    bool valid = false;
    Presence state = Presence::Unknown;
    bool pet_present = false;
    bool pet_detected = false;
    bool pet_in_roi_raw = false;
    bool has_frame = false;
    uint32_t frame_id = 0;
    int window_count = 0;
    int positive_count = 0;
    int consecutive_negative = 0;
    uint32_t exit_epoch = 0;
    VisionReason reason = VisionReason::Initial;
};

class VisionStateTracker {
public:
    static constexpr int max_window_size = 32;

    explicit VisionStateTracker(VisionConfig config = {});
    static bool valid_config(const VisionConfig &config);

    // Both times are monotonic milliseconds since this device booted.
    VisionState update(RoiFrameResult roi, uint32_t frame_id, int64_t captured_ms, int64_t now_ms);
    VisionState tick(int64_t now_ms);
    VisionState invalidate(VisionReason reason);
    void reset();

private:
    bool advance_time(int64_t now_ms);

    const VisionConfig config_;
    const bool config_valid_;
    std::array<bool, max_window_size> window_{};
    int next_ = 0;
    int64_t now_ms_ = -1;
    int64_t accepted_ms_ = -1;
    VisionState state_{};
};

}
