#include "controller.hpp"
#include "gate.hpp"

#undef NDEBUG
#include <cassert>
#include <cmath>
#include <vector>

using namespace petfeeder;
using namespace petfeeder::dispense;
using servo::Command;

namespace {

struct Pwm final : servo::Pwm {
    bool active = false;
    bool reject_close = false;
    uint16_t pulse = 0;
    bool init() override { return true; }
    bool set_pulse(uint16_t value) override
    {
        if (reject_close && value == 1100) return false;
        active = true;
        pulse = value;
        return true;
    }
    bool stop() override { active = false; return true; }
};

struct Store final : servo::ConfigStore {
    uint16_t max_open = 3000;
    servo::ConfigStatus load(servo::GateConfig &c) override
    {
        c.valid = 1;
        c.closed_us = 1100;
        c.partial_us = 1500;
        c.open_us = 1800;
        c.motion_ms = 150;
        c.motion_timeout_ms = 350;
        c.max_open_ms = max_open;
        return servo::ConfigStatus::Valid;
    }
    bool save(const servo::GateConfig &) override { return true; }
};

struct Simulation final : Actuator {
    explicit Simulation(Config config = defaults, uint16_t max_open = 3000)
        : gate(true, pwm, store), controller(true, config, *this), period(config.control_period_ms)
    {
        store.max_open = max_open;
        gate.initialize(0);
        manual(Command::Arm, 1);
        manual(Command::MoveClosed, 2);
        gate.tick(152);
        now = 200;
        for (auto *channel : {&weights.bowl, &weights.hopper}) {
            channel->raw_valid = channel->calibrated = channel->weight_valid = channel->stable = true;
            channel->calibration = system_state::CalibrationStatus::Calibrated;
            channel->calibration_revision = 1;
        }
        refresh();
        lease = mailbox.acquire();
        assert(lease);
    }

    void manual(Command cmd, int64_t time)
    {
        servo::Action command;
        command.command = cmd;
        assert(gate.execute(command, time) == servo::Result::Ok);
    }

    servo::Result command(Command cmd, uint32_t &ticket) override
    {
        issued.push_back(cmd);
        if (reject_open && (cmd == Command::MoveOpen || cmd == Command::MovePartial)) {
            ticket = 0;
            return servo::Result::Rejected;
        }
        return mailbox.submit_owned(lease, cmd, ticket);
    }

    void refresh()
    {
        weights.bowl.weight_g = bowl;
        weights.hopper.weight_g = hopper;
        if (!freeze_bowl) weights.bowl.sample_time_ms = now;
        if (!freeze_hopper) weights.hopper.sample_time_ms = now - skew;
    }

    void begin(float target = 20, bool owns = true, bool cancelled = false)
    {
        gate.tick(now);
        controller.start({1, target}, now, weights, gate.state(), owns, cancelled);
    }

    void step()
    {
        now += period;
        const float rate = pwm.active && flow ? (pwm.pulse == 1800 ? coarse :
                            pwm.pulse == 1500 ? fine : 0) : 0;
        const float mass = rate * period / 1000.0f;
        hopper -= mass;
        bowl += in_flight * delivery;
        in_flight = mass;
        refresh();
        servo::Action action;
        if (now >= delay_until && mailbox.take(action)) {
            gate.execute(action, now);
            mailbox.complete();
        } else {
            gate.tick(now);
        }
        controller.tick(now, weights, gate.state(), cancel, mailbox.interrupted(lease));
        const auto &state = controller.state();
        phases[static_cast<unsigned>(state.phase)] = true;
        assert(!state.physical_position_verified);
    }

    const DispenseState &finish()
    {
        for (int i = 0; i < 1000 && controller.state().active; ++i) step();
        assert(!controller.state().active);
        return controller.state();
    }

    bool saw(Phase phase) const { return phases[static_cast<unsigned>(phase)]; }

