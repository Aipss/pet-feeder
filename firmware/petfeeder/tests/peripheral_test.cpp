#include "board.hpp"
#include "sht40.hpp"
#include "ssd1306.hpp"

#undef NDEBUG
#include <cassert>
#include <cmath>
#include <fstream>
#include <limits>
#include <string>

using namespace petfeeder;
using namespace petfeeder::peripheral;
using namespace petfeeder::system_state;

namespace {
constexpr auto sensor_addr = 0x44;
constexpr auto oled_addr = 0x3c;

std::array<uint8_t, 6> sample(uint16_t temperature, uint16_t humidity)
{
    const auto th = static_cast<uint8_t>(temperature >> 8);
    const auto tl = static_cast<uint8_t>(temperature);
    const auto hh = static_cast<uint8_t>(humidity >> 8);
    const auto hl = static_cast<uint8_t>(humidity);
    return {th, tl, crc8(th, tl), hh, hl, crc8(hh, hl)};
}

struct MockI2c {
    using Handle = int;
    using Device = int;

    Result create_result = Result::Ok;
    Result display_probe = Result::Ok;
    Result sensor_probe = Result::Ok;
    Result display_add = Result::Ok;
    Result write_result = Result::Ok;
    Result read_result = Result::Ok;
    Result frame_result = Result::Ok;
    unsigned creates = 0;
    unsigned destroys = 0;
    unsigned removes = 0;
    uint8_t bytes[32]{};
    std::size_t count = 0;
    unsigned frame_count = 0;
    std::array<uint8_t, 6> response = sample(26027, 33658);

