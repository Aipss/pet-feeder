#include "engine.hpp"
#include <cassert>
#include <string>
using namespace audit;
int main(){
    Trace t;
    for(int j=1;j<6;j++) t.add(j*10000,false,false,true);
    t.m=4;
    for(auto &p:t.fast)p.b=34;
    auto verify=[](Trace a,std::string name,bool ok){
        auto v=grade(a,true,false);
        assert(v.event==name && v.confirmed==ok && v.fault==(name!="CLEAN_LOW"));
    };
    verify(t,"CLEAN_LOW",true);
    assert(!grade(t,false,false).confirmed);
    t.inputs=1;t.before=t.writes=1;
    verify(t,"TRANSIENT_READBACK_HIGH",true);
    assert(std::string(grade(t,true,true).low)=="LOW_AFTER_REWRITE");
    auto a=t;a.inputs=31;a.m=1;a.fast[0].in=2;verify(a,"PERSISTENT_HIGH",false);
    a=t;a.inputs=9;verify(a,"REBOUND_HIGH",false);
    a=t;a.outputs=1;verify(a,"OUTPUT_LATCH_HIGH",false);
    a=t;a.bad=true;verify(a,"CONFIG_FAULT",false);
    a=t;a.n=4;verify(a,"EVIDENCE_INCOMPLETE",false);
}
