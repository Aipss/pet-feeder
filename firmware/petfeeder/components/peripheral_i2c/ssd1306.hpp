#pragma once

#include "bus.hpp"
#include "screen.hpp"

namespace petfeeder::peripheral {

template <class BusType>
class Ssd1306 {
public:
    explicit Ssd1306(BusType &bus) : bus_(bus) {}

    Result init()
    {
        // 128x64 module with on-board charge pump, normal display, horizontal mode.
        constexpr uint8_t setup[] = {
            0x00, 0xae, 0xd5, 0x80, 0xa8, 63, 0xd3, 0, 0x40, 0x8d, 0x14,
            0x20, 0, 0xa1, 0xc8, 0xda, 0x12, 0x81, 0x7f, 0xd9, 0xf1,
            0xdb, 0x40, 0xa4, 0xa6, 0x2e,
        };
        return bus_.write(Slot::Display, setup, sizeof(setup));
    }

    Result power(bool on)
    {
        const uint8_t command[] = {0x00, static_cast<uint8_t>(on ? 0xaf : 0xae)};
        return bus_.write(Slot::Display, command, sizeof(command));
    }

    Result flush(const Screen &screen)
    {
        constexpr uint8_t window[] = {0x00, 0x21, 0, Screen::width - 1,
                                     0x22, 0, Screen::height / 8 - 1};
        const auto result = bus_.write(Slot::Display, window, sizeof(window));
        const auto &buffer = screen.buffer();
        return result == Result::Ok ? bus_.write_frame(buffer.data(), buffer.size()) : result;
    }

private:
    BusType &bus_;
};
}
