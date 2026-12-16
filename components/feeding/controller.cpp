#include "controller.hpp"

#include <algorithm>
#include <cmath>

namespace petfeeder::feeding {
namespace {
constexpr int64_t first_utc = 1704067200; // 2024-01-01
constexpr int64_t last_utc = 4102444800;  // 2100-01-01
constexpr int64_t seconds_per_day = 86400;
constexpr uint64_t automatic_id_bit = uint64_t{1} << 63;
constexpr uint32_t max_audited_mg = 200000000;
constexpr int64_t request_age_ms = 30000;
constexpr int64_t result_timeout_ms = 20000;
constexpr int64_t cancel_grace_ms = 3000;

uint32_t day_of(int64_t utc)
{
    return static_cast<uint32_t>(utc / seconds_per_day);
}

bool valid_utc(int64_t utc)
{
    return utc >= first_utc && utc < last_utc;
}

bool within(float v, float low, float high)
{
    return std::isfinite(v) && low <= v && v <= high;
}

uint32_t mg(float grams)
{
    return static_cast<uint32_t>(std::ceil(static_cast<double>(grams) * 1000));
}

bool valid_target(float grams)
{
    return within(grams, dispense::minimum_target_g, dispense::maximum_target_g);
}

bool fresh(int64_t now, int64_t sample, int64_t max_age)
{
    return sample >= 0 && now >= sample && now - sample < max_age;
}

bool weight_ok(const system_state::WeightChannelState &w, int64_t now)
{
    return w.raw_valid && w.calibrated && w.weight_valid && w.stable &&
           w.calibration == system_state::CalibrationStatus::Calibrated &&
           within(w.weight_g, 0, 100000) && fresh(now, w.sample_time_ms, system_state::weight_stale_ms);
}

bool gate_ready(const Inputs &i)
{
    const auto &g = i.gate;
    return g.enabled && g.configured && g.armed && !g.maintenance && !g.pwm_active &&
           g.pwm_output_known && g.motion_estimated_complete && g.status == servo::Status::Idle &&
           g.commanded_position == servo::GatePosition::Closed && g.fault == servo::Fault::None &&
           fresh(i.time.mono_ms, g.last_update_ms, 250);
}
}

bool valid_config(const Config &c)
{
    return valid_target(c.default_target_g) && within(c.bowl_low_threshold_g, 0, 10000) &&
           c.cooldown_ms >= 100 && c.cooldown_ms <= 86400000 &&
           c.max_daily_count > 0 && c.max_daily_count <= 100 &&
           c.max_daily_mg >= mg(c.default_target_g) && c.max_daily_mg <= 1000000 &&
           c.control_period_ms >= 20 && c.control_period_ms <= 1000 && c.one_feed_per_visit;
}

bool valid_external_request(const Request &r, int64_t now)
{
    return r.id && !(r.id & automatic_id_bit) && r.source >= Source::LocalManual &&
           r.source <= Source::Scheduled && valid_target(r.target_g) &&
           fresh(now, r.created_ms, request_age_ms);
}

bool valid_ledger(const Ledger &l)
{
    if (l.version != Ledger::format || l.reserved_zero || !valid_utc(l.time_floor) ||
        l.day < day_of(first_utc) || l.day > day_of(l.time_floor) ||
        l.next_recent >= l.recent.size() || (l.flags & ~15u) ||
        (l.last_feed_utc && (!valid_utc(l.last_feed_utc) || l.last_feed_utc > l.time_floor)) ||
        l.used_mg > (uint64_t{1} << 45) || l.count > 1000000 ||
        ((l.flags & Ledger::uncertain) && !(l.flags & Ledger::pending))) return false;
    if (!(l.flags & Ledger::pending)) return !l.pending_id && !l.reserved_mg;
    return l.pending_id && l.dispense_id &&
           l.reserved_mg >= mg(dispense::minimum_target_g) &&
           l.reserved_mg <= mg(dispense::maximum_target_g) &&
           std::find(l.recent.begin(), l.recent.end(), l.pending_id) != l.recent.end();
}

Controller::Controller(bool enabled, Config config, Store &store, Dispense &dispense)
    : config_(config), store_(store), dispense_(dispense)
{
    state_.enabled = enabled;
    state_.auto_enabled = enabled && config.auto_enabled;
}

void Controller::start()
{
    if (!state_.enabled || started_) return;
    started_ = true;
    state_.phase = Phase::Idle;
    state_.ledger = store_.load(ledger_);
    if (state_.ledger == LedgerStatus::Valid && !valid_ledger(ledger_)) {
        state_.ledger = LedgerStatus::Invalid;
    }
    if (state_.ledger == LedgerStatus::Valid) high_utc_ = ledger_.time_floor;
    else ledger_ = {};
}

void Controller::confirm_hardware(bool confirmed)
{
    state_.hardware_confirmed = state_.enabled && confirmed;
    if (!confirmed) state_.auto_enabled = false;
}

void Controller::set_auto(bool enabled)
{
    state_.auto_enabled = state_.enabled && state_.hardware_confirmed && enabled;
}

bool Controller::contains(uint64_t id) const
{
    return id && std::find(ledger_.recent.begin(), ledger_.recent.end(), id) != ledger_.recent.end();
}

bool Controller::observe_time(const Time &time)
{
    state_.time_trusted = false;
    if (time.mono_ms < 0 || time.mono_ms < last_mono_) {
        time_rollback_ = true;
        return false;
    }
    last_mono_ = time.mono_ms;
    if (!time.trusted || !valid_utc(time.utc_seconds)) return false;
    time_rollback_ = time.utc_seconds < high_utc_;
    if (time_rollback_) return false;
    high_utc_ = time.utc_seconds;
    state_.time_trusted = true;
    if (cooldown_until_ < 0 && state_.ledger == LedgerStatus::Valid) {
        const int64_t age_ms = ledger_.last_feed_utc ? std::max<int64_t>(0, time.utc_seconds - ledger_.last_feed_utc - 1) * 1000
                                                     : config_.cooldown_ms;
        const int64_t remaining = ledger_.flags & Ledger::unknown_cooldown ? config_.cooldown_ms :
                                   std::max<int64_t>(0, int64_t{config_.cooldown_ms} - age_ms);
        cooldown_until_ = time.mono_ms + remaining;
    }
    return true;
}

void Controller::visit(const Inputs &inputs)
{
    const auto &v = inputs.vision.vision;
    const bool valid = v.valid && fresh(inputs.time.mono_ms, inputs.vision.captured_ms, 2000);
    state_.visit_present = valid && v.state == Presence::Present;
    if (v.exit_epoch != exit_epoch_) {
        exit_epoch_ = v.exit_epoch;
        if (!exit_epoch_) state_.visit_latched = true;
        else if (valid && v.state == Presence::Absent) state_.visit_latched = false;
    }
}

Block Controller::common(const Inputs &i, float target) const
{
    if (!state_.enabled || !started_) return Block::Disabled;
    if (!valid_config(config_)) return Block::Configuration;
    if (storage_fault_ || state_.ledger == LedgerStatus::IoError) return Block::Storage;
    if (state_.ledger == LedgerStatus::Invalid) return Block::LedgerInvalid;
    if (state_.ledger == LedgerStatus::Missing) return Block::LedgerMissing;
    if (!state_.time_trusted) return time_rollback_ ? Block::TimeRollback : Block::TimeUnknown;
    if (state_.active || i.dispense.active) return Block::Busy;
    if (ledger_.flags & Ledger::uncertain) return Block::Uncertain;
    if ((ledger_.flags & (Ledger::pending | Ledger::fault)) || i.dispense.recovery_required) {
        return Block::Recovery;
    }
    if (!state_.hardware_confirmed) return Block::Hardware;
    if (!valid_target(target)) return Block::Invalid;
    if (i.time.mono_ms < cooldown_until_) return Block::Cooldown;
    if (ledger_.count >= config_.max_daily_count) return Block::CountLimit;
    if (ledger_.used_mg + mg(target) > config_.max_daily_mg) return Block::MassLimit;
    if (!weight_ok(i.weight.bowl, i.time.mono_ms) || !weight_ok(i.weight.hopper, i.time.mono_ms) ||
        std::abs(i.weight.bowl.sample_time_ms - i.weight.hopper.sample_time_ms) > 250) return Block::Weight;
    if (i.weight.hopper.weight_g < target + dispense::default_stock_reserve_g) return Block::Stock;
    if (!gate_ready(i)) return Block::Servo;
    return i.dispense.enabled ? Block::None : Block::Dispense;
}

Block Controller::automatic(const Inputs &i) const
{
    if (!state_.auto_enabled) return Block::Disabled;
    const auto base = common(i, config_.default_target_g);
    if (base != Block::None) return base;
    if (!state_.visit_present) return Block::Vision;
    if (state_.visit_latched) return Block::Visit;
    return i.weight.bowl.weight_g <= config_.bowl_low_threshold_g ? Block::None : Block::BowlThreshold;
}

bool Controller::save(Ledger next, const Time &time)
{
    if (state_.time_trusted) next.time_floor = time.utc_seconds;
    if (!valid_ledger(next) || !store_.save(next)) {
        storage_fault_ = true;
        return false;
    }
    ledger_ = next;
    state_.ledger = LedgerStatus::Valid;
    return true;
}

bool Controller::commission(const Inputs &i, uint32_t count, uint32_t used_mg)
{
    if (!started_ || state_.ledger != LedgerStatus::Missing || storage_fault_ ||
        !valid_config(config_) || i.dispense.active || count > 1000000 ||
        used_mg > max_audited_mg || !observe_time(i.time)) return false;
    Ledger next;
    next.day = day_of(i.time.utc_seconds);
    next.count = count;
    next.used_mg = used_mg;
    if (count || used_mg) {
        next.flags = Ledger::unknown_cooldown;
    }
    return save(next, i.time);
}

void Controller::cooldown(Ledger &next, const Time &time)
{
    cooldown_until_ = std::max(last_mono_, time.mono_ms) + config_.cooldown_ms;
    if (state_.time_trusted) {
        next.last_feed_utc = time.utc_seconds;
        next.flags &= ~Ledger::unknown_cooldown;
    } else {
        next.flags |= Ledger::unknown_cooldown;
    }
}

void Controller::charge(Ledger &next, const Time &time, uint32_t amount_mg)
{
    if (state_.time_trusted && day_of(time.utc_seconds) > next.day) {
        // An in-flight feeding can span UTC midnight. Charge the full amount
        // to the completion day instead of releasing fresh quota at settlement.
        next.day = day_of(time.utc_seconds);
        next.count = 0;
        next.used_mg = 0;
    }
    ++next.count;
    next.used_mg += amount_mg;
}

bool Controller::recover(const Inputs &i, uint32_t audited_upper_mg)
{
    if (!started_ || state_.ledger != LedgerStatus::Valid || storage_fault_ || state_.active ||
        !observe_time(i.time) || i.dispense.active || i.dispense.recovery_required ||
        !gate_ready(i) || !(ledger_.flags & (Ledger::pending | Ledger::fault))) return false;
    if (terminal_missing_ && (i.dispense.request_id != ledger_.dispense_id ||
                             i.dispense.phase != dispense::Phase::Finished ||
                             i.dispense.updated_ms <= snapshot_floor_ ||
                             i.dispense.updated_ms < submitted_ms_ ||
                             i.dispense.outcome == dispense::Outcome::None)) return false;
    auto next = ledger_;
    if (next.flags & Ledger::pending) {
        if (audited_upper_mg < next.reserved_mg || audited_upper_mg > max_audited_mg) return false;
        charge(next, i.time, audited_upper_mg);
        cooldown(next, i.time);
        next.reserved_mg = 0;
        next.pending_id = 0;
    } else if (audited_upper_mg) {
        return false;
    }
    next.flags &= ~(Ledger::pending | Ledger::uncertain | Ledger::fault);
    if (!save(next, i.time)) return false;
    terminal_missing_ = false;
    return true;
}

void Controller::begin(Request request, const Inputs &i)
{
    if (ledger_.dispense_id == UINT32_MAX) {
        storage_fault_ = true;
        state_.last_rejection = Block::Storage;
        return;
    }
    auto next = ledger_;
    ++next.dispense_id;
    next.pending_id = request.id;
    next.reserved_mg = mg(request.target_g);
    next.flags |= Ledger::pending;
    next.recent[next.next_recent] = request.id;
    next.next_recent = (next.next_recent + 1) % next.recent.size();

    state_.request_id = state_.decision_request_id = request.id;
    state_.source = request.source;
    state_.source_key = request.source_key;
    state_.target_g = request.target_g;
    state_.dispense_id = next.dispense_id;
    state_.last_outcome = dispense::Outcome::None;
    state_.dispense_reason = dispense::Reason::None;
    state_.last_rejection = Block::None;
    state_.phase = Phase::Reserving;
    if (!save(next, i.time)) {
        state_.last_rejection = Block::Storage;
        return;
    }
    if (request.source == Source::AutoVision) state_.visit_latched = true;
    state_.active = true;
    submitted_ms_ = i.time.mono_ms;
    snapshot_floor_ = i.dispense.updated_ms;
    cancel_ms_ = -1;
    if (dispense_.submit({next.dispense_id, request.target_g}, request.id) ==
        dispense::Submission::Queued) {
        state_.phase = Phase::Dispensing;
        return;
    }
    const bool cancelled = dispense_.cancellation_requested(request.id);
    dispense::DispenseState rejected;
    rejected.outcome = cancelled ? dispense::Outcome::Cancelled : dispense::Outcome::Rejected;
    state_.last_rejection = cancelled ? Block::Cancelled : Block::Dispense;
    settle(i, &rejected);
}

void Controller::monitor(const Inputs &i, bool cancel)
{
    const auto &result = i.dispense;
    if (result.request_id == ledger_.dispense_id && result.updated_ms >= submitted_ms_ &&
        result.updated_ms > snapshot_floor_ && result.phase == dispense::Phase::Finished &&
        !result.active && result.outcome != dispense::Outcome::None) {
        return settle(i, &result);
    }
    const auto now = std::max(i.time.mono_ms, last_mono_);
    if (cancel_ms_ < 0 && (cancel || !state_.hardware_confirmed ||
                          now - submitted_ms_ >= result_timeout_ms)) {
        dispense_.cancel(ledger_.dispense_id);
        cancel_ms_ = now;
    }
    if (cancel_ms_ >= 0 && now - cancel_ms_ >= cancel_grace_ms) settle(i, nullptr);
}

void Controller::settle(const Inputs &i, const dispense::DispenseState *result)
{
    state_.phase = Phase::Accounting;
    terminal_missing_ = result == nullptr;
    state_.last_outcome = result ? result->outcome : dispense::Outcome::Fault;
    state_.dispense_reason = result ? result->reason : dispense::Reason::TransactionTimeout;
    auto next = ledger_;
    if (result && !result->opening_possible) {
        if (result->recovery_required || result->outcome == dispense::Outcome::Fault) {
            next.flags |= Ledger::fault;
        }
    } else {
        cooldown(next, i.time);
        const bool known = result && result->final_measurement_valid && result->estimated_closed &&
                           within(result->bowl_delta_g, 0, 100000) &&
                           within(result->hopper_delta_g, 0, 100000);
        if (!known) {
            next.flags |= Ledger::uncertain | Ledger::fault;
            save(next, i.time);
            state_.active = false;
            return;
        }
        charge(next, i.time, std::max({next.reserved_mg, mg(result->bowl_delta_g),
                                      mg(result->hopper_delta_g)}));
        if (result->recovery_required || result->outcome == dispense::Outcome::Excess ||
            result->outcome == dispense::Outcome::Fault || next.used_mg > config_.max_daily_mg) {
            next.flags |= Ledger::fault;
        }
    }
    next.reserved_mg = 0;
    next.pending_id = 0;
    next.flags &= ~Ledger::pending;
    save(next, i.time);
    state_.active = false;
}

void Controller::refresh(const Inputs &i)
{
    state_.updated_ms = i.time.mono_ms;
    state_.utc_day = ledger_.day;
    state_.clock_day = state_.time_trusted ? day_of(i.time.utc_seconds) : 0;
    state_.time_rollback = time_rollback_;
    state_.daily_count = ledger_.count;
    state_.daily_mg = ledger_.used_mg;
    state_.reserved_count = (ledger_.flags & Ledger::pending) ? 1 : 0;
    state_.reserved_mg = ledger_.reserved_mg;
    const auto counted = ledger_.count + state_.reserved_count;
    const auto used = ledger_.used_mg + state_.reserved_mg;
    const bool trusted_ledger = state_.ledger == LedgerStatus::Valid && !storage_fault_;
    state_.ledger_trusted = trusted_ledger;
    state_.remaining_count = trusted_ledger && counted < config_.max_daily_count ?
                             config_.max_daily_count - counted : 0;
    state_.remaining_mg = trusted_ledger && used < config_.max_daily_mg ? config_.max_daily_mg - used : 0;
    state_.cooldown_remaining_ms = static_cast<uint32_t>(
        std::max<int64_t>(0, cooldown_until_ - std::max(i.time.mono_ms, last_mono_)));
    state_.uncertain = !state_.active && (ledger_.flags & Ledger::pending);
    state_.fault_locked = !trusted_ledger || state_.uncertain || (ledger_.flags & Ledger::fault) ||
                          i.dispense.recovery_required;
    state_.block = common(i, dispense::minimum_target_g);
    state_.auto_block = automatic(i);
    state_.manual_allowed = state_.block == Block::None;
    state_.auto_allowed = state_.auto_block == Block::None;
    if (!state_.active) {
        state_.phase = state_.fault_locked ? Phase::Recovery :
                       state_.cooldown_remaining_ms ? Phase::Cooldown : Phase::Idle;
    }
}

void Controller::tick(const Inputs &i, const Request *request, bool cancel)
{
    if (!started_) return;
    observe_time(i.time);
    visit(i);
    if (state_.active) {
        if (request) state_.last_rejection = Block::Busy;
        monitor(i, cancel);
    } else {
        if (state_.time_trusted && state_.ledger == LedgerStatus::Valid && !storage_fault_ &&
            !(ledger_.flags & (Ledger::pending | Ledger::fault)) && day_of(i.time.utc_seconds) > ledger_.day) {
            auto next = ledger_;
            next.day = day_of(i.time.utc_seconds);
            next.count = 0;
            next.used_mg = 0;
            save(next, i.time);
        }
        if (request) {
            state_.decision_request_id = request->id;
            if (cancel) state_.last_rejection = Block::Cancelled;
            else if (!valid_external_request(*request, i.time.mono_ms)) state_.last_rejection = Block::Invalid;
            else if (contains(request->id)) state_.last_rejection = Block::Duplicate;
            else {
                state_.last_rejection = common(i, request->target_g);
                if (state_.last_rejection == Block::None) begin(*request, i);
            }
        } else if (automatic(i) == Block::None) {
            begin({automatic_id_bit | (uint64_t{ledger_.dispense_id} + 1), Source::AutoVision,
                   config_.default_target_g, i.time.mono_ms}, i);
        }
    }
    refresh(i);
}
}
