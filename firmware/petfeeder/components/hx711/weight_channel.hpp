#pragma once

#include "weight_state.hpp"

#include <array>

namespace petfeeder::hx711 {

enum class Channel : uint8_t { Bowl, Hopper };

struct Calibration {
    static constexpr uint16_t current_version = 1;
    static constexpr uint8_t has_tare = 1;
    static constexpr uint8_t has_scale = 2;

    uint16_t version = current_version;
    Channel channel = Channel::Bowl;
    uint8_t flags = 0;
    int32_t tare_offset = 0;
    double counts_per_gram = 0.0;
};
static_assert(sizeof(Calibration) == 16, "NVS v1 record layout changed");

bool valid_calibration(const Calibration &calibration, Channel channel);
bool valid_reference_mass(double grams);

struct FilterConfig {
    unsigned stable_window = 8;
    int32_t capture_span_counts = 1000;
    float stable_span_g = 2.0f;
    double smoothing_alpha = 1.0;  // 1 disables the optional low-pass stage.
};

class WeightChannel {
public:
    explicit WeightChannel(Channel channel, FilterConfig config = {});
    void restore(const Calibration *record, system_state::CalibrationStatus unavailable);
    void apply_calibration(const Calibration &record, bool explicit_tare);
    void reset_filter();
    void fail(system_state::WeightError error);
    void sample(int32_t adc, int64_t now_ms);

    system_state::WeightChannelState state(int64_t now_ms) const;
    bool propose_tare(int64_t now_ms, Calibration &result) const;
    bool propose_calibration(double grams, int64_t now_ms, Calibration &result) const;
    struct Window { unsigned count; int32_t low, high; };
    Window window() const;
    const Calibration &parameters() const { return calibration_; }
    void set_revision(uint32_t revision) { state_.calibration_revision = revision; }
    bool has_tare_reference() const { return has_tare_reference_; }

private:
    bool stable_capture(int64_t now_ms, int32_t &mean) const;

    Channel channel_;
    FilterConfig config_;
    Calibration calibration_;
    system_state::WeightChannelState state_;
    bool has_tare_reference_ = false;

    std::array<int32_t, 5> median_{};
    unsigned median_next_ = 0;
    unsigned median_count_ = 0;
    double filtered_ = 0.0;

    std::array<int32_t, 16> capture_{};
    std::array<float, 16> weights_{};
    unsigned window_next_ = 0;
    unsigned window_count_ = 0;
};

}
