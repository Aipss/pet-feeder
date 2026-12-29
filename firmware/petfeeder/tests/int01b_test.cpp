#include "calibration_record.hpp"
#include "runtime.hpp"
#include "../components/onenet/protocol.hpp"
#include "cJSON.h"
#include <cassert>
using namespace petfeeder;
using namespace petfeeder::hx711;

static system_state::WeightChannelState sample(Channel ch, int adc, int ms) {
    WeightChannel w(ch);
    Record r;
    r.data.channel=ch;
    r.revision=ch==Channel::Bowl ? 12 : 7;
    r.data.flags=3;
    r.data.counts_per_gram=100;
    r.crc=r.checksum();
    assert(r.install(w,ch,true,false));
    ++r.crc;
    assert(!r.install(w,ch,true,false));
    for(int i=19;i>=0;--i) w.sample(adc,ms-i*100);
    auto s=w.state(ms);
    assert(s.stable && onenet::valid_weight(s));
    return s;
}
int main() {
    onenet::Snapshot s{};
    s.weight.bowl=sample(Channel::Bowl,200,3000);
    s.weight.hopper=sample(Channel::Hopper,12000,2980);
    vis03::Observer observer;
    vis03::Event e;
    e.boot=7;
    e.bowl=s.weight.bowl;
    e.hopper=s.weight.hopper;
    e.frame=e.vision.frame_id=42;
    e.vision.has_frame=e.vision.valid=e.vision.pet_present=true;
    e.vision.state=decltype(e.vision.state)::Present;
    e.captured=2800;
    e.inferred=3020;
    e.published=3030;
    assert(observer.update(e,3040) && e.net && e.result.rule_a_valid);
    auto t=onenet::sample_times(s,1800000000100LL,3100);
    onenet::Payload payload;
    assert(onenet::properties(payload,123,s,&t));
    auto doc=cJSON_Parse(payload.text.data());
    auto params=cJSON_GetObjectItem(doc,"params");
    auto prop=[&](const char *k,const char *field){
        auto x=cJSON_GetObjectItem(cJSON_GetObjectItem(params,k),field);
        assert(x);
        return x;
    };
    assert(prop("bowl_weight_g","value")->valuedouble==e.bowl.weight_g);
    assert(prop("hopper_weight_g","value")->valuedouble==e.hopper.weight_g);
    assert(cJSON_IsTrue(prop("hopper_weight_valid","value")));
    assert(cJSON_IsTrue(prop("bowl_weight_valid","value")));
    assert(prop("bowl_weight_g","time")->valuedouble==1800000000000LL);
    assert(prop("bowl_weight_valid","time")->valuedouble==t.bowl);
    assert(prop("hopper_weight_g","time")->valuedouble==1799999999980LL);
    cJSON_Delete(doc);
    system_state::expire_weight_sample(s.weight.bowl,3750);
    assert(e.bowl.weight_valid && !s.weight.bowl.weight_valid);
    payload={};
    assert(onenet::properties(payload,124,s));
    doc=cJSON_Parse(payload.text.data());
    params=cJSON_GetObjectItem(doc,"params");
    assert(!cJSON_GetObjectItem(params,"bowl_weight_g"));
    assert(cJSON_IsFalse(prop("bowl_weight_valid","value")));
    cJSON_Delete(doc);
    uint64_t id=0; int code=0;
    for(auto bad: {"{","{}","{\"id\":\"1\"}","{\"code\":200}"})
        assert(!onenet::decode_reply(bad,id,code));
}
