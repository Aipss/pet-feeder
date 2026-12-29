#pragma once

#include "environment_state.hpp"
#include <array>

namespace petfeeder::environment_uart {

struct Sample {
    uint16_t humidity_tenths = 0;
    uint16_t temperature_tenths = 0;
};

enum class FrameResult { Pending, Sample, Invalid, Overflow };

class Parser {
public:
    FrameResult push(uint8_t byte, Sample &sample);
    void discard_until_boundary();
    std::size_t partial_length() const { return used_; }

private:
    std::array<uint8_t, 16> frame_{};
    std::size_t used_ = 0;
    bool discarding_ = false;
};

class Channel {
public:
    void waiting(int64_t now_ms);
    FrameResult push(uint8_t byte, int64_t now_ms);
    std::size_t partial_length() const { return parser_.partial_length(); }
    void transport_error(system_state::EnvironmentError error);
    void tick(int64_t now_ms, int64_t stale_ms);
    const system_state::EnvironmentState &state() const { return state_; }
    uint32_t errors() const { return errors_; }

private:
    void fail(system_state::EnvironmentError error);
    Parser parser_;
    system_state::EnvironmentState state_;
    int64_t started_ms_ = -1;
    uint32_t errors_ = 0;
    bool timed_out_ = false;
};

}
