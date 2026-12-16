#pragma once

#include "connectivity_state.hpp"
#include <string_view>

namespace petfeeder::network {

bool valid_credentials(std::string_view ssid, std::string_view password);
enum class Action : uint8_t { None, Connect, Disconnect };

class Station {
public:
    void start(bool enabled, bool configured, int64_t now);
    void stop(int64_t now);
    void fail(Error error, int64_t now);
    Action poll(int64_t now);
    void associated(int64_t now);
    void got_ip(uint32_t ip, int64_t now);
    void lost_ip(int64_t now);
    void disconnected(uint16_t reason, bool auth_failure, int64_t now);
    void retry(Error error, int64_t now);
    void set_rssi(int8_t value, bool valid);
    const NetworkState &state() const { return state_; }
private:
    void transition(Phase phase, int64_t now);
    NetworkState state_;
    uint32_t delay_ms_ = 1000;
    int64_t due_ = 0;
    unsigned auth_failures_ = 0;
    bool attempted_ = false;
};
}
