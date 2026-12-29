#pragma once

#include "bus.hpp"
#include "screen.hpp"

namespace petfeeder::peripheral {

template <class BusType>
class Ssd1309 {
public:
    explicit Ssd1309(BusType &bus) : bus_(bus) {}

    Result init()
    {
        // Solomon Systech SSD1309 Rev 1.1, tables 9-1 through 9-5.
        // Leave the panel off until GDDRAM has been initialized.
        constexpr uint8_t setup[] = {
            0x00, 0xae, 0xd5, 0x70, 0xa8, 0x3f, 0xd3, 0x00, 0x40,
            0x20, 0x02, 0xa1, 0xc8, 0xda, 0x12, 0x81, 0x40,
            0xd9, 0x22, 0xdb, 0x34, 0xa4, 0xa6, 0x2e,
        };
        return bus_.write_oled(setup, sizeof(setup), false);
    }

    Result power(bool on)
    {
        const uint8_t command[] = {0x00, static_cast<uint8_t>(on ? 0xaf : 0xae)};
        return bus_.write_oled(command, sizeof(command), false);
    }

    Result flush(const Screen &screen)
    {
        for (unsigned page = 0; page < Screen::height / 8; ++page) {
            const uint8_t command[] = {0x00, static_cast<uint8_t>(0xb0 + page), 0x00, 0x10};
            auto result = bus_.write_oled(command, sizeof(command), false);
            if (result != Result::Ok) return result;
            result = bus_.write_oled(screen.buffer().data() + page * Screen::width, Screen::width, true);
            if (result != Result::Ok) return result;
        }
        return Result::Ok;
    }

private:
    BusType &bus_;
};
}
