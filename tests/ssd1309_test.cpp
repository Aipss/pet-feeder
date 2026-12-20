#include <fstream>
#include "board.hpp"
#include "oled_pages.hpp"
#include "ssd1309.hpp"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <vector>

using namespace petfeeder::peripheral;
namespace board = petfeeder::board;

#define CHECK(expr) do { if (!(expr)) { std::fprintf(stderr, "line %d: %s\n", __LINE__, #expr); std::exit(1); } } while (false)

static_assert(board::validate_gpio(board::carrier_v14, {true}, true, true) == board::ResourceError::None);
static_assert(board::validate_gpio(board::carrier_v14, {false, true}, true, true) == board::ResourceError::ReservedPin);
static_assert(board::validate_gpio(board::carrier_v14, {false, false, false, true}, true, true) ==
              board::ResourceError::ReservedPin);

struct Transfer {
    bool pixels;
    std::vector<uint8_t> bytes;
};

struct Backend {
    using Handle = int;
    using Device = int;
    Result first = Result::Ok;
    Result second = Result::NoDevice;
    Result write_result = Result::Ok;
    bool idle_high = true;
    std::vector<uint8_t> probes;
    std::vector<Transfer> writes;
    unsigned additions = 0;
    unsigned removals = 0;

    Result create(Handle &handle) { handle = 1; return Result::Ok; }
    void destroy(Handle) {}
    bool remove(Device) { ++removals; return true; }
    bool lines_high() const { return idle_high; }

    Result probe(Handle, uint8_t address, int timeout)
    {
        CHECK(timeout == 50);
        CHECK(address == 0x3c || address == 0x3d);
        probes.push_back(address);
        return address == 0x3c ? first : second;
    }

    Result add(Handle, uint8_t address, Device &device)
    {
        ++additions;
        device = address;
        return Result::Ok;
    }

    Result write(Device, const uint8_t *data, std::size_t size, int timeout)
    {
        CHECK(timeout == 40);
        writes.push_back({false, {data, data + size}});
        return write_result;
    }

    Result write_frame(Device, const uint8_t *data, std::size_t size, int timeout)
    {
        CHECK(timeout == 40 && size == 128);
        writes.push_back({true, {data, data + size}});
        return write_result;
    }
};

void test_address_and_io()
{
    Backend io;
    Bus bus{io, 0, 0};
    CHECK(bus.init() == Result::Ok);
    CHECK(bus.connect_single_oled() == Result::Ok && bus.display_address() == 0x3c);
    CHECK(io.probes == (std::vector<uint8_t>{0x3c, 0x3d}));
    CHECK(bus.connect_single_oled() == Result::Bus && io.additions == 1);
    Ssd1309 oled{bus};
    CHECK(oled.init() == Result::Ok);
    const auto &init = io.writes.front().bytes;
    const std::vector<uint8_t> page_mode{0x20, 0x02};
    CHECK(init.front() == 0x00 && init[1] == 0xae);
    CHECK(std::find(init.begin(), init.end(), 0x8d) == init.end());
    CHECK(std::search(init.begin(), init.end(), page_mode.begin(), page_mode.end()) != init.end());
    Screen screen;
    for (int page = 0; page < 8; ++page) screen.pixel(page, page * 8);
    io.writes.clear();
    CHECK(oled.flush(screen) == Result::Ok && io.writes.size() == 16);
    for (unsigned page = 0; page < 8; ++page) {
        CHECK(!io.writes[page * 2].pixels);
        CHECK(io.writes[page * 2].bytes == (std::vector<uint8_t>{0, uint8_t(0xb0 + page), 0, 0x10}));
        const auto &data = io.writes[page * 2 + 1];
        CHECK(data.pixels && data.bytes.size() == 128 && data.bytes[page] == 1);
    }
    CHECK(io.probes.size() == 2);
    CHECK(oled.power(false) == Result::Ok && io.writes.back().bytes.back() == 0xae);
    CHECK(oled.power(true) == Result::Ok && io.writes.back().bytes.back() == 0xaf);

    io.writes.clear();
    io.write_result = Result::NoDevice;
    CHECK(oled.flush(screen) == Result::WriteFailed && io.writes.size() == 1);
    io.write_result = Result::Timeout;
    CHECK(oled.flush(screen) == Result::Timeout);
    io.idle_high = false;
    CHECK(oled.flush(screen) == Result::LinesLow);
    bus.disconnect(Slot::Display);
    CHECK(io.removals == 1 && oled.flush(screen) == Result::NoDevice);
    io.first = Result::NoDevice;
    io.second = Result::Ok;
    CHECK(bus.connect_single_oled() == Result::Ok && bus.display_address() == 0x3d);
    bus.disconnect(Slot::Display);
    io.first = Result::Ok;
    CHECK(bus.connect_single_oled() == Result::AddressConflict);
    io.first = Result::NoDevice;
    io.second = Result::NoDevice;
    CHECK(bus.connect_single_oled() == Result::NoDevice);
    io.second = Result::Timeout;
    CHECK(bus.connect_single_oled() == Result::Timeout);
    io.first = Result::LinesLow;
    CHECK(bus.connect_single_oled() == Result::LinesLow);
    CHECK(io.additions == 2);
}

