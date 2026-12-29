#include "vision_report.hpp"
#include "act06_host.hpp"
#include <cassert>
#include <iostream>
#include <string>

using namespace petfeeder;
using namespace integration;
std::string rx, tx;
bool connected = false, blocked = false;
int64_t fake_us = 1000000;
system_state::VisionSnapshot frame;
system_state::WeightState scales;
unsigned weight_reads = 0;

namespace petfeeder::system_state {
VisionSnapshot read_vision() { return frame; }
WeightState read_weight() { ++weight_reads; return scales; }
}

static void publish(float grams, unsigned rev = 12) {
    fake_us += 400000;
    const auto now = fake_us / 1000;
    auto &v = frame.vision;
    v.has_frame = v.valid = v.pet_detected = v.pet_in_roi_raw = v.pet_present = true;
    v.state = Presence::Present;
    ++v.frame_id;
    frame.captured_ms = now - 240;
    frame.inference_completed_ms = now - 1;
    frame.published_ms = now;
    auto &b = scales.bowl;
    b.weight_g = grams;
    b.raw_valid = b.calibrated = b.stable = b.weight_valid = true;
    b.sample_time_ms = now - 5;
    b.calibration_revision = rev;
    b.calibration = system_state::CalibrationStatus::Calibrated;
    b.error = system_state::WeightError::None;
    scales.hopper = b;
    scales.hopper.calibration_revision = 7;
    const auto before = weight_reads;
    vis03::emit(v.frame_id, 0, frame.captured_ms, now - 1, now);
    assert(weight_reads == before + 1);
}

int main() {
    using behavior::State;
    using namespace std;
    act06::Port locked;
    act06::Transactions real_locked(locked, 91);
    auto a = observe_act06(real_locked.snapshot());
    assert(a.boot_id == 91 && !a.action_ticket && !a.recovery_required);
    assert(a.source == ActuatorReport::Source::Locked && !a.physical_power_off_confirmed);
    act06::MockActuator mock;
    assert(observe_act06(act06::Transactions(mock).snapshot()).source == ActuatorReport::Source::Simulation);
    system_state::EnvironmentPairState env;
    network::NetworkState net;
    time_service::TimeState clock;
    onenet::CloudState cloud;
    feeding::FeedingState feed;
    dispense::DispenseState dose;
    VisionReport report;
    StatusView status{report, scales, env, net, clock, cloud, feed, dose, a};
    assert(!status.feeding_requested() && !status.result_matches());
    vis03::start();
    publish(1);
    report = read_vision_report(frame);
    assert(weight_reads == 2 && report.raw.vision.pet_detected && report.raw.vision.pet_present);
    char line[800];
#ifdef VIS04_STANDALONE
    assert(report.source == FusionSource::Vis04Standalone && report.behavior_valid());
    assert(!vis03::service(line, sizeof line) && tx.empty() && weight_reads == 2);
    fake_us += 1600000000;
    publish(1);
#else
    assert(report.source == FusionSource::Vis03Manual && !report.behavior_valid());
    assert(report.behavior_state() == State::Unknown);
    connected = true;
    rx = "VIS03 EMPTY 101 102 1\n"; // B's deterministic mock IDs only.
    assert(vis03::service(line, sizeof line));
    assert(weight_reads == 3 && tx.find("@B3 ") != string::npos);
    publish(1);
#endif
    report = read_vision_report(frame);
    assert(report.behavior_valid() && report.behavior_state() == State::Eating);
    assert(report.behavior_timestamp() == fake_us / 1000);
    assert(!status.feeding_requested() && !feed.active && !dose.active);
    ++frame.captured_ms;
    report = read_vision_report(frame);
    assert(!report.behavior_valid() && report.raw.vision.pet_present);
    publish(5);
    assert(read_vision_report(frame).behavior_state() == State::NotEating);
    // A checks the strict weight threshold, B needs its own 3 s history.
    for (int i = 0; i < 8; ++i) publish(5 - 0.4f * i);
    report = read_vision_report(frame);
    assert(report.fusion.rule_b_state == State::Eating && !status.feeding_requested());
    fake_us += 745000;
    report = read_vision_report(frame);
    assert(!report.behavior_valid() && report.fusion.rule_b_state == State::Unknown);
    publish(1);
    fake_us += 1500000000;
    publish(1);
#ifdef VIS04_STANDALONE
    assert(read_vision_report(frame).behavior_valid());
#else
    assert(!read_vision_report(frame).behavior_valid());
#endif
    publish(1, 13);
    assert(!read_vision_report(frame).behavior_valid());
    frame.vision.valid = false;
    vis03::emit(frame.vision.frame_id, 1);
    assert(!read_vision_report(frame).behavior_valid());
    feed.request_id = 37;
    feed.dispense_id = 3;
    dose.request_id = 2;
    assert(!status.result_matches() && !status.feeding_requested());
    dose.request_id = 3;
    status.submitted_id = 37;
    assert(status.result_matches() && status.feeding_requested());
    cout << "PASS raw/fusion separation, snapshot reads, frame mismatch, rules A+B, expiry, stale, "
            "revision, camera failure, ACT06 status, transaction IDs\n";
}