    Pwm pwm;
    Store store;
    servo::Gate gate;
    servo::Mailbox mailbox;
    Controller controller;
    system_state::WeightState weights;
    uint32_t period;
    uint32_t lease = 0;
    int64_t now = 0;
    int64_t delay_until = 0;
    int64_t skew = 0;
    bool cancel = false;
    bool reject_open = false;
    bool freeze_bowl = false;
    bool freeze_hopper = false;
    bool flow = true;
    float bowl = 50;
    float hopper = 200;
    float delivery = 1;
    float in_flight = 0;
    float coarse = 12;
    float fine = 6;
    bool phases[static_cast<unsigned>(Phase::Finished) + 1]{};
    std::vector<Command> issued;
};

void prechecks()
{
    assert(valid_config(defaults));
    auto bad = defaults;
    bad.control_period_ms = 0;
    assert(!valid_config(bad));
    bad = defaults;
    bad.tolerance_g = INFINITY;
    assert(!valid_config(bad));
    bad = defaults;
    bad.early_close_g = -1;
    assert(!valid_config(bad));

    Inbox inbox;
    Request value;
    assert(inbox.submit({1, 20}) == Submission::Queued);
    assert(inbox.submit({1, 20}) == Submission::Duplicate);
    assert(inbox.submit({2, 20}) == Submission::Busy);
    assert(inbox.cancel(2) == Submission::NoMatch);
    assert(inbox.cancel(1) == Submission::Queued && inbox.cancelled());
    assert(inbox.take(value) && value.request_id == 1 && !inbox.take(value));
    inbox.finish();
    assert(inbox.submit({1, 20}) == Submission::Duplicate);
    assert(inbox.submit({2, 20}) == Submission::Queued);

    for (float target : {0.0f, -1.0f, 51.0f, INFINITY, NAN}) {
        Simulation sim;
        sim.begin(target);
        assert(sim.finish().reason == Reason::Target && sim.issued.empty());
    }
    Simulation sim;
    Controller disabled(false, defaults, sim);
    disabled.start({1, 20}, sim.now, sim.weights, sim.gate.state(), true);
    assert(!disabled.state().enabled && disabled.state().phase == Phase::Idle && sim.issued.empty());
    sim.begin(20, false);
    assert(sim.finish().reason == Reason::Ownership && sim.issued.empty());

    for (int test = 0; test < 9; ++test) {
        Simulation check;
        check.gate.tick(check.now);
        auto gate = check.gate.state();
        auto expected = Reason::WeightInvalid;
        switch (test) {
        case 0: check.weights.bowl.calibrated = false; break;
        case 1: check.weights.bowl.sample_time_ms = -1; break;
        case 2: check.weights.hopper.sample_time_ms -= 400; break;
        case 3: check.weights.hopper.stable = false; expected = Reason::WeightUnstable; break;
        case 4: check.weights.hopper.weight_g = 21; expected = Reason::Stock; break;
        case 5: gate.armed = false; expected = Reason::ServoUnavailable; break;
        case 6: gate.configured = false; expected = Reason::ServoUnavailable; break;
        case 7: gate.fault = servo::Fault::PwmInit; expected = Reason::ServoUnavailable; break;
        case 8: gate.motion_estimated_complete = false; expected = Reason::ServoUnavailable; break;
        }
        check.controller.start({1, 20}, check.now, check.weights, gate, true);
        assert(check.finish().reason == expected && check.issued.empty());
    }
}

void successful_and_topups()
{
    Simulation small;
    small.begin(5);
    assert(small.issued.front() == Command::MovePartial);
    const auto &s = small.finish();
    assert(s.outcome == Outcome::Success && s.estimated_closed && s.final_measurement_valid);
    assert(s.bowl_initial_g == 50 && s.hopper_initial_g == 200 && s.error_g < 0);
    assert(small.saw(Phase::Closing) && small.saw(Phase::Settling));

    Simulation coarse;
    coarse.begin();
    const auto &result = coarse.finish();
    assert(result.outcome == Outcome::Success && coarse.saw(Phase::Fine));
    assert(std::abs(result.error_g) <= defaults.tolerance_g);
    assert(result.bowl_final_g > result.bowl_initial_g && result.hopper_final_g < result.hopper_initial_g);
    assert(result.measured_dispensed_g == result.bowl_delta_g);

    auto config = defaults;
    config.early_close_g = 3;
    Simulation one(config);
    one.begin();
    assert(one.finish().outcome == Outcome::Success && one.finish().top_up_attempts == 1);

    config.early_close_g = 4;
    Simulation more(config);
    more.fine = 4;
    more.begin();
    assert(more.finish().outcome == Outcome::Success && more.finish().top_up_attempts >= 2);

    config.max_top_up_attempts = 2;
    Simulation shortfall(config);
    shortfall.begin();
    for (int i = 0; i < 300 && shortfall.controller.state().active; ++i) {
        if (shortfall.controller.state().phase == Phase::Settling) shortfall.flow = false;
        shortfall.step();
    }
    const auto &under = shortfall.finish();
    assert(under.outcome == Outcome::Incomplete && under.reason == Reason::TopUpLimit);
    assert(under.top_up_attempts == 2 && under.final_measurement_valid && under.total_open_ms > 0);
}

void abnormal()
{
    for (int test = 0; test < 11; ++test) {
        Simulation sim;
        sim.begin();
        sim.step();
        auto reason = Reason::WeightInvalid;
        switch (test) {
        case 0: sim.weights.bowl.weight_valid = false; break;
        case 1: sim.bowl -= 5; reason = Reason::BowlLoss; break;
        case 2: sim.bowl += 16; reason = Reason::BowlJump; break;
        case 3: sim.hopper += 5; reason = Reason::HopperIncrease; break;
        case 4: sim.hopper -= 25; reason = Reason::HopperExcess; break;
        case 5: sim.delivery = 0; reason = Reason::Imbalance; break;
        case 6: sim.flow = false; reason = Reason::NoFlow; break;
        case 7: ++sim.weights.hopper.calibration_revision; reason = Reason::CalibrationChanged; break;
        case 8: sim.freeze_bowl = sim.freeze_hopper = true; break;
        case 9: sim.bowl += 6; reason = Reason::Imbalance; break;
        case 10: sim.hopper -= 14; reason = Reason::HopperJump; break;
        }
        const auto &r = sim.finish();
        assert(r.reason == reason || r.abort_trigger == reason);
        assert(r.recovery_required && r.outcome != Outcome::Success);
        assert(r.estimated_closed && !sim.pwm.active);
        if (test == 0 || test == 7 || test == 8) assert(!r.measurement_valid && std::isnan(r.bowl_delta_g));
        if (test == 1) assert(r.bowl_delta_g < 0);
        const auto previous = sim.issued.size();
        sim.begin();
        assert(sim.issued.size() == previous); // locked until explicit recovery
        assert(sim.controller.clear_fault(sim.now, sim.gate.state()));
    }

    Simulation excess;
    excess.begin();
    for (int i = 0; i < 100 && excess.controller.state().phase != Phase::Closing; ++i) excess.step();
    assert(excess.controller.state().phase == Phase::Closing);
    excess.bowl += 4;
    excess.hopper -= 4;
    assert(excess.finish().outcome == Outcome::Excess && excess.finish().final_measurement_valid);
}

void deadlines_and_arbitration()
{
    Simulation delayed;
    delayed.delay_until = delayed.now + 150;
    delayed.begin(5);
    delayed.step();
    assert(delayed.controller.state().active && !delayed.pwm.active);
    assert(delayed.finish().outcome == Outcome::Success);

    Simulation rejected;
    rejected.reject_open = true;
    rejected.begin();
    assert(rejected.finish().reason == Reason::CommandRejected);

    Simulation unacknowledged;
    unacknowledged.delay_until = unacknowledged.now + 300;
    unacknowledged.begin();
    assert(unacknowledged.finish().reason == Reason::CommandRejected);
    assert(unacknowledged.pwm.pulse == 1100);

    Simulation close_failed;
    close_failed.begin();
    close_failed.step();
    close_failed.pwm.reject_close = true;
    close_failed.cancel = true;
    const auto &fault = close_failed.finish();
    assert(fault.reason == Reason::CloseFailed && fault.abort_trigger == Reason::Cancelled);
    assert(fault.recovery_required && !fault.estimated_closed);
    assert(close_failed.issued.back() == Command::StopPwm);

    Simulation cancelled;
    cancelled.begin();
    cancelled.step();
    cancelled.cancel = true;
    assert(cancelled.finish().outcome == Outcome::Cancelled && !cancelled.pwm.active);
    Simulation pending;
    pending.begin(20, true, true);
    assert(pending.finish().outcome == Outcome::Cancelled && pending.issued.empty());

    Simulation emergency;
    emergency.begin();
    servo::Action action;
    action.command = Command::MoveOpen;
    assert(emergency.mailbox.submit(action) == servo::Result::Busy);
    action.operation = servo::Operation::Configure;
    assert(emergency.mailbox.submit(action) == servo::Result::Busy);
    action.operation = servo::Operation::Control;
    action.command = Command::MoveClosed;
    assert(emergency.mailbox.submit(action) == servo::Result::Ok);
    assert(emergency.finish().reason == Reason::ExternalStop);
    assert(emergency.pwm.pulse == 1100 && !emergency.pwm.active);

    Simulation stop_during_settle;
    stop_during_settle.begin(5);
    for (int i = 0; i < 100 && stop_during_settle.controller.state().phase != Phase::Settling; ++i) {
        stop_during_settle.step();
    }
    assert(stop_during_settle.controller.state().estimated_closed);
    action.command = Command::StopPwm;
    assert(stop_during_settle.mailbox.submit(action) == servo::Result::Ok);
    assert(stop_during_settle.finish().reason == Reason::ExternalStop);
    assert(!stop_during_settle.finish().estimated_closed);

    auto c = defaults;
    c.max_total_open_ms = 1200;
    Simulation budget(c);
    budget.begin();
    const auto &b = budget.finish();
    assert(b.reason == Reason::OpenBudget && b.total_open_ms <= c.max_total_open_ms);

    Simulation continuous(defaults, 800);
    continuous.begin();
    assert(continuous.finish().reason == Reason::OpenBudget);
    assert(continuous.gate.state().fault == servo::Fault::None);

    c = defaults;
    c.early_close_g = 4;
    c.max_total_open_ms = 3200;
    Simulation cumulative(c);
    cumulative.fine = 2;
    cumulative.begin();
    const auto &limited = cumulative.finish();
    assert(limited.top_up_attempts >= 1 && limited.reason == Reason::OpenBudget);
    assert(limited.total_open_ms <= c.max_total_open_ms);

    Simulation settling;
    settling.begin(5);
    settling.weights.bowl.stable = false;
    assert(settling.finish().reason == Reason::SettleTimeout);

    Simulation txn;
    txn.begin();
    txn.now += defaults.transaction_timeout_ms;
    txn.step();
    const auto &late = txn.finish();
    assert(late.reason == Reason::TransactionTimeout || late.abort_trigger == Reason::TransactionTimeout);

    servo::Mailbox mailbox;
    assert(mailbox.submit(action) == servo::Result::Ok);
    assert(!mailbox.acquire());
    assert(mailbox.take(action) && !mailbox.acquire());
    mailbox.complete();
    const auto lease = mailbox.acquire();
    uint32_t ticket = 0;
    assert(lease && mailbox.submit_owned(lease, Command::MoveOpen, ticket) == servo::Result::Ok && ticket);
    action.command = Command::StopPwm;
    assert(mailbox.submit(action) == servo::Result::Ok && mailbox.interrupted(lease));
    assert(mailbox.submit_owned(lease, Command::MoveOpen, ticket) == servo::Result::Rejected && !ticket);
    mailbox.release(lease);
    assert(mailbox.take(action) && action.command == Command::StopPwm && !mailbox.take(action));
}
}

int main()
{
    prechecks();
    successful_and_topups();
    abnormal();
    deadlines_and_arbitration();
}
