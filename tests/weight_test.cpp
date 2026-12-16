#include "board.hpp"
#include "protocol.hpp"
#include "weight_channel.hpp"

#undef NDEBUG
#include <cassert>
#include <cmath>
#include <initializer_list>
#include <limits>

using namespace petfeeder::hx711;
using namespace petfeeder::system_state;

namespace {

struct MockBus {
    uint32_t bits = 0;
    bool ready = true;
    bool releases_dout = true;
    unsigned pulses = 0;
    unsigned initial_delay_us = 0;

    bool dout_high() const { return !ready || (pulses >= 25 && releases_dout); }
    void delay_us(unsigned us) { initial_delay_us += us; }
    bool pulse()
    {
        const unsigned bit = pulses++;
        return bit < 24 && ((bits >> (23 - bit)) & 1U);
    }
};

void test_protocol()
{
    static_assert(decode_adc(0) == 0);
    static_assert(decode_adc(0x7fffff) == adc_max);
    static_assert(decode_adc(0x800000) == adc_min);
    static_assert(decode_adc(0xffffff) == -1);

    for (auto mode : {Mode::A128, Mode::B32, Mode::A64}) {
        for (const uint32_t bits : {0x012345U, 0xFEDCBAU}) {
            MockBus bus{bits};
            int32_t adc = 0;
            assert(transfer(bus, mode, adc) == ReadResult::Sample);
            assert(adc == (bits == 0x012345U ? 74565 : -74566));
            assert(bus.pulses == static_cast<unsigned>(mode));
            assert(bus.initial_delay_us == 1);
        }
    }

    int32_t adc = 123;
    MockBus not_ready{0, false};
    assert(transfer(not_ready, Mode::A128, adc) == ReadResult::Waiting);
    assert(not_ready.pulses == 0 && adc == 123);
    assert(ready_status(true, 499, 500) == ReadResult::Waiting);
    assert(ready_status(true, 500, 500) == ReadResult::Timeout);
    assert(ready_status(false, 500, 500) == ReadResult::Timeout);
    assert(ready_status(false, 499, 500) == ReadResult::Sample);

    MockBus stuck_low{0, true, false};
    assert(transfer(stuck_low, Mode::A128, adc) == ReadResult::ProtocolError);
    assert(stuck_low.pulses == 25 && adc == 123);
}

void fill(WeightChannel &channel, int64_t &now, int32_t adc, int count = 8)
{
    for (int i = 0; i < count; ++i) {
        now += 100;
        channel.sample(adc, now);
    }
}

Calibration calibrated(Channel channel, int32_t tare, double scale)
{
    return {Calibration::current_version, channel,
            Calibration::has_tare | Calibration::has_scale, tare, scale};
}

void test_calibration()
{
    for (const int sign : {1, -1}) {
        WeightChannel channel{Channel::Bowl};
        int64_t now = 0;
        Calibration proposal;
        assert(!channel.propose_tare(now, proposal));
        fill(channel, now, 20000, 7);
        assert(!channel.propose_tare(now, proposal));
        channel.sample(20004, now += 100);
        assert(channel.propose_tare(now, proposal));
        assert(proposal.tare_offset == 20001);
        assert(proposal.flags == Calibration::has_tare);
        assert(channel.state(now).raw_valid && !channel.state(now).weight_valid);
        channel.apply_calibration(proposal, true);
        assert(!channel.state(now).raw_valid && !channel.state(now).calibrated);
        assert(channel.state(now).calibration == CalibrationStatus::TareOnly);

        fill(channel, now, proposal.tare_offset);
        assert(!channel.propose_calibration(100.0, now, proposal));
        fill(channel, now, proposal.tare_offset + sign * 5000);
        for (const double mass : {0.0, -5.0, std::numeric_limits<double>::quiet_NaN(),
                                  std::numeric_limits<double>::infinity()}) {
            assert(!channel.propose_calibration(mass, now, proposal));
        }
        assert(channel.propose_calibration(100.0, now, proposal));
        assert(proposal.counts_per_gram == sign * 50.0);
        channel.apply_calibration(proposal, false);
        assert(!channel.state(now).weight_valid);
        fill(channel, now, proposal.tare_offset - sign * 500);
        const auto below_tare = channel.state(now);
        assert(below_tare.raw_valid && below_tare.calibrated && below_tare.weight_valid);
        assert(below_tare.stable && below_tare.weight_g == -10.0);

        assert(channel.propose_tare(now, proposal));
        assert(proposal.counts_per_gram == sign * 50.0);
        channel.apply_calibration(proposal, true);
        fill(channel, now, proposal.tare_offset);
        assert(channel.state(now).weight_g == 0.0);
    }
}

void test_filter()
{
    WeightChannel channel{Channel::Bowl};
    channel.apply_calibration(calibrated(Channel::Bowl, 1000, 100), false);
    int64_t now = 0;
    fill(channel, now, 1100, 1);
    assert(channel.state(now).weight_valid && channel.state(now).weight_g == 1.0f);
    assert(!channel.state(now).stable);
    fill(channel, now, 1100, 7);
    assert(channel.state(now).stable);
    fill(channel, now, 10000, 1);
    assert(!channel.state(now).stable && channel.state(now).weight_g == 1.0f);
    Calibration proposal;
    assert(!channel.propose_tare(now, proposal));
    fill(channel, now, 1100, 8);
    assert(channel.state(now).stable);

    fill(channel, now, 900, 1);
    assert(channel.state(now).stable);
    fill(channel, now, 2100, 1);
    assert(!channel.state(now).stable && channel.state(now).weight_g == 1.0f);
    fill(channel, now, 2100, 12);
    assert(channel.state(now).weight_g == 11.0f && channel.state(now).stable);
    channel.sample(adc_max, now += 100);
    assert(channel.state(now).error == WeightError::InvalidSample);
    assert(!channel.state(now).weight_valid);
    fill(channel, now, 1200, 1);
    assert(channel.state(now).weight_g == 2.0f && !channel.state(now).stable);

    FilterConfig config;
    config.stable_window = 5;
    config.stable_span_g = 0.3f;
    config.smoothing_alpha = 0.5;
    WeightChannel smoothed{Channel::Bowl, config};
    smoothed.apply_calibration(calibrated(Channel::Bowl, 1000, 100), false);
    fill(smoothed, now, 1000, 5);
    assert(smoothed.state(now).stable);
    fill(smoothed, now, 1200, 3);
    assert(smoothed.state(now).weight_g == 1.0f && !smoothed.state(now).stable);
}

void test_storage_and_channels()
{
    const WeightState disabled;
    assert(disabled.bowl.error == WeightError::Disabled);
    assert(!disabled.bowl.weight_valid && !disabled.hopper.raw_valid);
    assert(std::isnan(disabled.bowl.weight_g));

    WeightChannel bowl{Channel::Bowl};
    WeightChannel hopper{Channel::Hopper};
    bowl.restore(nullptr, CalibrationStatus::StorageError);
    hopper.restore(nullptr, CalibrationStatus::Missing);
    assert(bowl.state(0).calibration == CalibrationStatus::StorageError);
    assert(hopper.state(0).calibration == CalibrationStatus::Missing);
    auto record = calibrated(Channel::Bowl, 5000, 50.0);
    hopper.restore(&record, CalibrationStatus::Missing);
    assert(hopper.state(0).calibration == CalibrationStatus::Invalid);

    for (const double scale : {0.0, -0.00001, 1e20, std::numeric_limits<double>::quiet_NaN(),
                               std::numeric_limits<double>::infinity()}) {
        const auto invalid = calibrated(Channel::Bowl, 5000, scale);
        assert(!valid_calibration(invalid, Channel::Bowl));
        bowl.restore(&invalid, CalibrationStatus::Missing);
        assert(!bowl.state(0).calibrated);
        assert(bowl.state(0).calibration == CalibrationStatus::Invalid);
    }
    record.version++;
    assert(!valid_calibration(record, Channel::Bowl));
    record.version--;
    record.flags = 7;
    assert(!valid_calibration(record, Channel::Bowl));
    record.flags = Calibration::has_tare | Calibration::has_scale;
    bowl.restore(&record, CalibrationStatus::Missing);
    assert(bowl.state(0).calibrated && !bowl.state(0).weight_valid);
    assert(!bowl.has_tare_reference());
    const auto hopper_record = calibrated(Channel::Hopper, -5000, -100);
    hopper.restore(&hopper_record, CalibrationStatus::Missing);

    int64_t now = 0;
    for (int i = 0; i < 8; ++i) {
        now += 100;
        bowl.sample(5500, now);
        hopper.sample(-7000, now);
    }
    bowl.fail(WeightError::Timeout);
    bowl.fail(WeightError::Protocol);
    assert(bowl.state(now).consecutive_errors == 2);
    assert(bowl.state(now).error == WeightError::Protocol);
    assert(!bowl.state(now).weight_valid && std::isnan(bowl.state(now).weight_g));
    assert(hopper.state(now).stable && hopper.state(now).weight_g == 20.0f);
    assert(hopper.state(now + weight_stale_ms - 1).weight_valid);
    const auto stale = hopper.state(now + weight_stale_ms);
    assert(stale.calibrated && !stale.raw_valid && !stale.weight_valid && !stale.stable);
    assert(stale.error == WeightError::Stale && std::isnan(stale.weight_g));

    now += weight_stale_ms;
    hopper.sample(-6000, now);
    assert(hopper.state(now).weight_g == 10.0f && !hopper.state(now).stable);
    bowl.sample(5250, now);
    assert(bowl.state(now).weight_g == 5.0f && bowl.state(now).consecutive_errors == 0);
    assert(!bowl.state(now - 1).raw_valid);
}

}

int main()
{
    test_protocol();
    test_calibration();
    test_filter();
    test_storage_and_channels();
}
