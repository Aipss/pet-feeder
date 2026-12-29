#pragma once
#include "runtime.hpp"
namespace petfeeder::vis03 {
void start();
#ifdef VIS04_STANDALONE
void start(uint32_t boot_id);
Event latest_event();
#endif
void emit(uint32_t frame, unsigned failure, int64_t captured=-1, int64_t inferred=-1,
          int64_t roi=-1, int64_t cat=-1, int64_t dog=-1, float best=-1);
Result read();
bool service(char *line, size_t capacity);
}

namespace petfeeder::vis03 {
// Local telemetry only. Presence denotes the feeder ROI.
struct BehaviorView {
    bool behavior_valid;
    State eating_state;
    const char *behavior_source;
    State rule_a_state,rule_b_state;
    float bowl_weight_g;
    Presence pet_present;
    int64_t timestamp_ms;
};
inline BehaviorView behavior_view(const Result &r) {
#ifdef VIS04_STANDALONE
    const char *source="STANDALONE";
#else
    const char *source="EXPERIMENT_MANUAL";
#endif
    return {r.rule_a_valid,r.rule_a_state,source,r.rule_a_state,r.rule_b_state,
        r.bowl_weight_g,r.rule_a_valid?r.pet_in_roi:Presence::Unknown,r.timestamp};
}
inline BehaviorView behavior_view() { return behavior_view(read()); }
}