bool pixel(const Screen &screen, int x, int y)
{
    return (screen.buffer()[(y / 8) * 128 + x] & (1U << (y % 8))) != 0;
}

void test_rendering()
{
    Screen screen;
    constexpr int cols[] = {2, 124, 125, 3};
    constexpr int rows[] = {3, 2, 60, 61};
    for (unsigned r = 0; r < 4; ++r) {
        const auto rotation = static_cast<Rotation>(r);
        screen.rotate(rotation);
        CHECK(screen.logical_width() == (r % 2 ? 64 : 128));
        CHECK(screen.logical_height() == (r % 2 ? 128 : 64));
        screen.clear();
        screen.pixel(-1, 0);
        screen.pixel(0, -1);
        screen.pixel(screen.logical_width(), 0);
        screen.pixel(0, screen.logical_height());
        CHECK(std::all_of(screen.buffer().begin(), screen.buffer().end(), [](auto byte) { return !byte; }));
        screen.pixel(2, 3);
        CHECK(pixel(screen, cols[r], rows[r]));
        render_pattern(screen, Pattern::Orientation, rotation);
        CHECK(pixel(screen, 0, 0) && pixel(screen, 127, 63));
    }

    screen.rotate(Rotation::Deg0);
    screen.clear();
    std::array<uint8_t, 32> glyph{};
    glyph[1] = 0x80;
    glyph[18] = 0x01;
    screen.draw_glyph_16x16(10, 10, glyph);
    CHECK(pixel(screen, 11, 17) && pixel(screen, 12, 18));
    CHECK(!pixel(screen, 11, 10) && !pixel(screen, 12, 25));

    render_dashboard(screen, {});
    Screen expected;
    expected.text(2, 17, "---g");
    expected.text(66, 17, "---g");
    for (int y = 17; y < 24; ++y) {
        for (int x = 0; x < 128; ++x) CHECK(pixel(screen, x, y) == pixel(expected, x, y));
    }
    expected.clear();
    expected.text(32, 34, "--.-C");
    expected.text(96, 34, "--.-%");
    for (int y = 34; y < 41; ++y) {
        for (int x : {32, 96}) {
            for (int col = x; col < x + 30; ++col) CHECK(pixel(screen, col, y) == pixel(expected, col, y));
        }
    }
    const auto home = screen.buffer();
    render_dashboard(screen, {false, NetworkView::Fault});
    CHECK(home != screen.buffer());
    render_pattern(screen, Pattern::Chinese, Rotation::Deg0);
    CHECK(std::count_if(screen.buffer().begin(), screen.buffer().end(), [](auto byte) { return byte; }) > 250);
    render_pattern(screen, Pattern::Checker, Rotation::Deg0);
    CHECK(pixel(screen, 0, 0) && !pixel(screen, 8, 0) && pixel(screen, 8, 8));
    render_pattern(screen, Pattern::White, Rotation::Deg0);
    CHECK(std::all_of(screen.buffer().begin(), screen.buffer().end(), [](auto byte) { return byte == 255; }));
    render_pattern(screen, Pattern::Black, Rotation::Deg0);
    CHECK(std::all_of(screen.buffer().begin(), screen.buffer().end(), [](auto byte) { return byte == 0; }));
}

