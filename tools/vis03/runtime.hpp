#pragma once
#include "behavior.hpp"
#include <cmath>
#include <cstdint>
#include <cstring>
#include <cstdio>

namespace petfeeder::vis03 {
using namespace system_state;
using namespace behavior;
struct Event {
    uint32_t boot{}, session{}, seq{}, frame{};
    int64_t captured=-1, inferred=-1, roi=-1, published=-1, completed=-1;
    int64_t cat=-1, dog=-1, fusion=-1;
    VisionState vision{};
    WeightChannelState bowl{}, hopper{};
    Result result{};
    int64_t confirmed_at=-1;
    bool net=false;
    unsigned failure=0;
    float best=-1;
};

inline bool calibrated(const WeightChannelState &b, unsigned rev) {
    return b.calibration_revision==rev && b.calibrated &&
        b.calibration==CalibrationStatus::Calibrated;
}
inline bool trusted(const WeightChannelState &b, int64_t now) {
    return calibrated(b,12) && b.raw_valid && b.error==WeightError::None && b.weight_valid &&
        std::isfinite(b.weight_g) && b.weight_g>=0 && b.weight_g<=100000 &&
        b.sample_time_ms>=0 && now>=b.sample_time_ms && now-b.sample_time_ms<weight_stale_ms;
}
// Fixed original bowl on its validated Rev12 installation only.
// This is a net-weight plausibility check, not a physical presence sensor.
inline bool installed(const WeightChannelState &b,int64_t now) {
    return trusted(b,now) && b.stable && b.raw_adc>-8388608 && b.raw_adc<8388607;
}
// Volatile manual metadata only. Scope one observed boot and one empty-bowl check.
struct Consent {
    int64_t since=-1;
    bool active(int64_t now) const { return since>=0 && now>=since && now-since<1500000; }
    bool confirm(const Event &e, int64_t now) {
        if (!e.seq || e.failure || !e.vision.valid || !trusted(e.bowl,now) ||
            !e.bowl.stable || e.bowl.weight_g>2 || !calibrated(e.hopper,7) ||
            e.captured<0 || now<e.captured || now-e.captured>=2000) return false;
        since=now;
        return true;
    }
    void check(const WeightState &w,int64_t now,bool connected) {
        if (!connected || !active(now) || !trusted(w.bowl,now) || !calibrated(w.hopper,7))
            since=-1;
    }
};

class Observer {
    Tracker tracker{};
    uint32_t last=0;
    bool have=false;
    int64_t previous=-1;
public:
    bool update(Event &e, int64_t now) {
        if (e.failure) {
            tracker=Tracker{};
        } else if (have && e.frame==last) {
            return false;
        }
        if (!e.failure) { last=e.frame; have=true; }
        VisionSnapshot v{e.vision,e.captured,e.inferred,e.published};
        if (e.failure) v.vision.valid=false;
#ifdef VIS04_STANDALONE
        e.net=installed(e.bowl,now);
#else
        e.net=e.confirmed_at>=0 && now>=e.confirmed_at && now-e.confirmed_at<1500000 &&
              calibrated(e.bowl,12) && calibrated(e.hopper,7);
#endif
        // This build cannot dispense. With no operator assertion of an undisturbed
        // session, the auxiliary observation must also remain unavailable.
        e.result=tracker.update({v,e.bowl,now,e.boot,e.boot,e.net,!e.net});
        if (now<previous) {
            e.result.rule_a_state=e.result.rule_b_state=State::Unknown;
            e.result.rule_a_valid=false;
            e.result.rule_a_reason=e.result.rule_b_reason=Reason::Time;
            tracker=Tracker{};
        }
        if(now>previous) previous=now;
        return true;
    }
};

inline Result inspect(const Event &e,const WeightState &w,int64_t now,int64_t consent) {
    Result r=e.result;
    if(!r.rule_a_valid) return r;
    Reason why=Reason::Valid;
    if(now<e.completed || now<e.captured || now<e.bowl.sample_time_ms) why=Reason::Time;
    else if(now-e.captured>=2000) why=Reason::VisionStale;
    else if(now-e.bowl.sample_time_ms>=weight_stale_ms) why=Reason::WeightStale;
    else if(!trusted(w.bowl,now) || !w.bowl.stable ||
            w.bowl.sample_time_ms<e.bowl.sample_time_ms) why=Reason::Weight;
#ifdef VIS04_STANDALONE
    else if(!installed(w.bowl,now)) why=Reason::Weight;
    (void)consent;
#else
    else if(consent<0 || consent!=e.confirmed_at || !Consent{consent}.active(now) ||
            !calibrated(w.hopper,7)) why=Reason::Tare;
#endif
    if(why!=Reason::Valid) {
        r.rule_a_valid=false;
        r.rule_a_state=r.rule_b_state=State::Unknown;
        r.rule_a_reason=r.rule_b_reason=why;
    }
    return r;
}

struct Buffer {
    Event last{}, q[4]{};
    uint32_t head=0,count=0,dropped=0;
    void push(const Event &e) {
        last=e;
        if(count==4) {++dropped;return;}
        q[(head+count++)%4]=e;
    }
    bool pop(Event &e) {
        if(!count)return false;
        e=q[head]; head=(head+1)%4; --count; return true;
    }
};
inline unsigned bits(float g) {
    unsigned u;
    static_assert(sizeof(g)==sizeof(u));
    std::memcpy(&u,&g,sizeof u);
    return u;
}
inline unsigned crc(const char *s, int n) {
    unsigned x=~0u;
    for(int i=0;i<n;++i) {
        x^=unsigned(s[i]);
        for(int j=0;j<8;++j)x=(x>>1)^((x&1)?0xedb88320u:0u);
    }
    return ~x;
}
// B3 v1. No allocation or floating point formatting. Only called by demo_tx.
inline int encode(char *s,size_t size,const Event &e,uint32_t drops) {
    const auto &b=e.bowl; const auto &h=e.hopper; const auto &r=e.result;
    int n=std::snprintf(s,size,
        "\n@B3 1 %u %u %u %u %u %lld %lld %lld %lld %lld %lld %lld %lld %lld"
        " %d %d %d %d %lld %u %d %d %d %d %u %d %lld %u %u %d %lld %d"
        " %d %d %d %d %u %u",
        unsigned(e.boot),unsigned(e.session),unsigned(e.seq),unsigned(e.frame),e.failure,
        (long long)e.captured,(long long)e.inferred,(long long)e.roi,(long long)e.published,
        (long long)r.timestamp,(long long)e.completed,(long long)e.cat,(long long)e.dog,(long long)e.fusion,
        e.vision.valid,int(e.vision.reason),e.vision.pet_in_roi_raw,int(e.vision.state),
        (long long)b.sample_time_ms,bits(b.weight_g),b.raw_valid,b.calibrated,b.weight_valid,b.stable,
        unsigned(b.calibration_revision),int(b.error),(long long)h.sample_time_ms,bits(h.weight_g),
        unsigned(h.calibration_revision),h.calibrated,(long long)e.confirmed_at,e.net,
        int(r.rule_a_state),int(r.rule_a_reason),int(r.rule_b_state),int(r.rule_b_reason),
        bits(r.drop_g),unsigned(drops));
    if(n<=0 || size_t(n)+12>size)return 0;
    return n+std::snprintf(s+n,size-n," %08x\n",crc(s+1,n-1));
}
}
