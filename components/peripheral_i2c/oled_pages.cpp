#include "oled_pages.hpp"

#include <cmath>
#include <cstdio>

namespace petfeeder::peripheral {
namespace {

struct ChineseGlyph {
    char32_t codepoint;
    std::array<uint8_t, 32> pixels;
};

#include "oled_glyphs.inc"

void chinese(Screen &screen, int x, int y, std::u32string_view text)
{
    for (const auto codepoint : text) {
        for (const auto &glyph : chinese_glyphs) {
            if (glyph.codepoint == codepoint) {
                screen.draw_glyph_16x16(x, y, glyph.pixels);
                break;
            }
        }
        x += 16;
    }
}

void outline(Screen &screen)
{
    const int right = screen.logical_width() - 1;
    const int bottom = screen.logical_height() - 1;
    screen.line(0, 0, right + 1);
    screen.line(0, bottom, right + 1);
    for (int y = 1; y < bottom; ++y) {
        screen.pixel(0, y);
        screen.pixel(right, y);
    }
    screen.line(3, 3, 3);
    screen.line(right - 6, 3, 4);
    screen.line(3, bottom - 3, 5);
    screen.line(right - 8, bottom - 3, 6);
    for (int x = 0; x <= right; ++x) screen.pixel(x, x * bottom / right);
}

const char *network_label(NetworkView network)
{
    switch (network) {
    case NetworkView::Off: return "NET OFF";
    case NetworkView::Connecting: return "NET WAIT";
    case NetworkView::Online: return "NET UP";
    case NetworkView::Fault: return "NET ERR";
    }
    return "NET ERR";
}

}

void render_dashboard(Screen &screen, Dashboard state)
{
    screen.clear();
    const bool portrait = screen.logical_width() == 64;
    if (state.oled_recovered || state.network == NetworkView::Fault) {
        chinese(screen, 0, 0, U"故障");
        screen.text(0, 20, state.oled_recovered ? "OLED RETRY" : "NET ERR");
        screen.text(0, 31, "FEED LOCK");
        return;
    }
    chinese(screen, 0, 0, U"粮仓余量");
    screen.text(2, 17, "---g");
    const int bowl_x = portrait ? 0 : 64;
    const int bowl_y = portrait ? 28 : 0;
    chinese(screen, bowl_x, bowl_y, U"猫碗余量");
    screen.text(bowl_x + 2, bowl_y + 17, "---g");
    const int env_y = portrait ? 55 : 29;
    const int humidity_x = portrait ? 0 : 64;
    const int humidity_y = portrait ? 74 : env_y;
    chinese(screen, 0, env_y, U"温度");
    screen.text(32, env_y + 5, "--.-C");
    chinese(screen, humidity_x, humidity_y, U"湿度");
    screen.text(humidity_x + 32, humidity_y + 5, "--.-%");
    if (portrait) {
        screen.text(0, 94, state.vision_valid ? "VISION OK" : "VIS WAIT");
        screen.text(0, 105, network_label(state.network));
        screen.text(0, 117, "FEED LOCK");
    } else {
        screen.text(0, 46, state.vision_valid ? "VISION OK" : "VISION WAIT");
        screen.text(68, 46, network_label(state.network));
        screen.text(0, 56, "FEED LOCK");
    }
}

namespace {
DashboardColumn::Value field(float value, bool valid, char unit, std::size_t max_chars)
{
    DashboardColumn::Value text{};
    if (valid && std::isfinite(value)) {
        const int size = std::snprintf(text.data(), text.size(), "%.1f%c", static_cast<double>(value), unit);
        if (size > 0 && static_cast<std::size_t>(size) <= max_chars) return text;
        text = {};
    }
    std::snprintf(text.data(), text.size(), "--.-%c", unit);
    return text;
}

DashboardColumn column(const system_state::WeightChannelState &weight,
                       const system_state::EnvironmentState &environment)
{
    return {field(weight.weight_g, weight.raw_valid && weight.calibrated && weight.weight_valid, 'g', 10),
            field(environment.temperature_c, environment.valid, 'C', 9),
            field(environment.humidity_rh, environment.valid, '%', 10)};
}

void draw_column(Screen &screen, int x, std::u32string_view title, const DashboardColumn &values)
{
    chinese(screen, x + 15, 0, title);
    screen.text(x + 1, 18, values.weight.data());
    const std::string_view temperature(values.temperature.data());
    screen.text(x + 1, 29, temperature.substr(0, temperature.size() - 1));
    const int degree = x + 1 + 6 * static_cast<int>(temperature.size() - 1);
    screen.line(degree + 1, 29, 2);
    screen.line(degree + 1, 31, 2);
    screen.pixel(degree, 30);
    screen.pixel(degree + 3, 30);
    screen.text(degree + 5, 29, "C");
    screen.text(x + 1, 41, values.humidity.data());
}
}

DualDashboard dual_dashboard(const system_state::WeightState &weight,
                             const system_state::EnvironmentPairState &environment,
                             bool vision, bool network, bool feeding_ready)
{
    return {column(weight.hopper, environment.tank), column(weight.bowl, environment.room),
            vision, network, feeding_ready};
}

void render_dual_dashboard(Screen &screen, const DualDashboard &state)
{
    if (screen.logical_width() < 128) screen.rotate(Rotation::Deg0);
    screen.clear();
    draw_column(screen, 0, U"粮仓", state.hopper);
    draw_column(screen, 64, U"猫碗", state.bowl);
    for (int y = 0; y < 52; ++y) screen.pixel(63, y);
    screen.line(0, 52, 128);
    screen.text(1, 55, state.vision ? "V:OK" : "V:ERR");
    screen.text(40, 55, state.network ? "N:ON" : "N:OFF");
    screen.text(83, 55, state.feeding_ready ? "F:READY" : "F:LOCK");
}

void render_pattern(Screen &screen, Pattern pattern, Rotation rotation)
{
    screen.rotate(rotation);
    screen.clear();
    switch (pattern) {
    case Pattern::Black: break;
    case Pattern::White: screen.fill(); break;
    case Pattern::Corners: outline(screen); break;
    case Pattern::Checker:
        for (int y = 0; y < screen.logical_height(); ++y) {
            for (int x = 0; x < screen.logical_width(); ++x) {
                if ((x / 8 + y / 8) % 2 == 0) screen.pixel(x, y);
            }
        }
        break;
    case Pattern::Ascii:
        screen.text(2, 3, "ASCII AaZz");
        screen.text(2, 16, "0123456789");
        screen.text(2, 29, "!?#.-+ %");
        break;
    case Pattern::Chinese:
        chinese(screen, 0, 0, U"粮仓余量猫碗余量");
        chinese(screen, 0, 16, U"室内温度湿度");
        chinese(screen, 0, 32, U"故障未校准无效");
        break;
    case Pattern::Orientation: {
        outline(screen);
        constexpr const char *labels[] = {"0 deg", "90 deg", "180 deg", "270 deg"};
        screen.text(8, 6, labels[static_cast<unsigned>(rotation)]);
        screen.text(8, 17, "TOP ->");
        break;
    }
    }
}

}
