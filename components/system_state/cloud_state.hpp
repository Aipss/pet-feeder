#pragma once
#include <cstdint>

namespace petfeeder::onenet {
enum class Phase : uint8_t { Disabled, Unconfigured, WaitingNetwork, WaitingTime, Connecting, Subscribing, Online, RetryWait, Fault };
enum class Error : uint8_t { None, Configuration, Network, Time, TokenExpired, Transport, Authentication, Tls, Subscription, Queue };
enum class CommandState : uint8_t { None, Invalid, Disabled, Expired, Duplicate, Conflict, Busy, Storage, Rejected, Queued, Approved, Started, Success, Failed, Cancelled, Unknown };

struct Stats {
    uint32_t attempted = 0;
    uint32_t generated = 0;
    uint32_t submitted = 0;
    uint32_t broker_ack = 0;
    uint32_t accepted = 0;
    uint32_t rejected = 0;
    uint32_t timeout = 0;
    uint32_t dropped = 0;
};
struct CloudState {
    bool enabled = false;
    bool configured = false;
    bool subscribed = false;
    bool remote_enabled = false;
    Phase phase = Phase::Disabled;
    Error error = Error::None;
    uint32_t tls_flags = 0;
    uint32_t pending = 0;
    uint32_t inbound_dropped = 0;
    uint64_t last_command_id = 0;
    CommandState last_command_result = CommandState::None;
    int64_t last_success_ms = -1;
    uint64_t request_id = 0;
    CommandState request_state = CommandState::None;
    Stats properties;
    Stats events;
};
}
