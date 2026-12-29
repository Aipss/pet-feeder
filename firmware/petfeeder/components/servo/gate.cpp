#include "gate.hpp"

#include <algorithm>

namespace petfeeder::servo {
namespace {
unsigned priority(const Action &action)
{
    if (action.operation != Operation::Control) return 0;
    switch (action.command) {
    case Command::StopPwm: return 3;
    case Command::Disarm: return 2;
    case Command::MoveClosed: return 1;
    default: return 0;
    }
}
}

bool pulse_to_duty(uint32_t hz, uint8_t bits, uint32_t pulse, uint32_t &duty)
{
    if (!hz || hz > 1000000 || !bits || bits > 20 ||
        pulse < pulse_min_us || pulse > pulse_max_us) return false;
    const uint64_t scaled = uint64_t{pulse} * hz;
    if (scaled >= 1000000) return false;
    const auto period_counts = uint32_t{1} << bits;
    const uint64_t rounded = (scaled * period_counts + 500000) / 1000000;
    if (!rounded || rounded >= period_counts) return false;
    duty = static_cast<uint32_t>(rounded);
    return true;
}

bool valid_config(const GateConfig &c)
{
    const auto lo = std::min(c.closed_us, c.open_us);
    const auto hi = std::max(c.closed_us, c.open_us);
    return c.version == GateConfig::version_current && c.valid == 1 &&
           c.min_us >= pulse_min_us && c.max_us <= pulse_max_us &&
           c.min_us <= lo && lo < c.partial_us && c.partial_us < hi && hi <= c.max_us &&
           c.motion_ms >= 100 && c.motion_ms < c.motion_timeout_ms &&
           c.motion_timeout_ms < c.max_open_ms && c.max_open_ms <= 5000;
}

bool valid_command(Command command)
{
    return static_cast<unsigned>(command) <= static_cast<unsigned>(Command::ClearFault);
}

Result Mailbox::submit(const Action &action)
{
    if ((action.operation == Operation::Control && !valid_command(action.command)) ||
        static_cast<unsigned>(action.operation) > static_cast<unsigned>(Operation::Configure)) {
        return Result::Invalid;
    }
    if (action.lease) {
        if (action.lease != lease_ || (interrupted_ && !priority(action))) return Result::Rejected;
    } else if (lease_ && !priority(action)) {
        return Result::Busy;
    }
    if (priority(action)) {
        count_ = 0;
        if (has_urgent_ && priority(action) < priority(urgent_)) return Result::Busy;
        urgent_ = action;
        has_urgent_ = true;
        if (lease_ && !action.lease) interrupted_ = true;
        return Result::Ok;
    }
    if (has_urgent_) return Result::Busy;
    if (count_ == capacity) return Result::QueueFull;
    queue_[count_++] = action;
    return Result::Ok;
}

bool Mailbox::take(Action &action)
{
    if (has_urgent_) {
        action = urgent_;
        has_urgent_ = false;
        executing_ = true;
        return true;
    }
    if (!count_) return false;
    action = queue_[0];
    for (std::size_t i = 1; i < count_; ++i) {
        queue_[i - 1] = queue_[i];
    }
    --count_;
    executing_ = true;
    return true;
}

uint32_t Mailbox::acquire()
{
    if (lease_ || executing_ || count_ || has_urgent_) return 0;
    if (!++next_lease_) ++next_lease_;
    interrupted_ = false;
    return lease_ = next_lease_;
}

void Mailbox::release(uint32_t lease)
{
    if (!lease || lease != lease_) return;
    count_ = 0;
    // Preserve any safety request that has already been accepted.
    lease_ = 0;
}

bool Mailbox::interrupted(uint32_t lease) const
{
    return lease != lease_ || interrupted_;
}

Result Mailbox::submit_owned(uint32_t lease, Command command, uint32_t &ticket)
{
    ticket = 0;
    if (!lease || lease != lease_) return Result::Rejected;
    if (command != Command::MoveClosed && command != Command::MoveOpen &&
        command != Command::MovePartial && command != Command::StopPwm) return Result::Invalid;
    if (!++next_ticket_) ++next_ticket_;
    Action action;
    action.command = command;
    action.lease = lease;
    action.ticket = next_ticket_;
    const auto result = submit(action);
    if (result == Result::Ok) ticket = action.ticket;
    return result;
}

Gate::Gate(bool enabled, Pwm &pwm, ConfigStore &store) : pwm_(pwm), store_(store)
{
    state_.enabled = enabled;
}

void Gate::initialize(int64_t now)
{
    if (!state_.enabled || initialized_) return;
    initialized_ = true;
    state_.status = Status::Disarmed;
    GateConfig candidate;
    state_.configuration = store_.load(candidate);
    if (state_.configuration == ConfigStatus::Valid) {
        if (valid_config(candidate)) {
            config_ = candidate;
            state_.configured = true;
            state_.motion_ms = config_.motion_ms;
            state_.motion_timeout_ms = config_.motion_timeout_ms;
            state_.max_open_ms = config_.max_open_ms;
        } else {
            state_.configuration = ConfigStatus::Invalid;
        }
    }
    state_.last_update_ms = now;
}

void Gate::latch(Fault fault)
{
    if (state_.fault == Fault::None) state_.fault_trigger = fault;
    state_.fault = fault;
    state_.status = Status::Fault;
    state_.armed = state_.maintenance = false;
    phase_ = Phase::None;
    opened_ms_ = -1;
}

bool Gate::stop(bool forget_target)
{
    phase_ = Phase::None;
    opened_ms_ = -1;
    if (!pwm_.stop()) {
        pwm_ready_ = false;
        state_.pwm_output_known = false;
        state_.commanded_position = GatePosition::Unknown;
        state_.motion_estimated_complete = false;
        latch(Fault::PwmStop);
        return false;
    }

    state_.pwm_active = false;
    state_.pwm_output_known = true;
    if (forget_target) {
        state_.commanded_position = GatePosition::Unknown;
        state_.commanded_pulse_us = 0;
        state_.motion_estimated_complete = false;
    }
    if (state_.fault == Fault::None) {
        state_.status = state_.armed ? Status::Idle : Status::Disarmed;
    }
    return true;
}

bool Gate::prepare()
{
    if (pwm_ready_) return true;
    pwm_ready_ = pwm_.init();
    if (!pwm_ready_) {
        latch(Fault::PwmInit);
        stop(true);
    }
    return pwm_ready_;
}

bool Gate::emit(GatePosition target, uint16_t pulse, int64_t now)
{
    if (!pwm_.set_pulse(pulse)) return false;
    state_.commanded_position = target;
    state_.commanded_pulse_us = pulse;
    state_.command_time_ms = now;
    state_.motion_estimated_complete = false;
    state_.pwm_active = state_.pwm_output_known = true;
    return true;
}

void Gate::recover_close(Fault fault, int64_t now)
{
    latch(fault);
    if (pwm_ready_ && state_.configured && emit(GatePosition::Closed, config_.closed_us, now)) {
        phase_ = Phase::FaultClose;
    } else {
        latch(Fault::CloseFailed);
        stop(true);
    }
}

void Gate::tick(int64_t now)
{
    if (!initialized_) return;
    state_.last_update_ms = now;
    if (opened_ms_ >= 0 && now - opened_ms_ >= config_.max_open_ms) {
        recover_close(Fault::OpenTimeout, now);
        return;
    }
    if (phase_ == Phase::None) {
        if (state_.maintenance && now - maintenance_ms_ >= 10000) state_.maintenance = false;
        return;
    }
    const auto elapsed = now - state_.command_time_ms;
    if (phase_ == Phase::Test) {
        if (elapsed >= maintenance_pulse_ms) stop(true);
        return;
    }
    if (elapsed >= config_.motion_timeout_ms) {
        if (state_.commanded_position != GatePosition::Closed) {
            recover_close(Fault::MotionTimeout, now);
        } else {
            latch(Fault::CloseFailed);
            stop(true);
        }
        return;
    }
    if (elapsed < config_.motion_ms) return;
    state_.motion_estimated_complete = true;
    if (state_.commanded_position == GatePosition::Closed) {
        stop(false);
    } else {
        phase_ = Phase::None;
        state_.status = Status::Idle;
    }
}

Result Gate::move(GatePosition target, int64_t now)
{
    if (!state_.armed || !state_.configured || state_.fault != Fault::None) return Result::Rejected;
    if (state_.commanded_position == target && state_.pwm_active) return Result::Ok;
    if (target != GatePosition::Closed && phase_ != Phase::None) return Result::Busy;
    const auto pulse = target == GatePosition::Closed ? config_.closed_us :
                       target == GatePosition::Partial ? config_.partial_us : config_.open_us;
    if (!emit(target, pulse, now)) {
        if (target == GatePosition::Closed) {
            latch(Fault::CloseFailed);
            stop(true);
        } else {
            recover_close(Fault::PwmUpdate, now);
        }
        return Result::Hardware;
    }

    if (target == GatePosition::Closed) {
        opened_ms_ = -1;
    } else if (opened_ms_ < 0) {
        opened_ms_ = now;
    }
    state_.status = Status::Moving;
    phase_ = Phase::Normal;
    return Result::Ok;
}

Result Gate::control(Command command, int64_t now)
{
    switch (command) {
    case Command::Arm:
        if (state_.fault != Fault::None || !state_.configured || state_.maintenance ||
            phase_ == Phase::CloseAndDisarm || phase_ == Phase::Test) return Result::Rejected;
        if (state_.armed) return Result::Ok;
        if (!prepare()) return Result::Hardware;
        state_.armed = true;
        state_.status = Status::Idle;
        return Result::Ok;
    case Command::StopPwm:
        state_.armed = state_.maintenance = false;
        return stop(true) ? Result::Ok : Result::Hardware;
    case Command::Disarm:
        state_.armed = state_.maintenance = false;
        if (phase_ == Phase::FaultClose || phase_ == Phase::CloseAndDisarm) return Result::Ok;
        if (state_.pwm_active && state_.configured && phase_ != Phase::Test &&
            state_.commanded_position != GatePosition::Unknown) {
            if (state_.commanded_position != GatePosition::Closed) {
                if (!emit(GatePosition::Closed, config_.closed_us, now)) {
                    latch(Fault::CloseFailed);
                    stop(true);
                    return Result::Hardware;
                }
                opened_ms_ = -1;
            }
            phase_ = Phase::CloseAndDisarm;
            state_.status = Status::Moving;
            return Result::Ok;
        }
        return stop(true) ? Result::Ok : Result::Hardware;
    case Command::ClearFault:
        if (phase_ != Phase::None || state_.armed) return Result::Rejected;
        if (!stop(true)) return Result::Hardware;
        state_.fault = state_.fault_trigger = Fault::None;
        state_.status = Status::Disarmed;
        return Result::Ok;
    case Command::MoveClosed: return move(GatePosition::Closed, now);
    case Command::MovePartial: return move(GatePosition::Partial, now);
    case Command::MoveOpen: return move(GatePosition::Open, now);
    }
    return Result::Invalid;
}

Result Gate::maintenance(const Action &action, int64_t now)
{
    if (state_.status != Status::Disarmed || state_.pwm_active || !state_.pwm_output_known) {
        return Result::Rejected;
    }
    switch (action.operation) {
    case Operation::Configure:
        if (state_.maintenance) return Result::Rejected;
        if (!valid_config(action.config)) return Result::Invalid;
        if (!store_.save(action.config)) return Result::Storage;
        config_ = action.config;
        state_.configured = true;
        state_.configuration = ConfigStatus::Valid;
        state_.motion_ms = config_.motion_ms;
        state_.motion_timeout_ms = config_.motion_timeout_ms;
        state_.max_open_ms = config_.max_open_ms;
        return Result::Ok;
    case Operation::EnterMaintenance:
        state_.maintenance = true;
        maintenance_ms_ = now;
        return Result::Ok;
    case Operation::TestPulse:
        if (!state_.maintenance) return Result::Rejected;
        if (action.pulse_us < config_.min_us || action.pulse_us > config_.max_us) {
            return Result::Invalid;
        }
        state_.maintenance = false; // Explicit authorization is consumed by one burst.
        if (!prepare()) return Result::Hardware;
        if (!emit(GatePosition::Unknown, action.pulse_us, now)) {
            latch(Fault::PwmUpdate);
            stop(true);
            return Result::Hardware;
        }
        state_.status = Status::Moving;
        phase_ = Phase::Test;
        return Result::Ok;
    default: return Result::Invalid;
    }
}

Result Gate::execute(const Action &action, int64_t now)
{
    if (!state_.enabled) return Result::Disabled;
    if (!initialized_) return Result::Rejected;
    if (priority(action) < 3) tick(now);
    const auto result = action.operation == Operation::Control ? control(action.command, now)
                                                               : maintenance(action, now);
    state_.last_update_ms = now;
    state_.last_result = result;
    ++state_.processed_commands;
    state_.last_ticket = action.ticket;
    return result;
}
}
