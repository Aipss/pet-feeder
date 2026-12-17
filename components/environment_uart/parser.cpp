#include "parser.hpp"

namespace petfeeder::environment_uart {
namespace {
using system_state::EnvironmentError;

bool parse_tenths(const uint8_t *text, uint16_t &value)
{
    if (text[3] != '.') return false;
    value = 0;
    for (int index : {0, 1, 2, 4}) {
        if (text[index] < '0' || text[index] > '9') return false;
        value = value * 10 + text[index] - '0';
    }
    return true;
}
}

FrameResult Parser::push(uint8_t byte, Sample &sample)
{
    if (byte == '\r' || byte == '\n') {
        const auto size = used_;
        used_ = 0;
        if (discarding_) {
            discarding_ = false;
            return FrameResult::Pending;
        }
        // The second byte of CRLF is an empty frame.
        if (size == 0) return FrameResult::Pending;
        const auto &f = frame_;
        if (size != f.size() || f[0] != 'R' || f[1] != ':' || f[7] != 'R' ||
            f[8] != 'H' || f[9] != ' ' || f[15] != 'C') return FrameResult::Invalid;
        Sample decoded;
        if (!parse_tenths(f.data() + 2, decoded.humidity_tenths) ||
            !parse_tenths(f.data() + 10, decoded.temperature_tenths) ||
            decoded.humidity_tenths > 1000) return FrameResult::Invalid;
        sample = decoded;
        return FrameResult::Sample;
    }
    if (discarding_) return FrameResult::Pending;
    if (used_ == frame_.size()) {
        discard_until_boundary();
        return FrameResult::Overflow;
    }
    frame_[used_++] = byte;
    return FrameResult::Pending;
}

void Parser::discard_until_boundary()
{
    used_ = 0;
    discarding_ = true;
}

void Channel::waiting(int64_t now_ms)
{
    parser_ = {};
    started_ms_ = now_ms;
    timed_out_ = false;
    state_.error = EnvironmentError::Waiting;
}

void Channel::fail(EnvironmentError error)
{
    state_.valid = false;
    state_.error = error;
    if (state_.consecutive_errors < UINT32_MAX) ++state_.consecutive_errors;
    if (errors_ < UINT32_MAX) ++errors_;
}

void Channel::transport_error(EnvironmentError error)
{
    parser_.discard_until_boundary();
    fail(error);
}

FrameResult Channel::push(uint8_t byte, int64_t now_ms)
{
    Sample sample;
    const auto result = parser_.push(byte, sample);
    switch (result) {
    case FrameResult::Pending: break;
    case FrameResult::Invalid: fail(EnvironmentError::InvalidFrame); break;
    case FrameResult::Overflow: fail(EnvironmentError::Overflow); break;
    case FrameResult::Sample:
        timed_out_ = false;
        state_.valid = true;
        state_.temperature_c = sample.temperature_tenths / 10.0f;
        state_.humidity_rh = sample.humidity_tenths / 10.0f;
        state_.raw_temperature = sample.temperature_tenths;
        state_.raw_humidity = sample.humidity_tenths;
        state_.sample_time_ms = now_ms;
        state_.consecutive_errors = 0;
        state_.error = EnvironmentError::None;
        break;
    }
    return result;
}

void Channel::tick(int64_t now_ms, int64_t stale_ms)
{
    const auto last = state_.sample_time_ms >= started_ms_ && state_.sample_time_ms >= 0
                    ? state_.sample_time_ms : started_ms_;
    if (last < 0 || timed_out_ ||
        (now_ms >= last && now_ms - last < stale_ms)) return;
    timed_out_ = true;
    fail(EnvironmentError::Stale);
}

}
