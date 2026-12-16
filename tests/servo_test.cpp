#include "board.hpp"
#include "gate.hpp"

#undef NDEBUG
#include <cassert>
#include <vector>

using namespace petfeeder::servo;

namespace {
GateConfig configuration()
{
    GateConfig config;
    config.valid = 1;
    config.closed_us = 1100;
    config.partial_us = 1450;
    config.open_us = 1830;
    return config;
}

struct MockPwm final : Pwm {
    bool init_ok = true;
    bool stop_ok = true;
    bool active = false;
    uint16_t reject_pulse = 0;
    unsigned initializes = 0;
    unsigned stops = 0;
    std::vector<uint16_t> pulses;

    bool init() override { ++initializes; return init_ok; }
    bool set_pulse(uint16_t us) override
    {
        pulses.push_back(us);
        if (us == reject_pulse) return false;
        active = true;
        return true;
    }
    bool stop() override
    {
        ++stops;
        if (!stop_ok) return false;
        active = false;
        return true;
    }
};

struct MockStore final : ConfigStore {
    GateConfig config = configuration();
    ConfigStatus status = ConfigStatus::Valid;
    bool save_ok = true;
    unsigned reads = 0;
    unsigned writes = 0;

    ConfigStatus load(GateConfig &out) override
    {
        ++reads;
        out = config;
        return status;
    }
    bool save(const GateConfig &value) override
    {
        ++writes;
        if (!save_ok) return false;
        config = value;
        status = ConfigStatus::Valid;
        return true;
    }
};

Action command(Command value)
{
    Action action;
    action.command = value;
    return action;
}

Result run(Gate &gate, Command cmd, int64_t now)
{
    const auto result = gate.execute(command(cmd), now);
    assert(!gate.state().physical_position_verified);
    return result;
}

void test_pwm_and_config()
{
    uint32_t duty = 0;
    constexpr auto hz = petfeeder::board::servo_pwm_hz;
    assert(pulse_to_duty(hz, 14, 1000, duty) && duty == 819);
    assert(pulse_to_duty(hz, 14, 1500, duty) && duty == 1229);
    assert(pulse_to_duty(hz, 14, 2000, duty) && duty == 1638);
    assert(!pulse_to_duty(hz, 14, 999, duty) && duty == 1638);
    assert(!pulse_to_duty(hz, 14, 2001, duty));
    assert(!pulse_to_duty(0, 14, 1500, duty));
    assert(!pulse_to_duty(UINT32_MAX, 14, 1500, duty));
    assert(!pulse_to_duty(50, 0, 1500, duty) && !pulse_to_duty(50, 31, 1500, duty));
    assert(!pulse_to_duty(50, 1, 1500, duty) && !pulse_to_duty(500, 14, 2000, duty));

    auto c = configuration();
    assert(valid_config(c));
    std::swap(c.open_us, c.closed_us);
    assert(valid_config(c));
    c.partial_us = c.open_us;
    assert(!valid_config(c));
    c = configuration();
    c.max_us = 2200;
    assert(!valid_config(c));
    c = configuration();
    c.min_us = 800;
    assert(!valid_config(c));
    c = configuration();
    c.motion_timeout_ms = c.motion_ms;
    assert(!valid_config(c));
    c = configuration();
    c.max_open_ms = c.motion_timeout_ms;
    assert(!valid_config(c));
    c = configuration();
    ++c.version;
    assert(!valid_config(c) && !valid_config(GateConfig{}));
}

void test_start_and_save()
{
    MockPwm pwm;
    MockStore store;
    Gate disabled{false, pwm, store};
    disabled.initialize(0);
    assert(disabled.state().status == Status::Disabled && !disabled.state().enabled);
    assert(run(disabled, Command::Arm, 1) == Result::Disabled);
    assert(!store.reads && !pwm.initializes && pwm.pulses.empty());

    store.status = ConfigStatus::StorageError;
    Gate gate{true, pwm, store};
    gate.initialize(0);
    assert(gate.state().status == Status::Disarmed && !gate.state().armed);
    assert(gate.state().configuration == ConfigStatus::StorageError && !gate.state().configured);
    assert(run(gate, Command::Arm, 1) == Result::Rejected);
    assert(run(gate, Command::MoveClosed, 2) == Result::Rejected);
    Action configure;
    configure.operation = Operation::Configure;
    assert(gate.execute(configure, 3) == Result::Invalid && !store.writes);
    configure.config = configuration();
    store.save_ok = false;
    assert(gate.execute(configure, 4) == Result::Storage && !gate.state().configured);
    store.save_ok = true;
    assert(gate.execute(configure, 5) == Result::Ok && gate.state().configured);
    assert(store.writes == 2 && !pwm.initializes && pwm.pulses.empty());
    assert(run(gate, Command::MoveOpen, 6) == Result::Rejected);

    Gate reboot{true, pwm, store};
    reboot.initialize(0);
    assert(reboot.state().configured && !reboot.state().armed && pwm.pulses.empty());
    assert(!pwm.initializes && run(reboot, Command::MoveClosed, 1) == Result::Rejected);
    assert(run(reboot, Command::Arm, 2) == Result::Ok);
    assert(pwm.initializes == 1 && pwm.pulses.empty() && !reboot.state().pwm_active);
    assert(reboot.execute(configure, 3) == Result::Rejected && store.writes == 2);

    store.config.version++;
    Gate bad_version{true, pwm, store};
    bad_version.initialize(0);
    assert(!bad_version.state().configured && bad_version.state().configuration == ConfigStatus::Invalid);
    store.status = ConfigStatus::Missing;
    Gate missing{true, pwm, store};
    missing.initialize(0);
    assert(missing.state().configuration == ConfigStatus::Missing && !missing.state().configured);
}

void test_motion_and_timeout()
{
    MockPwm pwm;
    MockStore store;
    std::swap(store.config.open_us, store.config.closed_us);
    const auto &c = store.config;
    Gate gate{true, pwm, store};
    gate.initialize(0);
    assert(run(gate, Command::Arm, 1) == Result::Ok);
    assert(run(gate, Command::MoveClosed, 10) == Result::Ok);
    assert(gate.state().status == Status::Moving && pwm.pulses.back() == c.closed_us);
    assert(run(gate, Command::MoveOpen, 11) == Result::Busy);
    assert(run(gate, Command::MoveClosed, 30) == Result::Ok && pwm.pulses.size() == 1);
    gate.tick(710);
    assert(gate.state().motion_estimated_complete && !gate.state().pwm_active);
    assert(gate.state().armed && gate.state().status == Status::Idle);

    assert(run(gate, Command::MovePartial, 800) == Result::Ok);
    assert(pwm.pulses.back() == c.partial_us);
    gate.tick(1500);
    assert(gate.state().motion_estimated_complete && gate.state().pwm_active);
    assert(run(gate, Command::MoveOpen, 1600) == Result::Ok && pwm.pulses.back() == c.open_us);
    gate.tick(2300);
    assert(run(gate, Command::MoveOpen, 3700) == Result::Ok && pwm.pulses.size() == 3);
    assert(run(gate, Command::MoveOpen, 3800) == Result::Rejected);
    assert(gate.state().fault == Fault::OpenTimeout && !gate.state().armed);
    assert(gate.state().status == Status::Fault && gate.state().pwm_active);
    assert(pwm.pulses.back() == c.closed_us && pwm.pulses.size() == 4);
    assert(run(gate, Command::ClearFault, 3801) == Result::Rejected);
    gate.tick(4500);
    assert(!gate.state().pwm_active && gate.state().motion_estimated_complete);
    assert(!gate.state().physical_position_verified && gate.state().fault == Fault::OpenTimeout);
    assert(run(gate, Command::MovePartial, 4501) == Result::Rejected);
    assert(run(gate, Command::ClearFault, 4502) == Result::Ok);
    assert(gate.state().status == Status::Disarmed && gate.state().commanded_position == GatePosition::Unknown);
    assert(run(gate, Command::Arm, 4503) == Result::Ok);
    assert(run(gate, Command::MoveOpen, 4504) == Result::Ok);
    assert(run(gate, Command::MoveClosed, 4510) == Result::Ok); // preempts a move
    assert(run(gate, Command::MovePartial, 4511) == Result::Busy);
    gate.tick(5210);
    assert(!gate.state().pwm_active && gate.state().fault == Fault::None);

    assert(run(gate, Command::MoveOpen, 5400) == Result::Ok);
    assert(run(gate, Command::Disarm, 5450) == Result::Ok);
    assert(gate.state().commanded_position == GatePosition::Closed && !gate.state().armed);
    assert(run(gate, Command::Arm, 5451) == Result::Rejected);
    gate.tick(6150);
    assert(gate.state().status == Status::Disarmed && !gate.state().pwm_active);
    assert(run(gate, Command::Arm, 6200) == Result::Ok);
    assert(run(gate, Command::MoveOpen, 6201) == Result::Ok);
    const auto count = pwm.pulses.size();
    assert(run(gate, Command::StopPwm, 9201) == Result::Ok);
    assert(pwm.pulses.size() == count && !gate.state().pwm_active && !gate.state().armed);
    assert(gate.state().commanded_position == GatePosition::Unknown);
}

void test_faults()
{
    MockPwm pwm;
    MockStore store;
    Gate gate{true, pwm, store};
    gate.initialize(0);
    pwm.init_ok = false;
    assert(run(gate, Command::Arm, 1) == Result::Hardware);
    assert(gate.state().fault == Fault::PwmInit && pwm.pulses.empty());
    assert(run(gate, Command::ClearFault, 2) == Result::Ok);
    pwm.init_ok = true;
    assert(run(gate, Command::Arm, 3) == Result::Ok);

    pwm.reject_pulse = store.config.open_us;
    assert(run(gate, Command::MoveOpen, 10) == Result::Hardware);
    assert(gate.state().fault == Fault::PwmUpdate && pwm.pulses.back() == store.config.closed_us);
    gate.tick(710);
    assert(!pwm.active && gate.state().status == Status::Fault);
    assert(run(gate, Command::ClearFault, 711) == Result::Ok);
    assert(run(gate, Command::Arm, 712) == Result::Ok);

    pwm.reject_pulse = store.config.closed_us;
    assert(run(gate, Command::MovePartial, 800) == Result::Ok);
    gate.tick(1500);
    gate.tick(3800);
    assert(gate.state().fault == Fault::CloseFailed && !gate.state().pwm_active);
    assert(gate.state().fault_trigger == Fault::OpenTimeout);
    assert(gate.state().commanded_position == GatePosition::Unknown && !gate.state().motion_estimated_complete);
    assert(run(gate, Command::ClearFault, 3801) == Result::Ok);
    assert(run(gate, Command::Arm, 3802) == Result::Ok);

    pwm.reject_pulse = 0;
    assert(run(gate, Command::MoveOpen, 4000) == Result::Ok);
    gate.tick(5200); // no estimate was reached before the motion deadline
    assert(gate.state().fault == Fault::MotionTimeout && pwm.pulses.back() == store.config.closed_us);
    gate.tick(6400); // late close handling
    assert(gate.state().fault == Fault::CloseFailed && !gate.state().pwm_active);
    assert(run(gate, Command::ClearFault, 6401) == Result::Ok);
    assert(run(gate, Command::Arm, 6402) == Result::Ok);
    assert(run(gate, Command::MoveOpen, 6500) == Result::Ok);

    pwm.stop_ok = false;
    assert(run(gate, Command::StopPwm, 6501) == Result::Hardware);
    assert(gate.state().fault == Fault::PwmStop && !gate.state().pwm_output_known);
    assert(gate.state().commanded_position == GatePosition::Unknown);
    assert(run(gate, Command::ClearFault, 6502) == Result::Hardware);
    pwm.stop_ok = true;
    assert(run(gate, Command::ClearFault, 6503) == Result::Ok && gate.state().pwm_output_known);
    const auto before = pwm.initializes;
    assert(run(gate, Command::Arm, 6504) == Result::Ok && pwm.initializes == before + 1);
}

void test_maintenance_and_mailbox()
{
    MockPwm pwm;
    MockStore store;
    store.status = ConfigStatus::Missing;
    Gate gate{true, pwm, store};
    gate.initialize(0);
    Action permit;
    permit.operation = Operation::EnterMaintenance;
    Action pulse;
    pulse.operation = Operation::TestPulse;
    pulse.pulse_us = 1500;
    assert(gate.execute(pulse, 1) == Result::Rejected && pwm.pulses.empty());
    assert(gate.execute(permit, 2) == Result::Ok && !pwm.initializes);
    assert(gate.execute(pulse, 10002) == Result::Rejected && pwm.pulses.empty());
    assert(gate.execute(permit, 10003) == Result::Ok);
    pulse.pulse_us = 2001;
    assert(gate.execute(pulse, 10004) == Result::Invalid && pwm.pulses.empty());
    pulse.pulse_us = 1000;
    assert(gate.execute(pulse, 10005) == Result::Ok && pwm.active);
    assert(!gate.state().armed && !gate.state().maintenance && !gate.state().physical_position_verified);
    assert(gate.execute(permit, 10006) == Result::Rejected);
    gate.tick(10504);
    assert(pwm.active);
    gate.tick(10505);
    assert(gate.state().status == Status::Disarmed && !gate.state().pwm_active);
    assert(gate.execute(pulse, 10506) == Result::Rejected);

    store.status = ConfigStatus::Valid;
    store.config.min_us = store.config.closed_us;
    Gate limited{true, pwm, store};
    limited.initialize(0);
    assert(limited.execute(permit, 1) == Result::Ok);
    assert(limited.execute(pulse, 2) == Result::Invalid);

    Mailbox mailbox;
    for (std::size_t i = 0; i < Mailbox::capacity; ++i) {
        assert(mailbox.submit(command(Command::MoveOpen)) == Result::Ok);
    }
    assert(mailbox.submit(command(Command::MovePartial)) == Result::QueueFull);
    assert(mailbox.submit(command(static_cast<Command>(255))) == Result::Invalid);
    assert(mailbox.submit(command(Command::MoveClosed)) == Result::Ok);
    assert(mailbox.submit(command(Command::MoveOpen)) == Result::Busy);
    Action next;
    assert(mailbox.take(next) && next.command == Command::MoveClosed && !mailbox.take(next));
    assert(mailbox.submit(command(Command::MoveClosed)) == Result::Ok);
    assert(mailbox.submit(command(Command::Disarm)) == Result::Ok);
    assert(mailbox.submit(command(Command::StopPwm)) == Result::Ok);
    assert(mailbox.submit(command(Command::MoveClosed)) == Result::Busy);
    assert(mailbox.take(next) && next.command == Command::StopPwm && !mailbox.take(next));
}
}

int main()
{
    test_pwm_and_config();
    test_start_and_save();
    test_motion_and_timeout();
    test_faults();
    test_maintenance_and_mailbox();
}
