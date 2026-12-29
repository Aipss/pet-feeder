#include "controller.hpp"
#include "station.hpp"
#include "trust.hpp"

#undef NDEBUG
#include <cassert>
#include <string>

using namespace petfeeder;

namespace {
constexpr int64_t utc = 1767225600000; // 2026-01-01 UTC

void station_states()
{
    using namespace network;
    assert(!valid_credentials("", "sample-password"));
    assert(!valid_credentials("sample", ""));
    assert(!valid_credentials("sample", "short"));
    assert(!valid_credentials(std::string(33, 'x'), "sample-password"));
    assert(!valid_credentials("sample", std::string(64, 'x')));
    assert(valid_credentials(std::string(32, 'x'), std::string(64, 'a')));
    assert(valid_credentials("sample", "sample-password"));

    Station station;
    station.start(false, false, 0);
    assert(station.state().phase == Phase::Disabled && station.poll(0) == Action::None);
    station.start(true, false, 0);
    assert(station.state().phase == Phase::Unconfigured && station.poll(50000) == Action::None);
    station.start(true, true, 0);
    assert(station.state().phase == Phase::Disconnected);
    assert(station.poll(0) == Action::Connect && station.state().phase == Phase::Connecting);
    station.got_ip(1, 5);
    assert(!station.state().ip_valid);
    station.associated(10);
    assert(station.state().phase == Phase::Associated && !station.state().ip_valid);
    station.got_ip(0x01020304, 20);
    assert(station.state().phase == Phase::Online && station.state().ipv4 == 0x01020304);
    station.set_rssi(-63, true);
    assert(station.state().rssi_valid && station.state().rssi_dbm == -63);
    station.lost_ip(30);
    assert(station.state().phase == Phase::Associated && !station.state().ip_valid &&
           !station.state().rssi_valid);
    station.got_ip(0x01020304, 31);
    station.disconnected(8, false, 40);
    assert(station.state().disconnect_reason == 8 && station.state().retry_ms == 1000);
    assert(station.poll(1039) == Action::None && station.poll(1040) == Action::Connect);
    assert(station.state().reconnects == 1);

    int64_t now = 1050;
    for (uint32_t delay : {2000u, 4000u, 8000u, 16000u, 30000u, 30000u}) {
        station.disconnected(9, false, now);
        assert(station.state().retry_ms == delay);
        station.disconnected(9, false, now + 1); // Duplicate does not extend backoff.
        assert(station.poll(now + delay - 1) == Action::None);
        assert(station.poll(now + delay) == Action::Connect);
        now += delay + 10;
    }
    assert(station.poll(now + 15000) == Action::Disconnect);
    assert(station.state().error == Error::Timeout && station.state().phase == Phase::RetryWait);
    station.stop(now + 15001);
    station.disconnected(9, false, now + 15002);
    assert(station.state().phase == Phase::Disabled && station.poll(now + 100000) == Action::None);

    station.start(true, true, 0);
    station.fail(Error::Initialization, 1);
    assert(station.state().phase == Phase::Fault && station.poll(60000) == Action::None);

    station.start(true, true, 0);
    now = 0;
    for (unsigned i = 0; i < 3; ++i) {
        assert(station.poll(now) == Action::Connect);
        station.disconnected(202, true, ++now);
        now += station.state().retry_ms;
    }
    assert(station.state().phase == Phase::Fault && station.state().error == Error::Authentication);
}

void clock_states()
{
    using namespace time_service;
    Trust disabled;
    assert(disabled.sample(0, utc).phase == Phase::Disabled);
    Trust time(true, {10000, 5000});
    assert(time.sample(0, utc).phase == Phase::Unsynced);
    time.synchronized(0, utc);
    assert(!time.sample(0, utc).utc_valid);
    time.service(false, true);
    assert(time.sample(0, utc).phase == Phase::Fault);
    time.service(true);
    assert(time.sample(0, utc).phase == Phase::Syncing);
    time.synchronized(100, 0);
    assert(time.sample(100, 0).error == Error::InvalidUtc);
    time.synchronized(100, utc);
    auto t = time.sample(100, utc);
    assert(t.utc_valid && t.utc_seconds == utc / 1000 && t.sync_age_ms == 0);
    time.service(false);
    t = time.sample(10099, utc + 9999);
    assert(t.utc_valid && t.sync_age_ms == 9999 && !t.sntp_running);
    t = time.sample(10100, utc + 10000);
    assert(!t.utc_valid && t.phase == Phase::Expired && t.sync_age_ms == 10000);
    time.service(true);
    time.synchronized(10200, utc + 9900); // A small negative correction holds projected UTC.
    assert(time.sample(10200, utc + 9900).utc_seconds == (utc + 10100) / 1000);
    assert(time.sample(10199, utc + 9900).error == Error::Monotonic);
    assert(time.sample(11200, utc + 10900).utc_valid);

    t = time.sample(12200, utc + 1000);
    assert(!t.utc_valid && t.error == Error::Backward);
    assert(!time.sample(12300, utc + 12200).utc_valid); // Needs a good sync event.
    time.synchronized(12400, utc + 12300);
    assert(time.sample(12400, utc + 12300).utc_valid);

    // Forward jump to the next day is quarantined, including repeated wrong syncs.
    time.synchronized(12500, utc + 86400000);
    assert(time.sample(12500, utc + 86400000).error == Error::Forward);
    time.synchronized(13500, utc + 86401000);
    assert(!time.sample(13500, utc + 86401000).utc_valid);
    time.synchronized(14500, utc + 14400);
    assert(time.sample(14500, utc + 14400).utc_valid);

    Trust midnight(true);
    midnight.service(true);
    midnight.synchronized(0, utc - 1500);
    midnight.synchronized(500, utc + 500); // Small correction must not flip day early.
    assert(midnight.sample(500, utc + 500).utc_seconds / 86400 == utc / 86400000 - 1);
    assert(!midnight.sample(2000, utc - 100).utc_valid); // Raw calendar still on old day.
    assert(midnight.sample(2100, utc + 600).utc_valid);

    Trust reboot(true);
    reboot.service(true);
    assert(!reboot.sample(0, utc + 86400000).utc_valid);
}

struct Flash final : feeding::Store {
    feeding::Ledger saved;
    bool exists = false;
    feeding::LedgerStatus load(feeding::Ledger &out) override
    {
        out = saved;
        return exists ? feeding::LedgerStatus::Valid : feeding::LedgerStatus::Missing;
    }
    bool save(const feeding::Ledger &value) override
    {
        saved = value;
        exists = true;
        return true;
    }
};

struct Dispense final : feeding::Dispense {
    uint32_t id = 0;
    int requests = 0;
    dispense::Submission submit(dispense::Request request, uint64_t) override
    {
        id = request.request_id;
        ++requests;
        return dispense::Submission::Queued;
    }
    void cancel(uint32_t) override {}
};

void feeding_integration()
{
    Flash flash;
    Dispense motor;
    feeding::Controller controller(true, feeding::defaults, flash, motor);
    controller.start();
    controller.confirm_hardware(true);
    time_service::Trust time(true, {1000, 5000});
    time.service(true);
    feeding::Inputs in;
    in.gate.enabled = in.gate.armed = in.gate.configured = in.gate.motion_estimated_complete = true;
    in.gate.commanded_position = servo::GatePosition::Closed;
    in.gate.status = servo::Status::Idle;
    in.dispense.enabled = true;
    for (auto *w : {&in.weight.bowl, &in.weight.hopper}) {
        w->weight_g = 100;
        w->raw_valid = w->calibrated = w->weight_valid = w->stable = true;
        w->calibration = system_state::CalibrationStatus::Calibrated;
    }
    auto sample = [&](int64_t mono, int64_t wall) {
        const auto t = time.sample(mono, wall);
        in.time = {mono, t.utc_seconds, t.utc_valid};
        in.gate.last_update_ms = mono;
        in.weight.bowl.sample_time_ms = in.weight.hopper.sample_time_ms = mono;
    };
    sample(0, utc);
    assert(!controller.commission(in, 0, 0) && motor.requests == 0);
    time.synchronized(100, utc);
    sample(100, utc);
    assert(controller.commission(in, 0, 0));
    controller.tick(in);
    assert(motor.requests == 0); // Synchronization and commissioning do not trigger a request.

    feeding::Request request{1, feeding::Source::LocalManual, 20, 101, 0};
    sample(101, utc + 1);
    controller.tick(in, &request);
    assert(motor.requests == 1 && controller.state().reserved_mg == 20000);
    in.dispense.request_id = motor.id;
    in.dispense.phase = dispense::Phase::Finished;
    in.dispense.outcome = dispense::Outcome::Success;
    in.dispense.opening_possible = in.dispense.estimated_closed = in.dispense.final_measurement_valid = true;
    in.dispense.bowl_delta_g = in.dispense.hopper_delta_g = 20;
    in.dispense.updated_ms = 500;
    sample(500, utc + 400);
    controller.tick(in);
    assert(controller.state().daily_mg == 20000 && controller.state().cooldown_remaining_ms > 0);
    const auto day = controller.state().utc_day;

    time.synchronized(600, utc + 86400000);
    sample(600, utc + 86400000);
    request.id = 2;
    request.created_ms = 600;
    controller.tick(in, &request);
    assert(controller.state().last_rejection == feeding::Block::TimeUnknown);
    assert(controller.state().utc_day == day && controller.state().daily_mg == 20000);
    time.synchronized(700, utc + 600);
    sample(700, utc + 600);
    controller.tick(in, &request);
    assert(controller.state().last_rejection == feeding::Block::Cooldown);

    sample(1700, utc + 1600);
    controller.tick(in, &request);
    assert(controller.state().last_rejection == feeding::Block::TimeUnknown && motor.requests == 1);

    const int64_t later = 1800600;
    time.synchronized(later, utc + later - 100);
    sample(later, utc + later - 100);
    request.created_ms = later;
    controller.tick(in, &request);
    assert(motor.requests == 2 && controller.state().reserved_count == 1);

    feeding::Controller reboot(true, feeding::defaults, flash, motor);
    reboot.start();
    auto before_sync = in;
    before_sync.time = {0, -1, false};
    reboot.tick(before_sync);
    assert(reboot.state().uncertain && reboot.state().reserved_mg == 20000 && motor.requests == 2);
}
}

int main()
{
    station_states();
    clock_states();
    feeding_integration();
}
