#pragma once

#include <cstdint>

namespace petfeeder::network {

enum class Phase : uint8_t { Disabled, Unconfigured, Disconnected, Connecting, Associated, Online, RetryWait, Fault };
enum class Error : uint8_t { None, Credentials, Initialization, Authentication, Driver, Timeout, EventOverflow };

struct NetworkState {
    bool enabled = false;
    bool ip_valid = false;
    bool rssi_valid = false;
    Phase phase = Phase::Disabled;
    Error error = Error::None;
    uint32_t ipv4 = 0;  // Network byte order, as in esp_ip4_addr_t.
    int8_t rssi_dbm = 0;
    uint16_t disconnect_reason = 0;
    uint32_t reconnects = 0;
    uint32_t retry_ms = 0;
    int64_t changed_ms = -1;
};

}

namespace petfeeder::time_service {

enum class Phase : uint8_t { Disabled, Unsynced, Syncing, Synced, Expired, Anomaly, Fault };
enum class Error : uint8_t { None, InvalidUtc, Monotonic, Backward, Forward, Sntp };

struct TimeState {
    bool enabled = false;
    bool utc_valid = false;
    bool sntp_running = false;
    Phase phase = Phase::Disabled;
    Error error = Error::None;
    int64_t utc_seconds = -1;
    int64_t last_sync_ms = -1;
    int64_t sync_age_ms = -1;
};

}