    Result create(Handle &handle)
    {
        ++creates;
        if (create_result == Result::Ok) handle = 1;
        return create_result;
    }
    void destroy(Handle handle) { assert(handle == 1); ++destroys; }
    bool remove(Device device) { assert(device == sensor_addr || device == oled_addr); ++removes; return true; }
    Result probe(Handle handle, uint8_t address, int timeout)
    {
        assert(handle == 1 && timeout == 50);
        return address == sensor_addr ? sensor_probe : display_probe;
    }
    Result add(Handle handle, uint8_t address, Device &device)
    {
        assert(handle == 1);
        if (address == oled_addr && display_add != Result::Ok) return display_add;
        device = address;
        return Result::Ok;
    }
    Result write(Device device, const uint8_t *data, std::size_t size, int timeout)
    {
        assert((device == sensor_addr || device == oled_addr) && timeout == 50 && size <= sizeof(bytes));
        std::copy(data, data + size, bytes);
        count = size;
        return write_result;
    }
    Result read(Device device, uint8_t *data, std::size_t size, int timeout)
    {
        assert(device == sensor_addr && timeout == 50 && size == response.size());
        if (read_result == Result::Ok) std::copy(response.begin(), response.end(), data);
        return read_result;
    }
    Result write_frame(Device device, const uint8_t *, std::size_t size, int timeout)
    {
        assert(device == oled_addr && size == 1024 && timeout == 150);
        ++frame_count;
        return frame_result;
    }
};

void test_sensor()
{
    static_assert(crc8(0xbe, 0xef) == 0x92);
    EnvironmentState state;
    assert(!state.valid && state.error == EnvironmentError::Disabled);
    assert(decode_sht40(sample(32768, 32768), 100, state) == Result::Ok);
    assert(state.raw_temperature == 32768 && state.raw_humidity == 32768);
    assert(std::abs(state.temperature_c - 42.5f) < 0.01f);
    assert(std::abs(state.humidity_rh - 56.5f) < 0.01f);
    assert(decode_sht40(sample(0, 0), 200, state) == Result::Ok);
    assert(state.temperature_c == -45.0f && state.humidity_rh == 0.0f);
    assert(decode_sht40(sample(65535, 65535), 300, state) == Result::Ok);
    assert(state.temperature_c == 130.0f && state.humidity_rh == 100.0f);
    expire_environment(state, 6299, 6000);
    assert(state.valid);
    expire_environment(state, 6300, 6000);
    assert(!state.valid && state.error == EnvironmentError::Stale && state.temperature_c == 130.0f);

    MockI2c mock;
    Bus bus{mock, sensor_addr, 0};
    assert(bus.init() == Result::Ok && bus.connect(Slot::Sensor) == Result::Ok);
    assert(start_measurement(bus) == Result::Ok && mock.count == 1 && mock.bytes[0] == 0xfd);
    assert(finish_measurement(bus, 7000, state) == Result::Ok && state.valid);
    const auto good = state;
    for (auto index : {2, 5}) {
        mock.response[index] ^= 1;
        assert(finish_measurement(bus, 8000, state) == Result::Crc);
        assert(!state.valid && state.error == EnvironmentError::Crc);
        assert(state.sample_time_ms == good.sample_time_ms && state.temperature_c == good.temperature_c &&
               state.humidity_rh == good.humidity_rh);
        mock.response[index] ^= 1;
    }
    assert(state.consecutive_errors == 2);
    mock.read_result = Result::Timeout;
    assert(finish_measurement(bus, 9000, state) == Result::Timeout);
    assert(!state.valid && state.error == EnvironmentError::Timeout);
    mock.read_result = Result::Ok;
    assert(finish_measurement(bus, 10000, state) == Result::Ok && state.consecutive_errors == 0);
}

void test_bus_and_display()
{
    assert(!valid_address(0x07) && !valid_address(0x78) && !valid_address(0x88));
    assert(valid_address(0x08) && valid_address(0x77));
    MockI2c mock;
    {
        Bus conflict{mock, sensor_addr, sensor_addr};
        assert(conflict.init() == Result::InvalidAddress && mock.creates == 0);
        Bus shifted{mock, 0x88, 0};
        assert(shifted.init() == Result::InvalidAddress && mock.creates == 0);
    }
    {
        Bus bus{mock, sensor_addr, oled_addr};
        mock.create_result = Result::Bus;
        assert(bus.init() == Result::Bus);
        mock.create_result = Result::Ok;
        assert(bus.init() == Result::Ok && bus.init() == Result::Ok && mock.creates == 2);
        assert(bus.connect(Slot::Sensor) == Result::Ok);
        mock.display_probe = Result::NoDevice;
        assert(bus.connect(Slot::Display) == Result::NoDevice);
        EnvironmentState environment;
        assert(finish_measurement(bus, 100, environment) == Result::Ok && environment.valid);
        mock.display_probe = Result::Ok;
        mock.display_add = Result::Bus;
        assert(bus.connect(Slot::Display) == Result::Bus);
        assert(finish_measurement(bus, 101, environment) == Result::Ok);
        mock.display_add = Result::Ok;
        assert(bus.connect(Slot::Display) == Result::Ok);

        Ssd1306 oled{bus};
        Screen screen;
        mock.write_result = Result::Bus;
        mock.display_probe = Result::Timeout;
        assert(oled.init() == Result::Timeout);
        bus.disconnect(Slot::Display);
        assert(mock.removes == 1 && start_measurement(bus) == Result::Bus);
        mock.display_probe = mock.write_result = Result::Ok;
        assert(bus.connect(Slot::Display) == Result::Ok && oled.init() == Result::Ok);
        assert(mock.bytes[0] == 0x00 && mock.bytes[1] == 0xae);
        assert(oled.flush(screen) == Result::Ok && mock.frame_count == 1);
        constexpr uint8_t window[] = {0x00, 0x21, 0, 127, 0x22, 0, 7};
        assert(mock.count == sizeof(window) && std::equal(std::begin(window), std::end(window), mock.bytes));
        assert(oled.power(true) == Result::Ok && mock.bytes[1] == 0xaf);
        assert(oled.power(false) == Result::Ok && mock.bytes[1] == 0xae);
        mock.read_result = Result::Timeout;
        assert(finish_measurement(bus, 102, environment) == Result::Timeout && !environment.valid);
        assert(oled.flush(screen) == Result::Ok);
        mock.frame_result = Result::Timeout;
        assert(oled.flush(screen) == Result::Timeout);
    }
    assert(mock.destroys == 1 && mock.removes == 3);

    MockI2c partial;
    {
        Bus bus{partial, sensor_addr, oled_addr};
        assert(bus.init() == Result::Ok && bus.connect(Slot::Sensor) == Result::Ok);
        partial.display_add = Result::Bus;
        assert(bus.connect(Slot::Display) == Result::Bus);
    }
    assert(partial.removes == 1 && partial.destroys == 1);
}

bool pixel(const Screen &screen, int x, int y)
{
    return screen.buffer()[(y / 8) * Screen::width + x] & (1U << (y % 8));
}

void test_screen()
{
    static_assert(sizeof(Screen::Buffer) == 1024);
    Screen screen;
    screen.pixel(-1, 2);
    screen.pixel(128, 2);
    screen.pixel(3, 64);
    assert(screen.buffer() == Screen::Buffer{});
    screen.pixel(4, 9);
    assert(screen.buffer()[132] == 0x02);
    screen.line(-2, 63, 4);
    assert(pixel(screen, 0, 63) && pixel(screen, 1, 63) && !pixel(screen, 2, 63));
    screen.clear();
    screen.text(0, 0, "A");
    assert(screen.buffer()[0] == 0x7e && screen.buffer()[1] == 0x09 && screen.buffer()[5] == 0);
    screen.clear();
    screen.text(0, 0, "/_");
    assert(screen.buffer()[0] == 0x20 && screen.buffer()[6] == 0x40);
    screen.clear();
    screen.text(127, 63, std::string(5000, '-'));
    assert(screen.buffer() == Screen::Buffer{});
    screen.text(127, 63, std::string(5000, 'B'));
    assert(screen.buffer().back() == 0x80);

    screen.clear();
    std::array<uint8_t, 32> glyph{};
    glyph[1] = 0x04;
    glyph[16 + 13] = 0x80;
    screen.draw_glyph_16x16(5, 3, glyph);
    assert(pixel(screen, 6, 5) && pixel(screen, 18, 18));
    assert(!pixel(screen, 18, 5) && !pixel(screen, 6, 18));
    screen.clear();
    screen.draw_glyph_16x16(-12, -14, glyph);
    assert(pixel(screen, 1, 1));

    VisionSnapshot vision;
    WeightState weight;
    EnvironmentState env;
    auto lines = home_lines(vision, weight, env);
    assert(std::string(lines[0].data()) == "PET: UNKNOWN");
    assert(std::string(lines[1].data()) == "BOWL: OFF");
    assert(std::string(lines[3].data()) == "ENV: OFF");
    weight.bowl.error = WeightError::None;
    weight.hopper.error = WeightError::Stale;
    env.error = EnvironmentError::Stale;
    env.temperature_c = 24.5f;
    env.humidity_rh = 58.2f;
    lines = home_lines(vision, weight, env);
    assert(std::string(lines[1].data()) == "BOWL: UNCAL");
    assert(std::string(lines[2].data()) == "FOOD: STALE");
    assert(std::string(lines[3].data()) == "ENV: STALE");
    env.error = EnvironmentError::Crc;
    weight.hopper.error = WeightError::Timeout;
    lines = home_lines(vision, weight, env);
    assert(std::string(lines[2].data()) == "FOOD: ERR");
    assert(std::string(lines[3].data()) == "ENV: ERR");
    weight.bowl.calibrated = true;
    weight.bowl.weight_valid = true;
    weight.bowl.weight_g = -25.6f;
    weight.hopper.calibrated = true;
    weight.hopper.weight_valid = true;
    weight.hopper.weight_g = std::numeric_limits<float>::max();
    env.valid = true;
    vision.vision.valid = true;
    vision.vision.state = Presence::Absent;
    lines = home_lines(vision, weight, env);
    assert(std::string(lines[0].data()) == "PET: ABSENT");
    assert(std::string(lines[1].data()) == "BOWL: -25.6 g");
    assert(std::string(lines[2].data()) == "FOOD: OVR");
    assert(std::string(lines[3].data()) == "24.5 C  58.2 %");
    render_home(screen, lines);
    assert(pixel(screen, 127, 11) && pixel(screen, 0, 16));
}

void write_preview(const char *path)
{
    // Synthetic snapshots are confined to the host test.
    VisionSnapshot vision;
    vision.vision.valid = true;
    vision.vision.state = Presence::Present;
    WeightState weight;
    weight.bowl.calibrated = true;
    weight.bowl.weight_valid = true;
    weight.bowl.weight_g = 25.6f;
    weight.hopper.error = WeightError::None;
    EnvironmentState env;
    env.valid = true;
    env.temperature_c = 24.5f;
    env.humidity_rh = 58.2f;
    Screen screen;
    render_home(screen, home_lines(vision, weight, env));
    std::ofstream out(path);
    out << "P1\n" << Screen::width << ' ' << Screen::height << '\n';
    for (int y = 0; y < Screen::height; ++y) {
        for (int x = 0; x < Screen::width; ++x) {
            out << (pixel(screen, x, y) ? '0' : '1') << (x == Screen::width - 1 ? '\n' : ' ');
        }
    }
    out.close();
    assert(out);
}
}

int main(int argc, char **argv)
{
    test_sensor();
    test_bus_and_display();
    test_screen();
    if (argc == 2) write_preview(argv[1]);
}