void test_schedule()
{
    RefreshSchedule schedule;
    CHECK(schedule.due(0));
    schedule.refreshed(110);
    CHECK(!schedule.due(1109) && schedule.due(1110));
    schedule.failed(1200);
    CHECK(!schedule.due(4199) && schedule.due(4200));
    schedule.refreshed(4400);
    for (int i = 0; i < 4; ++i) {
        const auto now = 6000 + 3000 * i;
        CHECK(schedule.due(now));
        schedule.failed(now);
    }
    CHECK(schedule.exhausted() && !schedule.due(100000));

    RefreshSchedule deploy_schedule{false};
    for (int i = 0; i < 8; ++i) {
        const int64_t now = 3000 * i;
        CHECK(!deploy_schedule.exhausted() && deploy_schedule.due(now));
        deploy_schedule.failed(now);
        CHECK(!deploy_schedule.due(now + 2999));
    }
    CHECK(deploy_schedule.due(24000));
    deploy_schedule.refreshed(24000);
    CHECK(deploy_schedule.due(25000));
}

void test_dual_dashboard(const char *preview)
{
    petfeeder::system_state::WeightState weights;
    petfeeder::system_state::EnvironmentPairState env;
    Screen screen, expected;
    env.tank.valid = true;
    env.tank.temperature_c = 24.1f;
    env.tank.humidity_rh = 46.6f;
    auto page = dual_dashboard(weights, env, true, false, false);
    CHECK(std::string_view(page.hopper.weight.data()) == "--.-g");
    CHECK(std::string_view(page.hopper.temperature.data()) == "24.1C");
    CHECK(std::string_view(page.hopper.humidity.data()) == "46.6%");
    CHECK(std::string_view(page.bowl.temperature.data()) == "--.-C");
    weights.hopper.raw_valid = weights.hopper.weight_valid = true;
    weights.hopper.weight_g = 123.4f;
    CHECK(std::string_view(dual_dashboard(weights, env, true, false, false).hopper.weight.data()) == "--.-g");
    weights.hopper.calibrated = true;
    CHECK(std::string_view(dual_dashboard(weights, env, true, false, false).hopper.weight.data()) == "123.4g");
    weights.hopper.weight_g = 1e30f;
    CHECK(std::string_view(dual_dashboard(weights, env, true, false, false).hopper.weight.data()) == "--.-g");
    render_dual_dashboard(screen, page);
    for (int x = 0; x < 128; ++x) CHECK(pixel(screen, x, 52));
    for (int y = 0; y < 52; ++y) CHECK(pixel(screen, 63, y));
    for (int left : {0, 64}) {
        int title_pixels = 0;
        for (int y = 0; y < 16; ++y)
            for (int x = left + 1; x < left + 62; ++x) title_pixels += pixel(screen, x, y);
        CHECK(title_pixels > 0);
    }
    expected.text(1, 55, "V:OK");
    expected.text(40, 55, "N:OFF");
    expected.text(83, 55, "F:LOCK");
    for (int y = 54; y < 64; ++y)
        for (int x = 0; x < 128; ++x) CHECK(pixel(screen, x, y) == pixel(expected, x, y));
    env.room.valid = true;
    env.room.temperature_c = 23.8f;
    env.room.humidity_rh = 47.5f;
    auto recovered = dual_dashboard(weights, env, true, false, false);
    CHECK(recovered.hopper == page.hopper);
    CHECK(std::string_view(recovered.bowl.temperature.data()) == "23.8C");
    if (preview) {
        render_dual_dashboard(screen, recovered);
        std::ofstream file(preview, std::ios::binary);
        file << "P5\n128 64\n255\n";
        for (int y = 0; y < 64; ++y)
            for (int x = 0; x < 128; ++x) file.put(pixel(screen, x, y) ? char(255) : char(0));
        CHECK(file.good());
    }
}

int main(int argc, char **argv)
{
    test_address_and_io();
    test_rendering();
    test_schedule();
    test_dual_dashboard(argc > 1 ? argv[1] : nullptr);
}
