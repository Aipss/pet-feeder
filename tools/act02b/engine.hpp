#pragma once
#include <cstdint>
namespace audit {
struct Pair { unsigned a,in,out,b; };
struct Trace {
    Pair fast[4]{};
    int64_t time[5]{};
    unsigned n{},m{},inputs{},outputs{},writes{},before{};
    bool bad{},late{},isr{},extra_latch{},low_seen{},untracked{};
    [[gnu::always_inline]] void extra(bool in,bool out){
        extra_latch |= out;
        late |= in && low_seen;
        untracked |= in && !low_seen && n>=5;
    }
    [[gnu::always_inline]] void add(int64_t now,bool in,bool out,bool config) {
        bad|=!config;
        if(n<5){
            time[n]=now;
            low_seen |= !in;
            inputs |= unsigned(in)<<n;
            outputs |= unsigned(out)<<n++;
        } else extra(in,out);
    }
};
struct Verdict {const char *event,*low; bool confirmed,fault;};
inline Verdict grade(const Trace &t,bool evidence,bool locked) {
    bool high=t.inputs&1,low=!high,up=t.late,latch=t.outputs||t.extra_latch;
    evidence &= t.n==5 && t.m>0 && t.m<=4 && t.before==unsigned(bool((t.inputs|t.outputs)&1));
    for(unsigned i=0;i<t.m && i<4;i++){
        auto r=t.fast[i];
        bool v=r.in&2;
        latch|=bool(r.out&2);
        up|=low&&v; high|=v; low|=!v;
        evidence &= r.b!=r.a;
    }
    for(unsigned i=1;i<t.n && i<5;i++){
        bool v=t.inputs&(1u<<i);
        up|=low&&v; high|=v; low|=!v;
        evidence &= t.time[i]>t.time[i-1];
    }
    bool steady=!t.untracked && evidence && !up && !t.bad && !latch && low && !(t.inputs&30)
       && (t.m==4 || ((t.fast[t.m-1].in|t.fast[t.m-1].out)&2));
    return {t.bad?"CONFIG_FAULT":latch?"OUTPUT_LATCH_HIGH":up?"REBOUND_HIGH":
            !evidence?"EVIDENCE_INCOMPLETE":!low?"PERSISTENT_HIGH":high?"TRANSIENT_READBACK_HIGH":"CLEAN_LOW",
            !steady?"UNCONFIRMED":high?"LOW_AFTER_REWRITE":"CLEAN_LOW",
            steady,locked||high||!steady};
}
enum Reason {idle,deadline,stop,disconnect,timeout,invalid,hardware,transport};
struct Window {
    int64_t limit{},lease{};
    unsigned seq{};
    [[gnu::always_inline]] Reason due(int64_t now)const {
        return now>=lease && lease<limit?timeout:now>=limit?deadline:idle;
    }
    bool beat(unsigned next,int64_t now){
        if(due(now)!=idle || next!=seq+1 || !next) return false;
        seq=next; lease=now+130000; return true;
    }
};
}
