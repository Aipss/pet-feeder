#include "parser.hpp"

#include <cmath>
#include <cstdlib>
#include <iostream>
#include <string_view>

using namespace petfeeder::environment_uart;
using petfeeder::system_state::EnvironmentError;

#define CHECK(x) do { if (!(x)) { std::cerr << __LINE__ << ": " << #x << '\n'; std::exit(1); } } while (false)

namespace {
unsigned feed(Parser &parser, std::string_view input, Sample &sample,
              FrameResult expected_error = FrameResult::Pending)
{
    unsigned samples = 0, errors = 0;
    for (const auto byte : input) {
        const auto result = parser.push(byte, sample);
        if (result == FrameResult::Sample) ++samples;
        else if (result != FrameResult::Pending) {
            CHECK(result == expected_error);
            ++errors;
        }
    }
    CHECK(errors == (expected_error == FrameResult::Pending ? 0u : 1u));
    return samples;
}

void feed(Channel &channel, std::string_view input, int64_t time)
{
    for (const auto byte : input) channel.push(byte, time);
}

void protocol()
{
    Parser room, tank;
    Sample sample;
    CHECK(feed(room, "R:047.5RH 023.8C\r\n", sample) == 1);
    CHECK(sample.humidity_tenths == 475 && sample.temperature_tenths == 238);
    CHECK(feed(tank, "R:046.6RH 024.1C\r\n", sample) == 1);
    CHECK(sample.humidity_tenths == 466 && sample.temperature_tenths == 241);
    CHECK(feed(room, "R:082.2RH 026.0C\n", sample) == 1);
    CHECK(sample.humidity_tenths == 822 && sample.temperature_tenths == 260);
    CHECK(feed(room, "R:000.0RH 000.0C\r", sample) == 1);
    CHECK(sample.humidity_tenths == 0);
    CHECK(feed(room, "R:100.0RH 999.9C\r", sample) == 1);
    CHECK(sample.humidity_tenths == 1000 && sample.temperature_tenths == 9999);
    CHECK(feed(room, "\n\r\nR:047.", sample) == 0);
    CHECK(room.partial_length() == 6);
    CHECK(feed(room, "5RH 023.8C", sample) == 0);
    CHECK(feed(room, "\r", sample) == 1);
    CHECK(room.partial_length() == 0);
    CHECK(feed(room, "\nR:047.5RH 023.8C\r\nR:046.6RH 024.1C\r\n", sample) == 2);

    for (const auto invalid : {"X:047.5RH 023.8C\n", "R:047,5RH 023.8C\n",
                               "R:047.5RH -23.8C\n", "R:100.1RH 023.8C\n",
                               "R:047.5 023.8C\n", "R:047.5RH 023.8X\n"}) {
        CHECK(feed(room, invalid, sample, FrameResult::Invalid) == 0);
    }
    CHECK(feed(room, "R:047.5RH 023.8C;", sample, FrameResult::Overflow) == 0);
    CHECK(feed(room, "long noisy data without a boundary", sample) == 0);
    CHECK(feed(room, "\r\nR:047.5RH 023.8C\r\n", sample) == 1);
}

void independent_states()
{
    Channel room, tank;
    room.waiting(0);
    tank.waiting(0);
    feed(room, "R:047.5RH 023.8C\r\n", 100);
    feed(tank, "R:046.6RH 024.1C\r\n", 200);
    CHECK(room.state().valid && tank.state().valid);
    CHECK(std::abs(room.state().humidity_rh - 47.5f) < 0.001f);
    CHECK(std::abs(tank.state().temperature_c - 24.1f) < 0.001f);
    feed(room, "bad\r\n", 300);
    feed(room, "bad\n", 301);
    CHECK(!room.state().valid && room.state().error == EnvironmentError::InvalidFrame);
    CHECK(room.state().consecutive_errors == 2 && tank.state().valid);
    feed(room, "R:082.2RH 026.0C\r\n", 400);
    CHECK(room.state().valid && room.state().consecutive_errors == 0);
    CHECK(room.errors() == 2 && room.state().sample_time_ms == 400);
    room.tick(3899, 3500);
    CHECK(room.state().valid);
    feed(tank, "R:046.6RH 024.1C\r\n", 1500);
    room.tick(3900, 3500);
    tank.tick(3900, 3500);
    CHECK(!room.state().valid && room.state().error == EnvironmentError::Stale);
    CHECK(room.state().consecutive_errors == 1 && tank.state().valid);
    room.tick(3901, 3500);
    CHECK(room.state().consecutive_errors == 1);
    room.transport_error(EnvironmentError::Overflow);
    feed(room, "possible truncated frame\r\nR:047.5RH 023.8C\r\n", 4000);
    CHECK(room.state().valid && room.state().consecutive_errors == 0);
    auto copy = tank.state();
    petfeeder::system_state::expire_environment(copy, 5000, 3500);
    CHECK(!copy.valid && tank.state().valid);
    Channel silent;
    silent.waiting(10);
    silent.tick(3510, 3500);
    CHECK(silent.state().error == EnvironmentError::Stale);
}
}

int main()
{
    protocol();
    independent_states();
}
