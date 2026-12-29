#include "controller.hpp"

#include <algorithm>
#include <cmath>

namespace petfeeder::dispense {
namespace {
using servo::Command;
using servo::GatePosition;
using servo::ServoState;

constexpr uint32_t ack_ms = 250;
constexpr int64_t servo_stale_ms = 250;
constexpr float max_scale_reading_g = 100000;

bool finite_between(float value, float min, float max)
{
    return std::isfinite(value) && value >= min && value <= max;
}

bool fresh(const system_state::WeightChannelState &weight, int64_t now)
{
    return weight.raw_valid && weight.calibrated && weight.weight_valid &&
           weight.calibration == system_state::CalibrationStatus::Calibrated &&
           finite_between(weight.weight_g, -max_scale_reading_g, max_scale_reading_g) &&
           weight.sample_time_ms >= 0 && now >= weight.sample_time_ms &&
           now - weight.sample_time_ms < system_state::weight_stale_ms;
}

bool valid_pair(const system_state::WeightState &weights, int64_t now, uint32_t max_skew)
{
    return fresh(weights.bowl, now) && fresh(weights.hopper, now) &&
           std::abs(weights.bowl.sample_time_ms - weights.hopper.sample_time_ms) <= max_skew;
}

bool updated(const ServoState &gate, int64_t now)
{
    return gate.enabled && gate.last_update_ms >= 0 && now >= gate.last_update_ms &&
           now - gate.last_update_ms <= servo_stale_ms;
}

bool closed(const ServoState &gate)
{
    return gate.commanded_position == GatePosition::Closed && gate.motion_estimated_complete &&
           gate.pwm_output_known && !gate.pwm_active;
}

bool ready(const ServoState &gate, int64_t now)
{
    return updated(gate, now) && gate.armed && gate.configured && !gate.maintenance &&
           gate.fault == servo::Fault::None && gate.status == servo::Status::Idle && closed(gate) &&
           gate.motion_ms >= 100 && gate.motion_ms < gate.motion_timeout_ms &&
           gate.motion_timeout_ms < gate.max_open_ms && gate.max_open_ms <= 5000;
}

bool excess(Reason reason)
{
    return reason == Reason::HopperExcess || reason == Reason::OverTarget;
}

Outcome abort_outcome(Reason reason)
{
    switch (reason) {
    case Reason::Cancelled: return Outcome::Cancelled;
    case Reason::HopperExcess:
    case Reason::OverTarget: return Outcome::Excess;
    default: return Outcome::Fault;
    }
}
}

bool valid_config(const Config &c)
{
    return finite_between(c.min_target_g, 1, 50) &&
           finite_between(c.max_target_g, c.min_target_g, 100) &&
           finite_between(c.default_target_g, c.min_target_g, c.max_target_g) &&
           finite_between(c.tolerance_g, 0.1f, 5) && c.tolerance_g < c.min_target_g &&
           finite_between(c.coarse_remaining_g, c.tolerance_g, c.max_target_g) &&
           finite_between(c.early_close_g, 0, c.coarse_remaining_g) && c.early_close_g < c.min_target_g &&
           finite_between(c.stock_reserve_g, 0, 1000) &&
           finite_between(c.bowl_drop_g, 0.1f, 50) &&
           finite_between(c.sample_jump_g, c.bowl_drop_g, 100) &&
           finite_between(c.imbalance_g, 0.1f, 50) &&
           finite_between(c.progress_g, 0.1f, c.imbalance_g) &&
           finite_between(c.hopper_safety_g, 0.1f, 30) &&
           c.control_period_ms >= 10 && c.control_period_ms <= 100 &&
           c.top_up_pulse_ms >= c.control_period_ms && c.top_up_pulse_ms <= 1000 &&
           c.max_top_up_attempts > 0 && c.max_top_up_attempts <= 5 &&
           c.max_total_open_ms >= 500 && c.max_total_open_ms <= 10000 &&
           c.settle_hold_ms >= c.control_period_ms && c.settle_hold_ms < c.settle_timeout_ms &&
           c.settle_timeout_ms <= 5000 &&
           c.transaction_timeout_ms > c.max_total_open_ms + c.settle_timeout_ms &&
           c.transaction_timeout_ms <= 30000 &&
           c.max_sample_skew_ms > 0 && c.max_sample_skew_ms < system_state::weight_stale_ms &&
           c.imbalance_ms >= c.max_sample_skew_ms && c.imbalance_ms <= 2000 &&
           c.no_flow_ms >= c.imbalance_ms && c.no_flow_ms <= 4000;
}

bool valid_request(const Config &config, Request request)
{
    return request.request_id && finite_between(request.target_g, config.min_target_g,
                                               config.max_target_g);
}

Submission Inbox::submit(Request request)
{
    if (!request.request_id) return Submission::Invalid;
    if (std::find(recent_.begin(), recent_.end(), request.request_id) != recent_.end()) {
        return Submission::Duplicate;
    }
    if (reserved_) return Submission::Busy;
    reserved_ = request.request_id;
    request_ = request;
    pending_ = true;
    recent_[next_] = reserved_;
    next_ = (next_ + 1) % recent_.size();
    return Submission::Queued;
}

Submission Inbox::cancel(uint32_t id)
{
    if (!id || id != reserved_) return Submission::NoMatch;
    cancelled_ = true;
    return Submission::Queued;
}

bool Inbox::take(Request &request)
{
    if (!pending_) return false;
    request = request_;
    pending_ = false;
    return true;
}

Controller::Controller(bool enabled, Config config, Actuator &actuator)
    : config_(config), actuator_(actuator)
{
    state_.enabled = enabled;
}

void Controller::start(Request request, int64_t now, const system_state::WeightState &weights,
                       const ServoState &gate, bool owns_gate, bool cancelled)
{
    if (!state_.enabled || state_.active || state_.recovery_required) return;
    state_ = {};
    state_.enabled = state_.active = true;
    state_.request_id = request.request_id;
    state_.target_g = request.target_g;
    state_.phase = Phase::Precheck;
    state_.updated_ms = started_ = now;
    state_.servo_fault = gate.fault;
    used_open_ms_ = 0;
    cycle_started_ = cycle_ack_ = -1;
    closing_reason_ = Reason::None;
    ticket_ = 0;

    if (cancelled) return finish(Outcome::Cancelled, Reason::Cancelled);
    if (!valid_config(config_)) return finish(Outcome::Rejected, Reason::Configuration);
    if (!valid_request(config_, request)) return finish(Outcome::Rejected, Reason::Target);
    if (!owns_gate) return finish(Outcome::Rejected, Reason::Ownership);
    if (!ready(gate, now)) return finish(Outcome::Rejected, Reason::ServoUnavailable);
    state_.estimated_closed = true;
    if (!valid_pair(weights, now, config_.max_sample_skew_ms)) {
        return finish(Outcome::Rejected, Reason::WeightInvalid);
    }
    if (!weights.bowl.stable || !weights.hopper.stable) {
        return finish(Outcome::Rejected, Reason::WeightUnstable);
    }
    if (weights.hopper.weight_g < request.target_g + config_.stock_reserve_g) {
        return finish(Outcome::Rejected, Reason::Stock);
    }
    servo_timeout_ = gate.motion_timeout_ms;
    servo_open_limit_ = gate.max_open_ms;
    if (!has_open_budget(now, config_.control_period_ms)) {
        return finish(Outcome::Rejected, Reason::OpenBudget);
    }

    previous_ = weights;
    state_.bowl_initial_g = weights.bowl.weight_g;
    state_.hopper_initial_g = weights.hopper.weight_g;
    state_.bowl_initial_ms = weights.bowl.sample_time_ms;
    state_.hopper_initial_ms = weights.hopper.sample_time_ms;
    state_.bowl_delta_g = state_.hopper_delta_g = 0;
    state_.remaining_g = request.target_g;
    state_.measurement_valid = true;
    imbalance_from_ = -1;
    if (!open(request.target_g > config_.coarse_remaining_g ? Phase::Coarse : Phase::Fine, now)) {
        const auto reason = rejected_open_reason();
        finish(abort_outcome(reason), reason);
    }
}

Reason Controller::rejected_open_reason() const
{
    const auto interrupted = actuator_.command_interruption();
    return interrupted == Reason::None ? Reason::CommandRejected : interrupted;
}

bool Controller::has_open_budget(int64_t now, uint32_t run_ms) const
{
    const auto reserve = ack_ms + run_ms + servo_timeout_ + 2 * config_.control_period_ms;
    return used_open_ms_ + reserve < config_.max_total_open_ms &&
           now - started_ + reserve < config_.transaction_timeout_ms &&
           ack_ms + run_ms + 2 * config_.control_period_ms < servo_open_limit_;
}

bool Controller::open(Phase phase, int64_t now)
{
    const auto command = phase == Phase::Coarse ? Command::MoveOpen : Command::MovePartial;
    if (actuator_.command(command, ticket_) != servo::Result::Ok) return false;
    state_.opening_possible = true;
    state_.phase = phase;
    state_.estimated_closed = false;
    issued_ = now;
    cycle_ack_ = -1;
    if (cycle_started_ < 0) {
        cycle_started_ = progress_time_ = now;
        progress_bowl_ = state_.bowl_delta_g;
        progress_hopper_ = state_.hopper_delta_g;
    }
    return true;
}

void Controller::clear_measurement()
{
    state_.measurement_valid = false;
    state_.bowl_delta_g = state_.hopper_delta_g = state_.remaining_g = unavailable_g;
}

Reason Controller::update_measurement(int64_t now, const system_state::WeightState &weights)
{
    if (weights.bowl.calibration_revision != previous_.bowl.calibration_revision ||
        weights.hopper.calibration_revision != previous_.hopper.calibration_revision) {
        clear_measurement();
        return Reason::CalibrationChanged;
    }
    if (!valid_pair(weights, now, config_.max_sample_skew_ms) ||
        weights.bowl.sample_time_ms < previous_.bowl.sample_time_ms ||
        weights.hopper.sample_time_ms < previous_.hopper.sample_time_ms) {
        clear_measurement();
        return Reason::WeightInvalid;
    }

    state_.measurement_valid = true;
    state_.bowl_delta_g = weights.bowl.weight_g - state_.bowl_initial_g;
    state_.hopper_delta_g = state_.hopper_initial_g - weights.hopper.weight_g;
    state_.remaining_g = state_.target_g - state_.bowl_delta_g;
    const float bowl_step = weights.bowl.weight_g - previous_.bowl.weight_g;
    const float hopper_step = weights.hopper.weight_g - previous_.hopper.weight_g;
    previous_ = weights;

    if (state_.hopper_delta_g > state_.target_g + config_.hopper_safety_g) return Reason::HopperExcess;
    if (state_.bowl_delta_g < -config_.bowl_drop_g || bowl_step < -config_.bowl_drop_g) {
        return Reason::BowlLoss;
    }
    if (bowl_step > config_.sample_jump_g) return Reason::BowlJump;
    if (state_.hopper_delta_g < -config_.bowl_drop_g || hopper_step > config_.bowl_drop_g) {
        return Reason::HopperIncrease;
    }
    if (hopper_step < -config_.sample_jump_g) return Reason::HopperJump;
    if (state_.bowl_delta_g > state_.target_g + config_.tolerance_g) return Reason::OverTarget;
    if (std::abs(state_.bowl_delta_g - state_.hopper_delta_g) <= config_.imbalance_g) {
        imbalance_from_ = -1;
    } else if (imbalance_from_ < 0) {
        imbalance_from_ = now;
    } else if (now - imbalance_from_ >= config_.imbalance_ms) {
        return Reason::Imbalance;
    }
    return Reason::None;
}

void Controller::close(Reason reason, int64_t now)
{
    if (reason != Reason::None && closing_reason_ == Reason::None) {
        closing_reason_ = reason;
        state_.abort_trigger = reason;
    }
    if (cycle_started_ < 0) {
        if (state_.phase == Phase::Settling && excess(reason)) return;
        return finish(abort_outcome(reason), reason);
    }
    if (state_.phase == Phase::Closing || state_.phase == Phase::Aborting) {
        if (closing_reason_ != Reason::None) state_.phase = Phase::Aborting;
        return;
    }

    state_.phase = closing_reason_ == Reason::None ? Phase::Closing : Phase::Aborting;
    issued_ = now;
    // A rejected close can mean an external Stop/Disarm is already queued.
    // Reserve the phase while observing that emergency action or timing out.
    ticket_ = 0;
    if (actuator_.command(Command::MoveClosed, ticket_) != servo::Result::Ok &&
        closing_reason_ == Reason::None) {
        closing_reason_ = Reason::CloseFailed;
        state_.abort_trigger = closing_reason_;
        state_.phase = Phase::Aborting;
    }
}

void Controller::check_close(int64_t now, const ServoState &gate)
{
    const bool acknowledged = ticket_ && gate.last_ticket == ticket_;
    const bool accepted_close = acknowledged && gate.last_result == servo::Result::Ok;
    const bool observed_close = updated(gate, now) && closed(gate) &&
                                gate.command_time_ms >= cycle_started_;
    if (observed_close && (accepted_close || closing_reason_ != Reason::None)) {
        used_open_ms_ = state_.total_open_ms;
        cycle_started_ = -1;
        state_.estimated_closed = true;
        if (closing_reason_ != Reason::None && !excess(closing_reason_)) {
            return finish(abort_outcome(closing_reason_), closing_reason_);
        }
        if (used_open_ms_ >= config_.max_total_open_ms) return finish(Outcome::Fault, Reason::OpenBudget);
        state_.phase = Phase::Settling;
        settled_from_ = now;
    } else if (now - issued_ >= servo_timeout_ + 2 * config_.control_period_ms ||
               (acknowledged && gate.last_result != servo::Result::Ok &&
                gate.fault == servo::Fault::CloseFailed)) {
        uint32_t ignored;
        actuator_.command(Command::StopPwm, ignored);
        finish(Outcome::Fault, Reason::CloseFailed);
    }
}

void Controller::record_final(const system_state::WeightState &weights)
{
    state_.final_measurement_valid = true;
    state_.bowl_final_g = weights.bowl.weight_g;
    state_.hopper_final_g = weights.hopper.weight_g;
    state_.measured_dispensed_g = state_.bowl_delta_g;
    state_.error_g = state_.bowl_delta_g - state_.target_g;
}

void Controller::settle(int64_t now, const system_state::WeightState &weights)
{
    if (now - settled_from_ >= config_.settle_timeout_ms) {
        return finish(Outcome::Fault, Reason::SettleTimeout);
    }
    if (!weights.bowl.stable || !weights.hopper.stable || imbalance_from_ >= 0 ||
        weights.bowl.sample_time_ms < settled_from_ + config_.settle_hold_ms ||
        weights.hopper.sample_time_ms < settled_from_ + config_.settle_hold_ms) return;
    if (excess(closing_reason_)) {
        record_final(weights);
        return finish(Outcome::Excess, closing_reason_);
    }
    if (std::abs(state_.remaining_g) <= config_.tolerance_g) {
        record_final(weights);
        return finish(Outcome::Success, Reason::None);
    }
    if (state_.top_up_attempts >= config_.max_top_up_attempts) {
        record_final(weights);
        return finish(Outcome::Incomplete, Reason::TopUpLimit);
    }
    if (weights.hopper.weight_g < state_.remaining_g + config_.stock_reserve_g) {
        record_final(weights);
        return finish(Outcome::Incomplete, Reason::Stock);
    }
    if (!has_open_budget(now, config_.top_up_pulse_ms)) {
        record_final(weights);
        return finish(Outcome::Incomplete, Reason::OpenBudget);
    }
    if (!open(Phase::TopUp, now)) {
        const auto reason = rejected_open_reason();
        return finish(abort_outcome(reason), reason);
    }
    ++state_.top_up_attempts;
}

void Controller::tick(int64_t now, const system_state::WeightState &weights,
                      const ServoState &gate, bool cancelled, bool interrupted)
{
    if (!state_.active) return;
    if (now < state_.updated_ms) {
        clear_measurement();
        close(Reason::InvalidTime, state_.updated_ms);
        return;
    }
    state_.updated_ms = now;
    state_.servo_fault = gate.fault;
    if (state_.phase == Phase::Settling) {
        state_.estimated_closed = updated(gate, now) && closed(gate);
    }
    state_.elapsed_ms = static_cast<uint32_t>(std::min<int64_t>(now - started_, UINT32_MAX));
    const auto cycle_ms = cycle_started_ < 0 ? 0 : now - cycle_started_;
    state_.total_open_ms = used_open_ms_ +
        static_cast<uint32_t>(std::min<int64_t>(cycle_ms, UINT32_MAX - used_open_ms_));

    const auto measurement = update_measurement(now, weights);
    Reason abort = measurement;
    if (interrupted) abort = Reason::ExternalStop;
    else if (cancelled) abort = Reason::Cancelled;
    else if (!updated(gate, now) || !gate.armed || gate.fault != servo::Fault::None) {
        abort = Reason::ServoFault;
    } else if (state_.elapsed_ms >= config_.transaction_timeout_ms) {
        abort = Reason::TransactionTimeout;
    } else if (state_.total_open_ms >= config_.max_total_open_ms) {
        abort = Reason::OpenBudget;
    }
    if (abort != Reason::None) close(abort, now);
    if (!state_.active) return;
    if (state_.phase == Phase::Closing || state_.phase == Phase::Aborting) {
        check_close(now, gate);
        return;
    }
    if (state_.phase == Phase::Settling) {
        if (!closed(gate)) return finish(Outcome::Fault, Reason::CloseFailed);
        settle(now, weights);
        return;
    }

    const auto guard = 2 * config_.control_period_ms;
    if (now - cycle_started_ + guard >= servo_open_limit_ ||
        state_.total_open_ms + servo_timeout_ + guard >= config_.max_total_open_ms) {
        return close(Reason::OpenBudget, now);
    }
    if (state_.elapsed_ms + servo_timeout_ + guard >= config_.transaction_timeout_ms) {
        return close(Reason::TransactionTimeout, now);
    }
    if (ticket_ && gate.last_ticket == ticket_) {
        if (gate.last_result != servo::Result::Ok) return close(Reason::CommandRejected, now);
        cycle_ack_ = gate.command_time_ms;
        ticket_ = 0;
    } else if (ticket_ && now - issued_ >= ack_ms) {
        return close(Reason::CommandRejected, now);
    }

    const float cutoff = state_.phase == Phase::TopUp ? config_.tolerance_g : config_.early_close_g;
    if (state_.remaining_g <= cutoff ||
        (state_.phase == Phase::TopUp && cycle_ack_ >= 0 && now - cycle_ack_ >= config_.top_up_pulse_ms)) {
        return close(Reason::None, now);
    }
    if (state_.bowl_delta_g - progress_bowl_ >= config_.progress_g &&
        state_.hopper_delta_g - progress_hopper_ >= config_.progress_g) {
        progress_time_ = now;
        progress_bowl_ = state_.bowl_delta_g;
        progress_hopper_ = state_.hopper_delta_g;
    } else if (now - progress_time_ >= config_.no_flow_ms) {
        return close(Reason::NoFlow, now);
    }
    if (state_.phase == Phase::Coarse && !ticket_ && gate.status == servo::Status::Idle &&
        state_.remaining_g <= config_.coarse_remaining_g && !open(Phase::Fine, now)) {
        close(rejected_open_reason(), now);
    }
}

void Controller::finish(Outcome outcome, Reason reason)
{
    state_.active = false;
    state_.phase = Phase::Finished;
    state_.outcome = outcome;
    state_.reason = reason;
    state_.recovery_required = outcome == Outcome::Fault || reason == Reason::HopperExcess;
}

bool Controller::clear_fault(int64_t now, const ServoState &gate)
{
    if (state_.active || !state_.recovery_required || !ready(gate, now)) return false;
    state_.recovery_required = false;
    return true;
}
}
