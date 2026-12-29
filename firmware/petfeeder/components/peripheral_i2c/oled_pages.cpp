#include <algorithm>
#include <ctime>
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
DashboardColumn::Value field(float value, bool valid, char unit)
{
    DashboardColumn::Value out{};
    const bool temp = unit == 'C';
    if (!valid || !std::isfinite(value) ||
        (temp && (value < -99.9f || value > 999.9f)) ||
        (unit == '%' && (value < 0 || value > 100)) ||
        (unit == 'g' && (value < -9999 || value > 99999))) {
        const char *missing = temp ? "--.-C" : unit == '%' ? "--%" : "---g";
        std::copy_n(missing, std::char_traits<char>::length(missing), out.begin());
        return out;
    }
    int n = static_cast<int>(std::round(value * (temp ? 10 : 1)));
    const bool negative = n < 0;
    if (negative) n = -n;
    int i = 0;
    out[i++] = unit;
    if (temp) {
        out[i++] = '0' + n % 10;
        out[i++] = '.';
        n /= 10;
    }
    do {
        out[i++] = '0' + n % 10;
        n /= 10;
    } while (n && i < 6);
    if (negative && i < 6) out[i++] = '-';
    std::reverse(out.begin(), out.begin() + i);
    return out;
}

DashboardColumn column(const system_state::WeightChannelState &weight,
                       const system_state::EnvironmentState &environment)
{
    return {field(weight.weight_g, weight.raw_valid && weight.calibrated && weight.weight_valid, 'g'),
            field(environment.temperature_c, environment.valid, 'C'),
            field(environment.humidity_rh, environment.valid, '%')};
}

void draw_column(Screen &screen, int x, std::u32string_view title, const DashboardColumn &values)
{
    chinese(screen, x + 15, 0, title);
    std::string_view mass(values.weight.data());
    mass.remove_suffix(1);
    const int width = 11 * static_cast<int>(mass.size()) - 1;
    const int start = x + (63 - width - 7) / 2;
    screen.large(start, 17, mass);
    screen.text(start + width + 2, 24, "g");
    screen.text(x + 6, 32, "TEMP");
    screen.text(x + 44, 32, "RH");
    std::string_view t(values.temperature.data());
    t.remove_suffix(1);
    int pos = x + (36 - (6 * static_cast<int>(t.size()) + 6)) / 2;
    for (char c : t) {
        if (c == '.') {
            screen.line(pos, 45, 2);
            screen.line(pos, 46, 2);
            pos += 3;
        } else {
            screen.text(pos, 40, {&c, 1});
            pos += 6;
        }
    }
    screen.line(pos, 40, 3);
    screen.pixel(pos, 41);
    screen.pixel(pos + 2, 41);
    screen.line(pos, 42, 3);
    screen.text(pos + 4, 40, "C");
    const std::string_view rh(values.humidity.data());
    screen.text(x + 50 - 3 * static_cast<int>(rh.size()), 40, rh);
}

// Hand-drawn 7x7 上、下、次. Each row uses bits 6..0.
void event(Screen &s, int y, bool previous, const char *value)
{
    static constexpr uint8_t rows[][7] = {
        {8,8,15,8,8,8,127}, {127,8,12,10,9,8,8}, {72,40,15,20,36,74,17}
    };
    for (int i = 0; i < 2; ++i)
        for (int r = 0; r < 7; ++r)
            for (int c = 0; c < 7; ++c)
                if (rows[i ? 2 : previous ? 0 : 1][r] & (64 >> c))
                    s.pixel(50 + 8*i + c, y + r);
    s.text(66, y, ":");
    s.text(71, y, value);
}
}

void set_clock(DualDashboard &page, const time_service::TimeState &time, int offset_minutes)
{
    page.clock = {"--:--"};
    page.date = {"--/--/--"};
    if (!time.utc_valid || time.phase != time_service::Phase::Synced ||
        time.utc_seconds < 0 || time.utc_seconds > 4102444799LL) return;
    const time_t local = time.utc_seconds + 60LL * offset_minutes;
    std::tm parts{};
    if (!gmtime_r(&local, &parts)) return;
    auto two = [](char *p, int n) { p[0] = '0' + n / 10; p[1] = '0' + n % 10; };
    two(page.clock.data(), parts.tm_hour);
    two(page.clock.data()+3, parts.tm_min);
    two(page.date.data(), parts.tm_year % 100);
    two(page.date.data()+3, parts.tm_mon+1);
    two(page.date.data()+6, parts.tm_mday);
}

DualDashboard dual_dashboard(const system_state::WeightState &weight,
                             const system_state::EnvironmentPairState &environment,
                             const system_state::VisionSnapshot &vision, char network, bool feeding_ready)
{
    return {column(weight.hopper, environment.tank), column(weight.bowl, environment.room),
            vision.vision.valid ? '+' : vision.vision.has_frame ? '-' : '?', network, feeding_ready};
}

void render_dual_dashboard(Screen &screen, const DualDashboard &state)
{
    if (screen.logical_width() < 128) screen.rotate(Rotation::Deg0);
    screen.clear();
    draw_column(screen, 0, U"粮仓", state.hopper);
    draw_column(screen, 64, U"猫碗", state.bowl);
    for (int y = 0; y < 48; ++y) screen.pixel(63, y);
    screen.line(0, 48, 128);
    screen.text(9, 49, state.clock.data());
    screen.text(0, 57, state.date.data());
    event(screen, 49, true, state.last.data());
    event(screen, 57, false, state.next.data());
    const char status[] = {'V', state.vision, ' ', 'N', state.network, 0};
    screen.text(95, 49, status);
    screen.text(92, 57, state.feeding_ready ? "F:OPEN" : "F:LOCK");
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
