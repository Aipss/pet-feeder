#pragma once

#include "screen.hpp"

namespace petfeeder::peripheral {

enum class NetworkView { Off, Connecting, Online, Fault };
struct Dashboard {
    bool vision_valid = false;
    NetworkView network = NetworkView::Off;
    bool oled_recovered = false;
    bool operator==(const Dashboard &other) const
    {
        return vision_valid == other.vision_valid && network == other.network &&
               oled_recovered == other.oled_recovered;
    }
};

struct DashboardColumn {
    using Value = std::array<char, 7>;
    Value weight{}, temperature{}, humidity{};
    bool operator==(const DashboardColumn &other) const
    {
        return weight == other.weight && temperature == other.temperature && humidity == other.humidity;
    }
};

struct DualDashboard {
    DashboardColumn hopper, bowl;
    char vision = '?', network = '?';
    bool feeding_ready = false;
    std::array<char, 6> clock{"--:--"};
    std::array<char, 9> date{"--/--/--"};
    // No completion timestamp or scheduler in the current production snapshot.
    std::array<char, 4> last{"--"}, next{"--"};
    bool operator==(const DualDashboard &other) const
    {
        return hopper == other.hopper && bowl == other.bowl &&
               clock == other.clock && date == other.date && last == other.last && next == other.next &&
               vision == other.vision && network == other.network && feeding_ready == other.feeding_ready;
    }
};

DualDashboard dual_dashboard(const system_state::WeightState &weight,
                             const system_state::EnvironmentPairState &environment,
                             const system_state::VisionSnapshot &vision, char network, bool feeding_ready);
void set_clock(DualDashboard &page, const time_service::TimeState &time, int offset_minutes);
void render_dual_dashboard(Screen &screen, const DualDashboard &state);

enum class Pattern { Black, White, Corners, Checker, Ascii, Chinese, Orientation };
void render_dashboard(Screen &screen, Dashboard state);
void render_pattern(Screen &screen, Pattern pattern, Rotation rotation);

class RefreshSchedule {
public:
    explicit RefreshSchedule(bool stop_after_failures = true) : stop_after_failures_(stop_after_failures) {}
    bool exhausted() const { return stop_after_failures_ && failures_ >= 4; }
    bool due(int64_t now) const { return !exhausted() && now >= next_; }
    void refreshed(int64_t now) { failures_ = 0; next_ = now + 1000; }
    void failed(int64_t now) { if (failures_ < 4) ++failures_; next_ = now + 3000; }
    void pattern_shown(int64_t now, int duration_ms) { next_ = now + duration_ms; }

private:
    bool stop_after_failures_;
    int64_t next_ = 0;
    unsigned failures_ = 0;
};

}
