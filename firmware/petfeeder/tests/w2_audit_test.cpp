#include "../components/onenet/controller.hpp"
#include "../components/onenet/property_audit.hpp"
#include <cassert>
using namespace petfeeder::onenet;
static PropertyAudit audit;
void petfeeder::onenet::trace_property(uint64_t id,const char *stage,int code) {
    audit.observe(id,stage,code);
}
int main() {
    CloudState state;
    Acks a(state);
    constexpr auto prop=Report::Property;
    assert(audit.poll(0,10000)==-1);
    auto post=[&](uint64_t id,int packet,int now,bool periodic) {
        audit.attempt(id,periodic,a.submitted(prop,id,packet,now),now+10000);
    };
    post(1,10,1000,false);
    a.puback(10); a.reply(prop,1,200,1100); a.reply(prop,1,200,1101);
    assert(audit.event.confirmed==1 && audit.duplicate==1 && state.properties.accepted==1);
    assert(audit.poll(10999,10000)==-1 && audit.poll(11000,10000)==11000);
    post(2,11,11000,true);
    a.reply(prop,2,200,11001); a.reply(prop,2,200,11002); a.puback(11);
    a.reply(prop,44,200,11003);
    assert(audit.periodic.confirmed==1 && audit.duplicate==2 && audit.unmatched==1);
    // Three missed opportunities in a continuous outage. Reconnect is an event.
    assert(audit.poll(41200,10000)==41000 && audit.periodic.scheduled==4);
    post(3,12,41200,false);
    a.expire(49200); a.reply(prop,3,200,49201);
    assert(audit.late==1 && audit.timeout==1 && state.properties.accepted==2);
    assert(audit.poll(51200,10000)==51200);
    post(4,-1,51200,true);
    assert(audit.periodic.scheduled==5 && audit.periodic.sent==1 && audit.failed==1);
    post(5,13,53000,false);
    a.disconnect(); a.reply(prop,5,200,53100);
    assert(audit.disconnected==1 && audit.unmatched==2);
    post(6,14,54000,false);
    for(int i=0;i<20;++i){
        post(7+i,15+i,54001+i,false);
        a.reply(prop,7+i,400,54100+i); a.puback(15+i);
    }
    a.reply(prop,6,200,55000);
    assert(audit.event.confirmed==2 && state.properties.rejected==20);
    a.reply(prop,1,200,55001);
    assert(audit.unmatched==3);
}
