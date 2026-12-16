#pragma once

#include "dispense_state.hpp"
#include "weight_state.hpp"

#include <array>

namespace petfeeder::dispense {

struct Config {
    float default_target_g = dispense::default_target_g;
    float min_target_g = minimum_target_g;
    float max_target_g = maximum_target_g;
    float tolerance_g = 2;
    float coarse_remaining_g = 5;
    float early_close_g = 1;
    float stock_reserve_g = default_stock_reserve_g;
    float bowl_drop_g = 3;
    float sample_jump_g = 12;
    float imbalance_g = 4;
    float progress_g = 0.4f;
    float hopper_safety_g = 3;
    uint32_t top_up_pulse_ms = 200;
    uint32_t max_top_up_attempts = 3;
    uint32_t max_total_open_ms = 5000;
    uint32_t settle_timeout_ms = 3000;
    uint32_t settle_hold_ms = 300;
    uint32_t transaction_timeout_ms = 15000;
    uint32_t control_period_ms = 50;
    uint32_t max_sample_skew_ms = 250;
    uint32_t imbalance_ms = 400;
    uint32_t no_flow_ms = 1000;
};

inline constexpr Config defaults{};
bool valid_config(const Config &config);
bool valid_request(const Config &config, Request request);

// Caller serializes access. One active or pending request, with a bounded boot-local ID history.
class Inbox {
public:
    Submission submit(Request request);
    Submission cancel(uint32_t id);
    bool take(Request &request);
    bool cancelled() const { return cancelled_; }
    bool busy() const { return reserved_ != 0; }
    void finish() { reserved_ = 0; pending_ = cancelled_ = false; }
private:
    std::array<uint32_t, 16> recent_{};
    unsigned next_ = 0;
    uint32_t reserved_ = 0;
    Request request_;
    bool pending_ = false;
    bool cancelled_ = false;
};

class Actuator {
public:
    virtual Reason command_interruption() const { return Reason::None; }
    virtual servo::Result command(servo::Command command, uint32_t &ticket) = 0;
protected:
    ~Actuator() = default;
};

class Controller {
public:
    Controller(bool enabled, Config config, Actuator &actuator);
    void start(Request request, int64_t now, const system_state::WeightState &weights,
               const servo::ServoState &gate, bool owns_gate, bool cancelled = false);
    void tick(int64_t now, const system_state::WeightState &weights,
              const servo::ServoState &gate, bool cancelled, bool interrupted);
    bool clear_fault(int64_t now, const servo::ServoState &gate);
    const DispenseState &state() const { return state_; }

private:
    bool open(Phase phase, int64_t now);
    Reason rejected_open_reason() const;
    void close(Reason reason, int64_t now);
    void check_close(int64_t now, const servo::ServoState &gate);
    void settle(int64_t now, const system_state::WeightState &weights);
    void finish(Outcome outcome, Reason reason);
    void clear_measurement();
    Reason update_measurement(int64_t now, const system_state::WeightState &weights);
    bool has_open_budget(int64_t now, uint32_t run_ms) const;
    void record_final(const system_state::WeightState &weights);

    Config config_;
    Actuator &actuator_;
    DispenseState state_;
    system_state::WeightState previous_;
    int64_t started_ = 0;
    int64_t cycle_started_ = -1;
    int64_t cycle_ack_ = -1;
    int64_t issued_ = 0;
    int64_t settled_from_ = 0;
    int64_t imbalance_from_ = -1;
    int64_t progress_time_ = 0;
    float progress_bowl_ = 0;
    float progress_hopper_ = 0;
    uint32_t used_open_ms_ = 0;
    uint32_t ticket_ = 0;
    uint16_t servo_timeout_ = 0;
    uint16_t servo_open_limit_ = 0;
    Reason closing_reason_ = Reason::None;
};

}
