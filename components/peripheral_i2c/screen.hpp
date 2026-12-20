#pragma once

#include "system_state.hpp"

#include <array>
#include <string_view>

namespace petfeeder::peripheral {

enum class Rotation { Deg0, Deg90, Deg180, Deg270 };

class Screen {
public:
    static constexpr int width = 128;
    static constexpr int height = 64;
    using Buffer = std::array<uint8_t, width * height / 8>;

    void rotate(Rotation rotation) { rotation_ = rotation; }
    int logical_width() const { return portrait() ? height : width; }
    int logical_height() const { return portrait() ? width : height; }
    void fill() { pixels_.fill(0xff); }
    void clear() { pixels_.fill(0); }
#ifdef OLED_TEST_BOUNDS
    bool check_layout = false;
#endif
    void pixel(int x, int y);
    void line(int x, int y, int length);
    void large(int x, int y, std::string_view text);
    void text(int x, int y, std::string_view text);
    // Two 16-byte pages, left-to-right columns, bit 0 is the top pixel.
    void draw_glyph_16x16(int x, int y, const std::array<uint8_t, 32> &glyph);
    const Buffer &buffer() const { return pixels_; }

private:
    bool portrait() const { return rotation_ == Rotation::Deg90 || rotation_ == Rotation::Deg270; }
    Buffer pixels_{};
    Rotation rotation_ = Rotation::Deg0;
};

using HomeLine = std::array<char, 22>; // 21 characters at 6 pixels per cell.
using HomeLines = std::array<HomeLine, 4>;

HomeLines home_lines(const system_state::VisionSnapshot &vision,
                     const system_state::WeightState &weight,
                     const system_state::EnvironmentState &environment);
void render_home(Screen &screen, const HomeLines &lines);
}
