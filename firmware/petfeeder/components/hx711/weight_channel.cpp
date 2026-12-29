#include "weight_channel.hpp"

#include "protocol.hpp"

#include <algorithm>
#include <cmath>

namespace petfeeder::hx711 {
using system_state::CalibrationStatus;
using system_state::WeightError;

namespace {
constexpr int32_t min_reference_delta = 1000;

bool valid_scale(double scale)
{
    // Reject coefficients outside the usable scale range for this 24-bit device.
    const double magnitude = std::abs(scale);
    return std::isfinite(magnitude) && magnitude >= 0.001 && magnitude <= adc_max - adc_min;
}

bool usable_adc(int32_t adc)
{
    // The datasheet reserves the two endpoints for out-of-range saturation.
    return adc > adc_min && adc < adc_max;
}
}

bool valid_calibration(const Calibration &record, Channel channel)
{
    if (record.version != Calibration::current_version || record.channel != channel ||
        !usable_adc(record.tare_offset)) {
        return false;
    }
    if (record.flags == Calibration::has_tare) {
        return record.counts_per_gram == 0.0;
    }
    return record.flags == (Calibration::has_tare | Calibration::has_scale) &&
           valid_scale(record.counts_per_gram);
}

bool valid_reference_mass(double grams)
{
    return std::isfinite(grams) && grams > 0.0;
}

WeightChannel::WeightChannel(Channel channel, FilterConfig config)
    : channel_(channel), config_(config)
{
    config_.stable_window = std::clamp(config_.stable_window, 5U,
                                       static_cast<unsigned>(capture_.size()));
    if (!std::isfinite(config_.smoothing_alpha) || config_.smoothing_alpha <= 0.0 ||
        config_.smoothing_alpha > 1.0) {
        config_.smoothing_alpha = 1.0;
    }
    calibration_.channel = channel;
    state_.error = WeightError::Waiting;
    reset_filter();
}

void WeightChannel::restore(const Calibration *record, CalibrationStatus unavailable)
{
    has_tare_reference_ = false;
    if (record && valid_calibration(*record, channel_)) {
        apply_calibration(*record, false);
        return;
    }
    ++state_.calibration_revision;
    calibration_ = {};
    calibration_.channel = channel_;
    state_.calibrated = false;
    state_.calibration = record ? CalibrationStatus::Invalid : unavailable;
    reset_filter();
}

void WeightChannel::apply_calibration(const Calibration &record, bool explicit_tare)
{
    if (!valid_calibration(record, channel_)) {
        return;
    }
    ++state_.calibration_revision;
    calibration_ = record;
    has_tare_reference_ = explicit_tare;
    state_.calibrated = (record.flags & Calibration::has_scale) != 0;
    state_.calibration = state_.calibrated ? CalibrationStatus::Calibrated
                                         : CalibrationStatus::TareOnly;
    reset_filter();
}

void WeightChannel::reset_filter()
{
    if (state_.error == WeightError::None) {
        system_state::invalidate_weight_sample(state_, WeightError::Waiting);
    }
    median_.fill(adc_max);
    median_next_ = median_count_ = window_next_ = window_count_ = 0;
}

void WeightChannel::fail(WeightError error)
{
    reset_filter();
    system_state::invalidate_weight_sample(state_, error);
    if (state_.consecutive_errors != UINT32_MAX) {
        ++state_.consecutive_errors;
    }
}

void WeightChannel::sample(int32_t adc, int64_t now_ms)
{
    if (!usable_adc(adc) || now_ms < 0) {
        fail(WeightError::InvalidSample);
        return;
    }
    if (state_.raw_valid && !state(now_ms).raw_valid) {
        reset_filter();
    }

    median_[median_next_] = adc;
    median_next_ = (median_next_ + 1) % median_.size();
    if (median_count_ < median_.size()) {
        ++median_count_;
    }
    auto sorted = median_;
    std::sort(sorted.begin(), sorted.end());
    const double median = (sorted[(median_count_ - 1) / 2] + sorted[median_count_ / 2]) / 2.0;
    filtered_ = median_count_ == 1 ? median
                                   : filtered_ + config_.smoothing_alpha * (median - filtered_);

    state_.raw_adc = adc;
    state_.filtered_raw = filtered_;
    state_.sample_time_ms = now_ms;
    state_.raw_valid = true;
    state_.consecutive_errors = 0;
    state_.error = WeightError::None;

    capture_[window_next_] = adc;
    if (state_.calibrated) {
        state_.weight_g = static_cast<float>((filtered_ - calibration_.tare_offset) /
                                             calibration_.counts_per_gram);
        state_.weight_valid = std::isfinite(state_.weight_g);
        weights_[window_next_] = state_.weight_g;
    }
    window_next_ = (window_next_ + 1) % config_.stable_window;
    if (window_count_ < config_.stable_window) {
        ++window_count_;
    }

    state_.stable = false;
    if (state_.weight_valid && window_count_ == config_.stable_window) {
        const auto span = std::minmax_element(weights_.begin(), weights_.begin() + window_count_);
        const auto raw_span = std::minmax_element(capture_.begin(), capture_.begin() + window_count_);
        const double raw_span_g = (*raw_span.second - *raw_span.first) /
                                  std::abs(calibration_.counts_per_gram);
        // Also check raw samples so a step is unstable before the median responds.
        state_.stable = *span.second - *span.first <= config_.stable_span_g &&
                        raw_span_g <= config_.stable_span_g;
    }
}

system_state::WeightChannelState WeightChannel::state(int64_t now_ms) const
{
    auto copy = state_;
    system_state::expire_weight_sample(copy, now_ms);
    return copy;
}

WeightChannel::Window WeightChannel::window() const
{
    if (!window_count_) return {};
    auto bounds = std::minmax_element(capture_.begin(), capture_.begin() + window_count_);
    return {window_count_, *bounds.first, *bounds.second};
}

bool WeightChannel::stable_capture(int64_t now_ms, int32_t &mean) const
{
    if (!state(now_ms).raw_valid || window_count_ != config_.stable_window) {
        return false;
    }

    const auto end = capture_.begin() + window_count_;
    const auto span = std::minmax_element(capture_.begin(), end);
    if (*span.second - *span.first > config_.capture_span_counts) {
        return false;
    }
    int32_t sum = 0;  // At most 16 signed 24-bit samples.
    for (auto it = capture_.begin(); it != end; ++it) {
        sum += *it;
    }
    mean = static_cast<int32_t>(std::lround(static_cast<double>(sum) / window_count_));
    return true;
}

bool WeightChannel::propose_tare(int64_t now_ms, Calibration &result) const
{
    int32_t mean;
    if (!stable_capture(now_ms, mean)) {
        return false;
    }
    result = calibration_;
    result.tare_offset = mean;
    result.flags |= Calibration::has_tare;
    return valid_calibration(result, channel_);
}

bool WeightChannel::propose_calibration(double grams, int64_t now_ms, Calibration &result) const
{
    int32_t mean;
    if (!has_tare_reference_ || !valid_reference_mass(grams) || !stable_capture(now_ms, mean)) {
        return false;
    }

    const int32_t delta = mean - calibration_.tare_offset;
    if (std::abs(delta) < min_reference_delta ||
        std::abs(delta) <= config_.capture_span_counts) {
        return false;
    }
    result = calibration_;
    result.flags |= Calibration::has_scale;
    result.counts_per_gram = delta / grams;
    return valid_calibration(result, channel_);
}
}
