#include "station.hpp"

#include <algorithm>

namespace petfeeder::network {

bool valid_credentials(std::string_view ssid, std::string_view password)
{
    if (ssid.empty() || ssid.size() > 32 || ssid.find('\0') != ssid.npos ||
        password.size() < 8 || password.size() > 64) return false;
    return std::all_of(password.begin(), password.end(), [&](unsigned char c) {
        if (password.size() != 64) return c >= 32 && c <= 126;
        return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F');
    });
}

void Station::transition(Phase phase, int64_t now)
{
    if (state_.phase != phase) state_.changed_ms = now;
    state_.phase = phase;
    if (phase != Phase::Online) {
        state_.ipv4 = 0;
        state_.ip_valid = state_.rssi_valid = false;
    }
    if (phase != Phase::RetryWait) state_.retry_ms = 0;
}

void Station::start(bool enabled, bool configured, int64_t now)
{
    *this = {};
    state_.enabled = enabled;
    if (!enabled) return;
    state_.error = configured ? Error::None : Error::Credentials;
    transition(configured ? Phase::Disconnected : Phase::Unconfigured, now);
}

void Station::stop(int64_t now)
{
    state_.enabled = false;
    state_.error = Error::None;
    transition(Phase::Disabled, now);
}

void Station::fail(Error error, int64_t now)
{
    state_.error = error;
    transition(Phase::Fault, now);
}

Action Station::poll(int64_t now)
{
    switch (state_.phase) {
    case Phase::Disconnected:
    case Phase::RetryWait:
        if (now < due_) return Action::None;
        if (attempted_ && state_.reconnects != UINT32_MAX) ++state_.reconnects;
        attempted_ = true;
        state_.error = Error::None;
        due_ = now + 15000;
        transition(Phase::Connecting, now);
        return Action::Connect;
    case Phase::Connecting:
    case Phase::Associated:
        if (now < due_) return Action::None;
        retry(Error::Timeout, now);
        return Action::Disconnect;
    default:
        return Action::None;
    }
}

void Station::associated(int64_t now)
{
    if (state_.phase != Phase::Connecting) return;
    due_ = now + 15000;
    transition(Phase::Associated, now);
}

void Station::got_ip(uint32_t ip, int64_t now)
{
    if (!ip || (state_.phase != Phase::Associated && state_.phase != Phase::Online)) return;
    if (state_.ipv4 != ip) state_.changed_ms = now;
    state_.ipv4 = ip;
    state_.ip_valid = true;
    state_.error = Error::None;
    auth_failures_ = 0;
    delay_ms_ = 1000;
    transition(Phase::Online, now);
}

void Station::lost_ip(int64_t now)
{
    if (state_.phase != Phase::Online) return;
    due_ = now + 15000;
    transition(Phase::Associated, now);
}

void Station::retry(Error error, int64_t now)
{
    if (!state_.enabled || state_.phase == Phase::Fault || state_.phase == Phase::Unconfigured ||
        state_.phase == Phase::RetryWait) return;
    state_.error = error;
    state_.retry_ms = delay_ms_;
    due_ = now + delay_ms_;
    delay_ms_ = std::min<uint32_t>(30000, delay_ms_ * 2);
    transition(Phase::RetryWait, now);
}

void Station::disconnected(uint16_t reason, bool auth_failure, int64_t now)
{
    if (!state_.enabled) return;
    state_.disconnect_reason = reason;
    if (state_.phase == Phase::Fault || state_.phase == Phase::RetryWait) return;
    auth_failures_ = auth_failure ? auth_failures_ + 1 : 0;
    if (auth_failures_ >= 3) fail(Error::Authentication, now);
    else retry(auth_failure ? Error::Authentication : Error::None, now);
}

void Station::set_rssi(int8_t value, bool valid)
{
    state_.rssi_dbm = value;
    state_.rssi_valid = valid && state_.ip_valid;
}
}
