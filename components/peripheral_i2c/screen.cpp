#include <cstdlib>
#include "screen.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>

namespace petfeeder::peripheral {
namespace {
using Glyph = std::array<uint8_t, 5>;
// Column-major 5x7 printable ASCII glyphs.
constexpr Glyph digits[] = {
    {0x3e,0x51,0x49,0x45,0x3e}, {0,0x42,0x7f,0x40,0}, {0x42,0x61,0x51,0x49,0x46},
    {0x21,0x41,0x45,0x4b,0x31}, {0x18,0x14,0x12,0x7f,0x10}, {0x27,0x45,0x45,0x45,0x39},
    {0x3c,0x4a,0x49,0x49,0x30}, {1,0x71,9,5,3}, {0x36,0x49,0x49,0x49,0x36},
    {6,0x49,0x49,0x29,0x1e}
};
constexpr Glyph letters[] = {
    {0x7e,9,9,9,0x7e}, {0x7f,0x49,0x49,0x49,0x36}, {0x3e,0x41,0x41,0x41,0x22},
    {0x7f,0x41,0x41,0x22,0x1c}, {0x7f,0x49,0x49,0x49,0x41}, {0x7f,9,9,9,1},
    {0x3e,0x41,0x49,0x49,0x7a}, {0x7f,8,8,8,0x7f}, {0,0x41,0x7f,0x41,0},
    {0x20,0x40,0x41,0x3f,1}, {0x7f,8,0x14,0x22,0x41}, {0x7f,0x40,0x40,0x40,0x40},
    {0x7f,2,0x0c,2,0x7f}, {0x7f,4,8,0x10,0x7f}, {0x3e,0x41,0x41,0x41,0x3e},
    {0x7f,9,9,9,6}, {0x3e,0x41,0x51,0x21,0x5e}, {0x7f,9,0x19,0x29,0x46},
    {0x46,0x49,0x49,0x49,0x31}, {1,1,0x7f,1,1}, {0x3f,0x40,0x40,0x40,0x3f},
    {0x1f,0x20,0x40,0x20,0x1f}, {0x3f,0x40,0x38,0x40,0x3f}, {0x63,0x14,8,0x14,0x63},
    {7,8,0x70,8,7}, {0x61,0x51,0x49,0x45,0x43}
};
constexpr Glyph lower[] = {
    {0x20,0x54,0x54,0x54,0x78}, {0x7f,0x48,0x44,0x44,0x38}, {0x38,0x44,0x44,0x44,0x20},
    {0x38,0x44,0x44,0x48,0x7f}, {0x38,0x54,0x54,0x54,0x18}, {8,0x7e,9,1,2},
    {0x0c,0x52,0x52,0x52,0x3e}, {0x7f,8,4,4,0x78}, {0,0x44,0x7d,0x40,0},
    {0x20,0x40,0x44,0x3d,0}, {0x7f,0x10,0x28,0x44,0}, {0,0x41,0x7f,0x40,0},
    {0x7c,4,0x18,4,0x78}, {0x7c,8,4,4,0x78}, {0x38,0x44,0x44,0x44,0x38},
    {0x7c,0x14,0x14,0x14,8}, {8,0x14,0x14,0x18,0x7c}, {0x7c,8,4,4,8},
    {0x48,0x54,0x54,0x54,0x20}, {4,0x3f,0x44,0x40,0x20}, {0x3c,0x40,0x40,0x20,0x7c},
    {0x1c,0x20,0x40,0x20,0x1c}, {0x3c,0x40,0x30,0x40,0x3c}, {0x44,0x28,0x10,0x28,0x44},
    {0x0c,0x50,0x50,0x50,0x3c}, {0x44,0x64,0x54,0x4c,0x44}
};
Glyph glyph(char c)
{
    if (c >= '0' && c <= '9') return digits[c - '0'];
    if (c >= 'A' && c <= 'Z') return letters[c - 'A'];
    if (c >= 'a' && c <= 'z') return lower[c - 'a'];
    switch (c) {
    case ' ': return {};
    case '!': return {0, 0, 0x5f, 0, 0};
    case '"': return {0, 7, 0, 7, 0};
    case '#': return {0x14, 0x7f, 0x14, 0x7f, 0x14};
    case '$': return {0x24, 0x2a, 0x7f, 0x2a, 0x12};
    case '%': return {0x63, 0x13, 8, 0x64, 0x63};
    case '&': return {0x36, 0x49, 0x55, 0x22, 0x50};
    case '\'': return {0, 5, 3, 0, 0};
    case '(': return {0, 0x1c, 0x22, 0x41, 0};
    case ')': return {0, 0x41, 0x22, 0x1c, 0};
    case '*': return {0x14, 8, 0x3e, 8, 0x14};
    case '+': return {8, 8, 0x3e, 8, 8};
    case ',': return {0, 0x50, 0x30, 0, 0};
    case '-': return {8, 8, 8, 8, 8};
    case '.': return {0, 0x60, 0x60, 0, 0};
    case '/': return {0x20, 0x10, 8, 4, 2};
    case ':': return {0, 0x36, 0x36, 0, 0};
    case ';': return {0, 0x56, 0x36, 0, 0};
    case '<': return {8, 0x14, 0x22, 0x41, 0};
    case '=': return {0x14, 0x14, 0x14, 0x14, 0x14};
    case '>': return {0, 0x41, 0x22, 0x14, 8};
    case '@': return {0x3e, 0x41, 0x5d, 0x55, 0x1e};
    case '[': return {0, 0x7f, 0x41, 0x41, 0};
    case '\\': return {2, 4, 8, 0x10, 0x20};
    case ']': return {0, 0x41, 0x41, 0x7f, 0};
    case '^': return {4, 2, 1, 2, 4};
    case '_': return {0x40, 0x40, 0x40, 0x40, 0x40};
    case '`': return {0, 1, 2, 4, 0};
    case '{': return {8, 0x36, 0x41, 0x41, 0};
    case '|': return {0, 0, 0x7f, 0, 0};
    case '}': return {0, 0x41, 0x41, 0x36, 8};
    case '~': return {8, 4, 8, 0x10, 8};
    default: return {2, 1, 0x51, 9, 6}; // '?' and non-printable input.
    }
}

const char *weight_label(const system_state::WeightChannelState &state)
{
    using system_state::WeightError;
    if (state.error == WeightError::Disabled) return "OFF";
    if (state.error == WeightError::Stale) return "STALE";
    if (state.error != WeightError::None && state.error != WeightError::Waiting) return "ERR";
    if (!state.calibrated) return "UNCAL";
    return "--";
}

void format_weight(HomeLine &line, const char *label, const system_state::WeightChannelState &state)
{
    if (!state.calibrated || !state.weight_valid) {
        std::snprintf(line.data(), line.size(), "%s: %s", label, weight_label(state));
    } else if (!std::isfinite(state.weight_g) || std::abs(state.weight_g) >= 1e7f) {
        std::snprintf(line.data(), line.size(), "%s: OVR", label);
    } else {
        std::snprintf(line.data(), line.size(), "%s: %.1f g", label, static_cast<double>(state.weight_g));
    }
}
}

void Screen::pixel(int x, int y)
{
#ifdef OLED_TEST_BOUNDS
    if (check_layout && (x < 0 || y < 0 || x >= 128 || y >= 64 ||
        (pixels_[(y / 8) * width + x] & (1U << (y % 8))))) std::abort();
#endif
    if (x < 0 || y < 0 || x >= logical_width() || y >= logical_height()) return;
    int col = x;
    int row = y;
    switch (rotation_) {
    case Rotation::Deg0: break;
    case Rotation::Deg90: col = width - 1 - y; row = x; break;
    case Rotation::Deg180: col = width - 1 - x; row = height - 1 - y; break;
    case Rotation::Deg270: col = y; row = height - 1 - x; break;
    }
    pixels_[(row / 8) * width + col] |= 1U << (row % 8);
}

void Screen::line(int x, int y, int length)
{
    const auto end = std::min<int64_t>(logical_width(), int64_t{x} + length);
    for (int col = std::max(0, x); col < end; ++col) {
        pixel(col, y);
    }
}

void Screen::large(int x, int y, std::string_view text)
{
    for (char c : text) {
        const auto columns = glyph(c);
        for (int i = 0; i < 10; ++i)
            for (int j = 0; j < 14; ++j)
                if (columns[i / 2] & (1 << (j / 2))) pixel(x + i, y + j);
        x += 11;
    }
}

void Screen::text(int x, int y, std::string_view text)
{
    if (y <= -7 || y >= logical_height()) return;
    int64_t left = x;
    for (char c : text) {
        if (left >= logical_width()) break;
        if (left > -5) {
            const auto columns = glyph(c);
            for (int col = 0; col < 5; ++col) {
                for (int row = 0; row < 7; ++row) {
                    if (columns[col] & (1U << row)) pixel(static_cast<int>(left) + col, y + row);
                }
            }
        }
        left += 6;
    }
}

void Screen::draw_glyph_16x16(int x, int y, const std::array<uint8_t, 32> &data)
{
    if (x <= -16 || y <= -16 || x >= logical_width() || y >= logical_height()) return;
    for (int row = 0; row < 16; ++row) {
        for (int col = 0; col < 16; ++col) {
            if (data[(row / 8) * 16 + col] & (1U << (row % 8))) pixel(x + col, y + row);
        }
    }
}

HomeLines home_lines(const system_state::VisionSnapshot &vision,
                     const system_state::WeightState &weight,
                     const system_state::EnvironmentState &environment)
{
    HomeLines lines{};
    const char *presence = "UNKNOWN";
    if (vision.vision.valid) {
        if (vision.vision.state == Presence::Present) presence = "PRESENT";
        if (vision.vision.state == Presence::Absent) presence = "ABSENT";
    }
    std::snprintf(lines[0].data(), lines[0].size(), "PET: %s", presence);
    format_weight(lines[1], "BOWL", weight.bowl);
    format_weight(lines[2], "FOOD", weight.hopper);
    auto &line = lines[3];
    using system_state::EnvironmentError;
    if (!environment.valid) {
        const char *label = "ERR";
        switch (environment.error) {
        case EnvironmentError::Disabled: label = "OFF"; break;
        case EnvironmentError::Waiting: label = "--"; break;
        case EnvironmentError::Stale: label = "STALE"; break;
        default: break;
        }
        std::snprintf(line.data(), line.size(), "ENV: %s", label);
    } else if (std::isfinite(environment.temperature_c) && std::isfinite(environment.humidity_rh) &&
               std::abs(environment.temperature_c) < 1000 && std::abs(environment.humidity_rh) < 1000) {
        const int count = std::snprintf(line.data(), line.size(), "%.1f C  %.1f %%",
                                        static_cast<double>(environment.temperature_c),
                                        static_cast<double>(environment.humidity_rh));
        if (count < 0 || static_cast<std::size_t>(count) >= line.size()) {
            std::snprintf(line.data(), line.size(), "ENV: OVR");
        }
    } else {
        std::snprintf(line.data(), line.size(), "ENV: OVR");
    }
    return lines;
}

void render_home(Screen &screen, const HomeLines &lines)
{
    screen.clear();
    screen.text(0, 1, "PetFeeder");
    screen.line(0, 11, Screen::width);
    for (int row = 0; row < 4; ++row) {
        const auto &line = lines[row];
        const auto end = std::find(line.begin(), line.end(), '\0');
        screen.text(0, 16 + row * 11, {line.data(), static_cast<std::size_t>(end - line.begin())});
    }
}
}
