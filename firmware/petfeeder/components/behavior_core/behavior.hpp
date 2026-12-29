#pragma once
#include "system_state.hpp"

namespace petfeeder::behavior {
enum class State : uint8_t { Unknown, NotEating, Eating };
enum class Reason : uint8_t {
    Valid, Session, Time, Sequence, Vision, VisionStale, WeightStale, Skew,
    Raw, Calibration, Tare, Weight, NonFinite, Range, Unstable, Interference,
    Window, Step
};

struct Input {
    const system_state::VisionSnapshot &vision;
    const system_state::WeightChannelState &bowl;
    int64_t now_ms;
    uint32_t vision_session;
    uint32_t bowl_session;
    bool net_confirmed; // trusted tare and bowl in place
    bool disturbed;     // dispense, recovery, handling or unknown disturbance status
};

struct Result {
    int64_t timestamp, captured_ms, sample_ms;
    Presence pet_in_roi;
    float bowl_weight_g;
    float threshold_g = 5.0f;
    bool bowl_low = false; // only meaningful when rule_a_valid
    bool rule_a_valid = false;
    State rule_a_state = State::Unknown;
    Reason rule_a_reason = Reason::Valid;
    State rule_b_state = State::Unknown;
    Reason rule_b_reason = Reason::Window;
    float drop_g = 0; // only meaningful for a valid in-area B observation
};

// One owner per boot. Recreate on boot/session change. No control outputs.
class Tracker {
public:
    Result update(const Input &input, bool observe_drop = true);
private:
    struct Point { uint32_t ms; float grams; };
    Point samples_[10]{};
    unsigned count_ = 0, next_ = 0;
    int64_t now_ = -1, capture_ = -1, sample_ = -1;
    uint32_t session_ = 0, frame_ = 0, revision_ = 0;
    float last_g_ = 0;
    bool in_area_ = false;
    Reason validate(const Input &) const;
    void candidate(const Input &, Result &);
};
}
