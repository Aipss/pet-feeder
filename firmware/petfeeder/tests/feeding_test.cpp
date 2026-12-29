#include "controller.hpp"

#undef NDEBUG
#include <cassert>
#include <limits>

using namespace petfeeder;
using namespace petfeeder::feeding;

namespace {

constexpr int64_t utc = 1767225600; // 2026-01-01 UTC

struct Storage final : Store {
    Ledger value;
    LedgerStatus status = LedgerStatus::Missing;
    bool fail = false;
    unsigned writes = 0;
    LedgerStatus load(Ledger &result) override
    {
        result = value;
        return status;
    }
    bool save(const Ledger &next) override
    {
        ++writes;
        if (fail) return false;
        assert(valid_ledger(next));
        value = next;
        status = LedgerStatus::Valid;
        return true;
    }
};

struct Adapter final : Dispense {
    explicit Adapter(Storage &store) : store(store) {}
    Storage &store;
    dispense::Submission response = dispense::Submission::Queued;
    unsigned submits = 0;
    unsigned cancels = 0;
    uint32_t last_id = 0;
    bool cancel_before_submit = false;

    dispense::Submission submit(dispense::Request r, uint64_t feeding_id) override
    {
        assert(store.value.flags & Ledger::pending);
        assert(store.value.pending_id == feeding_id && store.value.dispense_id == r.request_id);
        if (cancel_before_submit) return dispense::Submission::NoMatch;
        ++submits;
        last_id = r.request_id;
        return response;
    }

    void cancel(uint32_t id) override { assert(id == last_id); ++cancels; }
    bool cancellation_requested(uint64_t) const override { return cancel_before_submit; }
};

struct Sim {
    explicit Sim(Config config = defaults)
        : adapter(store), controller(true, config, store, adapter)
    {
        i.time = {0, utc, true};
        for (auto *w : {&i.weight.bowl, &i.weight.hopper}) {
            w->raw_valid = w->calibrated = w->weight_valid = w->stable = true;
            w->calibration = system_state::CalibrationStatus::Calibrated;
        }
        i.weight.bowl.weight_g = 5;
        i.weight.hopper.weight_g = 200;
        i.gate.enabled = i.gate.configured = i.gate.armed = i.gate.motion_estimated_complete = true;
        i.gate.commanded_position = servo::GatePosition::Closed;
        i.gate.status = servo::Status::Idle;
        i.dispense.enabled = true;
        i.vision.vision.valid = true;
        i.vision.vision.state = Presence::Absent;
        samples();
        controller.start();
        controller.confirm_hardware(true);
    }

    void samples()
    {
        i.weight.bowl.sample_time_ms = i.weight.hopper.sample_time_ms = i.time.mono_ms;
        i.gate.last_update_ms = i.vision.captured_ms = i.time.mono_ms;
    }
    void advance(int64_t ms)
    {
        i.time.mono_ms += ms;
        i.time.utc_seconds = utc + i.time.mono_ms / 1000;
        samples();
    }
    void tick() { controller.tick(i); }
    void provision(uint32_t count = 0, uint32_t mass = 0)
    {
        assert(controller.commission(i, count, mass));
        tick();
    }
    void manual(uint64_t id, float g = 20, Source source = Source::LocalManual)
    {
        const Request r{id, source, g, i.time.mono_ms, 42};
        controller.tick(i, &r);
    }
    void exit()
    {
        i.vision.vision.valid = true;
        i.vision.vision.state = Presence::Absent;
        ++i.vision.vision.exit_epoch;
        tick();
    }
    void present()
    {
        i.vision.vision.valid = true;
        i.vision.vision.state = Presence::Present;
        tick();
    }
    void result(dispense::Outcome outcome, bool possible, bool valid, float bowl = 0, float hopper = 0)
    {
        advance(100);
        auto &d = i.dispense;
        d.request_id = adapter.last_id;
        d.updated_ms = i.time.mono_ms;
        d.phase = dispense::Phase::Finished;
        d.outcome = outcome;
        d.active = false;
        d.opening_possible = possible;
        d.final_measurement_valid = valid;
        d.estimated_closed = valid;
        d.bowl_delta_g = bowl;
        d.hopper_delta_g = hopper;
        tick();
    }
    const FeedingState &state() const { return controller.state(); }

