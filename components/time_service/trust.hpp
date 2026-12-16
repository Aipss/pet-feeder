#pragma once

#include "connectivity_state.hpp"

namespace petfeeder::time_service {

struct TrustConfig {
    int64_t max_age_ms = 86400000;
    int64_t tolerance_ms = 5000;
};

class Trust {
public:
    explicit Trust(bool enabled = false, TrustConfig config = {});
    void service(bool running, bool failed = false);
    void synchronized(int64_t mono_ms, int64_t utc_ms);
    TimeState sample(int64_t mono_ms, int64_t raw_utc_ms);
private:
    int64_t projected(int64_t mono_ms) const;
    Error check(int64_t mono_ms, int64_t utc_ms) const;
    TrustConfig config_;
    TimeState state_;
    int64_t anchor_utc_ = 0;
    int64_t last_observed_ms_ = -1;
    Error anomaly_ = Error::None;
    bool service_failed_ = false;
};
}
