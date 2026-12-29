#include "trust.hpp"

#include <algorithm>

namespace petfeeder::time_service {
namespace {
constexpr int64_t first_utc_ms = 1704067200000LL;
constexpr int64_t end_utc_ms = 4102444800000LL;
constexpr int64_t day_ms = 86400000;

bool valid_utc(int64_t utc)
{
    return utc >= first_utc_ms && utc < end_utc_ms;
}
}

Trust::Trust(bool enabled, TrustConfig config) : config_(config)
{
    state_.enabled = enabled;
}

void Trust::service(bool running, bool failed)
{
    state_.sntp_running = running;
    service_failed_ = failed;
}

int64_t Trust::projected(int64_t mono) const
{
    return anchor_utc_ + (mono - state_.last_sync_ms);
}

Error Trust::check(int64_t mono, int64_t utc) const
{
    if (mono < 0 || mono < state_.last_sync_ms) return Error::Monotonic;
    if (!valid_utc(utc)) return Error::InvalidUtc;
    if (state_.last_sync_ms < 0) return Error::None;
    const auto expected = projected(mono);
    if (utc - expected > config_.tolerance_ms) return Error::Forward;
    if (expected - utc > config_.tolerance_ms) return Error::Backward;
    return Error::None;
}

void Trust::synchronized(int64_t mono, int64_t utc)
{
    if (!state_.enabled || !state_.sntp_running) return;
    anomaly_ = check(mono, utc);
    if (anomaly_ != Error::None) return;
    if (state_.last_sync_ms >= 0) {
        const auto expected = projected(mono);
        // Keep UTC monotonic and never advance the ledger to a new day early.
        utc = utc / day_ms != expected / day_ms ? expected : std::max(utc, expected);
    }
    anchor_utc_ = utc;
    state_.last_sync_ms = mono;
}

TimeState Trust::sample(int64_t mono, int64_t raw)
{
    auto state = state_;
    if (!state.enabled) return state;
    state.utc_valid = false;
    state.utc_seconds = -1;
    // A caller can capture the two clocks before a newer callback or reader.
    if (mono < 0 || mono < state.last_sync_ms || mono < last_observed_ms_) {
        state.phase = Phase::Anomaly;
        state.error = Error::Monotonic;
        return state;
    }
    last_observed_ms_ = mono;
    if (state.last_sync_ms >= 0) {
        state.sync_age_ms = mono - state.last_sync_ms;
        if (anomaly_ == Error::None) anomaly_ = check(mono, raw);
    }
    state.error = anomaly_;
    if (anomaly_ != Error::None) {
        state.phase = Phase::Anomaly;
    } else if (state.last_sync_ms < 0) {
        state.phase = service_failed_ ? Phase::Fault : state.sntp_running ? Phase::Syncing : Phase::Unsynced;
        if (service_failed_) state.error = Error::Sntp;
    } else if (state.sync_age_ms >= config_.max_age_ms) {
        state.phase = Phase::Expired;
    } else if (!valid_utc(projected(mono))) {
        state.phase = Phase::Anomaly;
        state.error = Error::InvalidUtc;
    } else if (projected(mono) / day_ms > raw / day_ms) {
        // Hold the daily ledger during even a small correction across midnight.
        state.phase = Phase::Anomaly;
        state.error = Error::Backward;
    } else {
        state.phase = Phase::Synced;
        state.utc_valid = true;
        state.utc_seconds = projected(mono) / 1000;
    }
    return state;
}
}