    Storage store;
    Adapter adapter;
    Controller controller;
    Inputs i;
};

void test_vision()
{
    Sim s;
    s.provision();
    assert(!s.state().auto_enabled);
    s.present();
    assert(!s.adapter.submits);
    s.controller.set_auto(true);
    s.tick();
    assert(s.state().auto_block == Block::Visit);
    s.i.vision.vision.state = Presence::Absent; // Initial ABSENT, with no confirmed exit.
    s.tick();
    s.present();
    assert(!s.adapter.submits && s.state().visit_latched);

    s.exit();
    assert(!s.state().visit_latched && !s.adapter.submits);
    s.i.vision.vision.valid = false;
    s.i.vision.vision.state = Presence::Unknown;
    s.tick();
    assert(!s.adapter.submits && s.state().auto_block == Block::Vision);
    s.i.weight.bowl.weight_g = 5.1f;
    s.present();
    assert(s.state().auto_block == Block::BowlThreshold);
    s.i.weight.bowl.weight_g = 5.0f;
    s.tick();
    assert(s.adapter.submits == 1 && s.state().active && s.state().visit_latched);
    assert(s.state().source == Source::AutoVision && s.state().reserved_mg == 20000);
    s.result(dispense::Outcome::Success, true, true, 20, 20);
    s.advance(defaults.cooldown_ms);
    s.i.vision.vision.valid = false;
    s.i.vision.vision.state = Presence::Unknown;
    s.tick();
    s.i.vision.vision.valid = true;
    s.i.vision.vision.state = Presence::Absent; // Recovery ABSENT is not a new exit.
    s.tick();
    s.present();
    assert(s.adapter.submits == 1 && s.state().visit_latched);
    s.exit();
    s.present();
    assert(s.adapter.submits == 2);

    Controller reboot(true, defaults, s.store, s.adapter);
    reboot.start();
    reboot.confirm_hardware(true);
    reboot.set_auto(true);
    auto input = s.i;
    input.vision.vision.exit_epoch = 0; // S05 restarts its counter.
    reboot.tick(input);
    assert(reboot.state().visit_latched && s.adapter.submits == 2);

    // Check that an exit survives a later S05 frame but not a device restart.
    VisionStateTracker tracker;
    for (uint32_t frame = 1; frame <= 5; ++frame) {
        const auto time = int64_t{frame} * 100;
        assert(tracker.update({true, true, true}, frame, time, time).exit_epoch == 0);
    }
    for (uint32_t frame = 6; frame <= 11; ++frame) {
        const auto time = int64_t{frame} * 100;
        const auto result = tracker.update({true, false, false}, frame, time, time);
        assert(result.exit_epoch == (frame >= 10 ? 1u : 0u));
    }
    assert(tracker.tick(4000).exit_epoch == 1);
    assert(VisionStateTracker{}.tick(0).exit_epoch == 0);
}

void test_common_checks()
{
    auto config = defaults;
    config.one_feed_per_visit = false;
    assert(!valid_config(config));
    config = defaults;
    config.default_target_g = std::numeric_limits<float>::quiet_NaN();
    assert(!valid_config(config));

    for (int test = 0; test < 10; ++test) {
        Sim s;
        s.provision();
        auto expected = Block::Weight;
        switch (test) {
        case 0: s.i.weight.bowl.calibrated = false; break;
        case 1: s.i.weight.hopper.weight_valid = false; break;
        case 2: s.advance(750); s.i.weight.bowl.sample_time_ms = 0; break;
        case 3: s.i.weight.bowl.stable = false; break;
        case 4: s.i.weight.bowl.weight_g = -0.1f; break;
        case 5: s.i.weight.hopper.weight_g = 24; expected = Block::Stock; break;
        case 6: s.i.gate.armed = false; expected = Block::Servo; break;
        case 7: s.i.gate.fault = servo::Fault::PwmStop; expected = Block::Servo; break;
        case 8: s.i.gate.maintenance = true; expected = Block::Servo; break;
        case 9: s.i.dispense.recovery_required = true; expected = Block::Recovery; break;
        }
        s.controller.set_auto(true);
        s.exit();
        s.present();
        assert(s.adapter.submits == 0 && s.state().auto_block == expected);
        s.manual(99, 20, Source::RemoteManual);
        assert(s.state().last_rejection == expected && !s.adapter.submits);
    }

    Sim s;
    s.provision();
    s.i.vision.vision.valid = false;
    s.i.weight.bowl.weight_g = 80;
    s.manual(1);
    assert(s.state().active && s.state().source == Source::LocalManual && s.state().source_key == 42);
    s.manual(2, 20, Source::Scheduled);
    assert(s.state().last_rejection == Block::Busy && s.adapter.submits == 1);
    s.controller.tick(s.i, nullptr, true);
    s.controller.tick(s.i, nullptr, true);
    assert(s.adapter.cancels == 1);
    s.result(dispense::Outcome::Cancelled, false, false);
    assert(!s.state().active && !s.state().daily_count && !s.state().reserved_count);
    assert(!s.state().cooldown_remaining_ms);
    s.manual(1);
    assert(s.state().last_rejection == Block::Duplicate);
    s.adapter.response = dispense::Submission::Busy;
    s.manual(3, 20, Source::Scheduled);
    assert(s.state().last_outcome == dispense::Outcome::Rejected && !s.state().reserved_mg);
    assert(s.state().last_rejection == Block::Dispense);
    s.adapter.response = dispense::Submission::Queued;
    s.adapter.cancel_before_submit = true;
    s.manual(4, 20, Source::RemoteManual);
    assert(s.state().last_outcome == dispense::Outcome::Cancelled && s.adapter.submits == 2);
}

void test_accounting()
{
    Sim s;
    s.provision();
    s.i.dispense.phase = dispense::Phase::Finished;
    s.i.dispense.outcome = dispense::Outcome::Success;
    s.i.dispense.request_id = 1;
    s.i.dispense.updated_ms = 0;
    s.manual(1);
    s.tick();
    assert(s.state().active && s.state().reserved_count == 1);
    s.advance(100);
    s.i.dispense.request_id = 99;
    s.i.dispense.updated_ms = s.i.time.mono_ms;
    s.tick();
    assert(s.state().active && s.state().daily_mg == 0);
    s.result(dispense::Outcome::Success, true, true, 18, 21);
    assert(s.state().daily_count == 1 && s.state().daily_mg == 21000);
    assert(s.state().cooldown_remaining_ms == defaults.cooldown_ms);
    s.advance(defaults.cooldown_ms - 1);
    s.manual(2, 39, Source::RemoteManual);
    assert(s.state().last_rejection == Block::Cooldown);
    s.advance(1);
    s.manual(2, 40, Source::Scheduled);
    assert(s.state().last_rejection == Block::MassLimit);
    s.manual(2, 39, Source::Scheduled);  // Exactly equals remaining allowance.
    assert(s.state().active && s.state().remaining_mg == 0);
    s.result(dispense::Outcome::Incomplete, true, true, 12, 16);
    assert(s.state().daily_count == 2 && s.state().daily_mg == 60000);
    s.advance(defaults.cooldown_ms);
    s.manual(4, 5, Source::RemoteManual);
    assert(s.state().last_rejection == Block::MassLimit);

    Sim count;
    count.provision(3, 0);
    count.advance(defaults.cooldown_ms);
    count.manual(1, 5);
    assert(count.state().last_rejection == Block::CountLimit);

    Sim excess;
    excess.provision();
    excess.manual(1);
    excess.result(dispense::Outcome::Excess, true, true, 23, 24);
    assert(excess.state().daily_count == 1 && excess.state().daily_mg == 24000 && excess.state().fault_locked);
    assert(excess.controller.recover(excess.i, 0));
    excess.tick();
    assert(excess.state().daily_count == 1 && excess.state().daily_mg == 24000);
    assert(excess.state().cooldown_remaining_ms > 0 && !excess.state().fault_locked);

    Sim unknown;
    unknown.provision();
    unknown.manual(1);
    unknown.i.dispense.reason = dispense::Reason::CloseFailed;
    unknown.result(dispense::Outcome::Fault, true, false, 0, 0);
    assert(unknown.state().uncertain && unknown.state().reserved_mg == 20000);
    unknown.manual(2);
    assert(unknown.state().last_rejection == Block::Uncertain);
    assert(!unknown.controller.recover(unknown.i, 19999));
    unknown.i.dispense.recovery_required = true;
    assert(!unknown.controller.recover(unknown.i, 25000));
    unknown.i.dispense.recovery_required = false;
    assert(unknown.controller.recover(unknown.i, 25000));
    unknown.tick();
    assert(unknown.state().daily_count == 1 && unknown.state().daily_mg == 25000);
    assert(!unknown.state().uncertain && unknown.state().cooldown_remaining_ms == defaults.cooldown_ms);
}

void test_time_and_restart()
{
    Sim s;
    s.i.time.trusted = false;
    s.tick();
    assert(!s.controller.commission(s.i, 0, 0));
    assert(s.state().ledger == LedgerStatus::Missing);
    s.i.time.trusted = true;
    s.provision();
    s.manual(1);
    const auto held = s.store.value;
    Controller reboot(true, defaults, s.store, s.adapter);
    reboot.start();
    reboot.confirm_hardware(true);
    auto input = s.i;
    input.time.mono_ms = 0;
    input.time.trusted = false;
    reboot.tick(input);
    assert(reboot.state().uncertain && reboot.state().reserved_mg == held.reserved_mg);
    assert(s.adapter.submits == 1 && !reboot.state().time_trusted);
    input.time.trusted = true;
    input.time.utc_seconds += 86400;
    reboot.tick(input);
    assert(reboot.state().utc_day == held.day && reboot.state().fault_locked);
    assert(reboot.recover(input, 25000));
    reboot.tick(input);
    assert(reboot.state().utc_day == held.day + 1 && reboot.state().daily_mg == 25000);

    Sim day;
    day.provision();
    day.manual(1);
    day.result(dispense::Outcome::Success, true, true, 20, 20);
    day.i.time.trusted = false;
    day.advance(86400000);
    day.tick();
    assert(day.state().daily_count == 1 && day.state().block == Block::TimeUnknown);
    day.i.time.trusted = true;
    day.tick();
    const auto new_day = day.state().utc_day;
    assert(day.state().daily_count == 0);
    day.manual(2);
    day.result(dispense::Outcome::Success, true, true, 7, 7);
    const auto writes = day.store.writes;
    day.i.time.utc_seconds -= 86400;
    day.tick();
    assert(day.state().block == Block::TimeRollback && day.state().utc_day == new_day);
    assert(day.state().daily_count == 1 && day.store.writes == writes);
    day.i.time.utc_seconds += 86400;
    day.tick();
    assert(day.state().daily_count == 1 && day.store.writes == writes);

    Controller cooldown_boot(true, defaults, day.store, day.adapter);
    cooldown_boot.start();
    cooldown_boot.confirm_hardware(true);
    cooldown_boot.tick(day.i);
    assert(cooldown_boot.state().block == Block::Cooldown);

    Sim crossing;
    crossing.advance(86399900);
    crossing.provision();
    crossing.manual(1);
    const auto prior_day = crossing.state().utc_day;
    crossing.result(dispense::Outcome::Success, true, true, 20, 20);
    assert(crossing.state().utc_day == prior_day + 1 && crossing.state().daily_mg == 20000);
}

void test_storage_and_timeout()
{
    Sim s;
    s.provision();
    s.store.fail = true;
    s.manual(1);
    assert(s.state().fault_locked && !s.adapter.submits && s.state().block == Block::Storage);

    Sim settlement;
    settlement.provision();
    settlement.manual(1);
    settlement.store.fail = true;
    settlement.result(dispense::Outcome::Success, true, true, 20, 20);
    assert(settlement.state().fault_locked && settlement.state().reserved_mg == 20000);
    assert(settlement.store.value.flags & Ledger::pending);

    Sim unavailable;
    unavailable.store.status = LedgerStatus::IoError;
    Controller fail(true, defaults, unavailable.store, unavailable.adapter);
    fail.start();
    fail.tick(unavailable.i);
    assert(fail.state().block == Block::Storage && !fail.commission(unavailable.i, 0, 0));
    unavailable.store.status = LedgerStatus::Valid;
    unavailable.store.value = {};
    Controller corrupt(true, defaults, unavailable.store, unavailable.adapter);
    corrupt.start();
    corrupt.tick(unavailable.i);
    assert(corrupt.state().block == Block::LedgerInvalid && !corrupt.commission(unavailable.i, 0, 0));

    Sim timeout;
    timeout.provision();
    timeout.manual(1);
    timeout.advance(20000);
    timeout.tick();
    assert(timeout.adapter.cancels == 1 && timeout.state().active);
    timeout.advance(3000);
    timeout.tick();
    assert(!timeout.state().active && timeout.state().uncertain && timeout.state().reserved_mg == 20000);
    assert(timeout.adapter.submits == 1);
    assert(!timeout.controller.recover(timeout.i, 25000)); // no matching S11 terminal evidence
    timeout.result(dispense::Outcome::Cancelled, true, false);
    assert(timeout.controller.recover(timeout.i, 25000));

    Sim withdraw;
    withdraw.provision();
    withdraw.manual(1);
    withdraw.controller.confirm_hardware(false);
    withdraw.tick();
    assert(withdraw.adapter.cancels == 1 && withdraw.state().active);

    Sim audit;
    audit.provision();
    audit.manual(1);
    audit.i.time.trusted = false;
    audit.result(dispense::Outcome::Success, true, true, 19, 19);
    assert(audit.store.value.flags & Ledger::unknown_cooldown);
    Controller unknown_boot(true, defaults, audit.store, audit.adapter);
    unknown_boot.start();
    unknown_boot.confirm_hardware(true);
    audit.i.time.trusted = true;
    audit.i.time.utc_seconds += 86400;
    unknown_boot.tick(audit.i);
    assert(unknown_boot.state().block == Block::Cooldown);
    assert(unknown_boot.state().cooldown_remaining_ms == defaults.cooldown_ms);

    Controller disabled(false, defaults, timeout.store, timeout.adapter);
    disabled.start();
    disabled.tick(timeout.i);
    assert(!disabled.state().enabled && disabled.state().phase == Phase::Disabled);
}
}

int main()
{
    test_vision();
    test_common_checks();
    test_accounting();
    test_time_and_restart();
    test_storage_and_timeout();
}
