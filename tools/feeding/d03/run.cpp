#include "store.hpp"
#include "bridge.hpp"
#include <algorithm>
#include <cmath>
using namespace act06;
using namespace std;
using Cmd=sv::Command;
using Pos=sv::GatePosition;
string mode;
void cut(string key){if(mode==key){cout<<"CUT "<<key<<endl;_exit(75);}}
struct Journal {
    Store &s;
    Entry *e=nullptr;
    uint64_t id(){return e->request_id;}
    Move &last(){require(e->action_seq>0);return e->actions[e->action_seq-1];}
    // Status snapshots may be consumed without submitting any command.
    void report(){
        auto &m=last();
        cout<<"EVIDENCE "<<e->request_id<<" "<<e->action_seq<<" "<<m.command_id
            <<" "<<e->boot_id<<" "<<m.ticket<<" "<<m.stop_ticket<<" "<<e->accepted
            <<" "<<m.ack<<" "<<m.execution_completed<<" "<<m.pwm_finished<<" "<<m.gpio1_low
            <<" "<<m.physical_stop_confirmed<<" "<<m.position_confirmed<<" "<<e->weight_confirmed
            <<" "<<m.stop<<" "<<e->state<<endl;
    }
    void mark(const char *state,int64_t at){
        strcpy(e->state,state);
        e->updated_at=at;
        s.flush();
        if(e->action_seq)report();
        cout<<"STATE "<<id()<<" "<<state<<" "<<at<<" "<<e->action_seq<<endl;
    }
    Move &intent(Cmd c,int64_t now){
        require(e->action_seq<12 && s.data.last_command<UINT64_MAX);
        cut("pending_cut");
        auto &m=e->actions[e->action_seq++];
        m.command_id=++s.data.last_command;
        m.at=now;
        m.command=int(c);
        e->accepted=true;
        if(mode=="R17" || mode=="R15")s.injection=mode;
        mark("INTENT",now);
        cut("R03");
        return m;
    }
    void submitted(uint32_t ticket,int64_t now){
        require(ticket!=0);
        cout<<"SUBMIT "<<id()<<" "<<last().command_id<<" "<<e->boot_id<<" "<<ticket<<endl;
        last().ticket=ticket;
        mark("ACK_UNKNOWN",now);
        cut("R04");
    }
    void stopped(StopReply st,int64_t now){
        auto &m=last();
        m.stop_ticket=st.ticket;
        bool ok=st.result==StopResult::ALREADY_STOPPED||st.result==StopResult::STOP_CONFIRMED;
        strcpy(m.stop,ok?"DIGITAL_ONLY":"UNKNOWN");
        mark(ok?"STOP_DIGITAL":"STOP_UNKNOWN",now);
    }
};
struct Runner {
    Store &s;
    Journal j;
    d03::Bridge<Journal> b;
    fd::Controller ctl;
    fd::Inputs &i;
    int64_t base=1000;
    Runner(Store &db,bool init):s(db),j{s},b(j,s.data.boot),ctl(true,fd::defaults,s,b),i(b.input){
        auto &g=i.gate;
        g.configured=g.enabled=g.armed=g.motion_estimated_complete=g.pwm_output_known=true;
        g.status=sv::Status::Idle;
        g.commanded_position=Pos::Closed;
        g.motion_ms=160;g.motion_timeout_ms=350;g.max_open_ms=3000;
        i.dispense.enabled=true;
        i.weight.hopper.calibration_revision=7;
        i.weight.bowl.calibration_revision=12;
        for(auto w:{&i.weight.hopper,&i.weight.bowl}){
            w->raw_valid=w->weight_valid=w->calibrated=w->stable=true;
            w->calibration=petfeeder::system_state::CalibrationStatus::Calibrated;
        }
        clock_at(0);
        sample(0,0);
        ctl.start();
        ctl.confirm_hardware(true);
        if(init)require(ctl.commission(i,0,0));
        ctl.tick(i);
        cout<<"LEDGER "<<ctl.state().fault_locked<<" "<<s.data.quota.pending_id<<endl;
    }
    void clock_at(int64_t t){
        b.now=t;
        i.time={t,1798329600+t/1000,true};
        i.gate.last_update_ms=t;
    }
    void sample(float loss,float gain){
        auto &h=i.weight.hopper,&w=i.weight.bowl;
        h.weight_g=100-loss;w.weight_g=3+gain;
        h.sample_time_ms=w.sample_time_ms=b.now;
        cout<<"PAIR "<<b.now<<" "<<h.weight_g<<" "<<w.weight_g<<endl;
    }
    void advance(){
        auto &m=j.last();
        auto &tx=b.adapter.transactions();
        auto t=b.now-m.at;
        auto &g=i.gate;
        if(mode=="retry" && t==10){
            auto before=b.mock.events().size();
            b.adapter.context(m.at,j.id());
            uint32_t same{};
            require(b.adapter.issue(Cmd(m.command),same,b.boot,m.command_id)==sv::Result::Ok);
            require(same==m.ticket && before==b.mock.events().size());
        }
        if(!m.ack && mode!="lost" && t==10){
            require(tx.acknowledge(b.boot,m.ticket,b.now));
            require(b.adapter.project_ack(b.boot,m.ticket,g));
            m.ack=true;
            j.mark("ACK",b.now);
            cut("R05");
        }
        if(b.mock.state().phase==Phase::Running){
            require(tx.advance(b.boot,m.ticket,b.now)==Result::ACCEPTED);
            if(t==60){
                require(b.mock.events().back().event==Event::PwmStart);
                cout<<"START "<<m.command_id<<endl;
                j.mark("RUNNING",b.now);
                cut("R06");
                if(mode=="write_after_start"){
                    s.injection="R17";
                    s.flush();
                }
            }
            if(t==160){
                auto reply=b.adapter.query(b.boot,m.ticket);
                require(reply.status==Lookup::FOUND && reply.record->execution==Execution::COMPLETED);
                m.execution_completed=true;
                for(auto &ev:b.mock.events())
                    if(ev.ticket==m.ticket && ev.event==Event::PwmEnd)m.pwm_finished=true;
                require(m.pwm_finished);
                j.mark("PWM_END",b.now);
                cut("R07");
                m.gpio1_low=reply.record->evidence.digital_low_confirmed;
                require(m.gpio1_low && reply.record->stop==Confirmation::DIGITAL_STOP_CONFIRMED);
                strcpy(m.stop,"SIM_ESTIMATED");
                g.commanded_position=Cmd(m.command)==Cmd::MoveClosed?Pos::Closed:
                    Cmd(m.command)==Cmd::MoveOpen?Pos::Open:Pos::Partial;
                g.motion_estimated_complete=reply.record->evidence.motion_estimated_complete;
                require(g.motion_estimated_complete && !g.physical_position_verified);
                j.mark("ACTION_RESULT",b.now);
                if(g.commanded_position==Pos::Closed)cut("R08");
            }
        }
    }
    void weights(int t,float target){
        auto &h=i.weight.hopper,&w=i.weight.bowl;
        if(mode=="freeze")return;
        auto ph=h.sample_time_ms,pb=w.sample_time_ms;
        float end=target;
        if(mode=="plus")end=22;
        if(mode=="over")end=22.5;
        if(mode=="minus")end=18;
        if(mode=="ref")end=19.34f;
        if(mode=="top")end=t<=1200?16:19.6f;
        if(mode=="budget")end=16;
        float gain=t==400?min(target,11.f):t==800 && end<19 && target==20?16:end;
        if((mode=="top" || mode=="minus" || mode=="budget") && t==1200)gain=19;
        if(mode=="minus" && t>=1600)gain=18;
        if(mode=="top" && (t==1600 || t==2000))gain=16;
        if(mode=="transit" && t==800)gain=11;
        if(mode=="touch")gain=15;
        if(mode=="transit" && t==400){sample(10,0);return;}
        sample(mode=="bowl"?0:gain,mode=="hopper"?0:gain);
        if(mode=="stale")w.sample_time_ms-=750;
        if(mode=="skew")h.sample_time_ms-=251;
        if(mode=="rollback")h.sample_time_ms=ph-1;
        if(h.sample_time_ms<=ph || w.sample_time_ms<=pb)h.weight_valid=false;
        if(mode=="unstable")h.stable=w.stable=false;
    }
    void run(uint64_t id,int src,float target,string payload){
        auto canonical=to_string(src)+"|"+to_string(target)+"|"+payload;
        auto hash=digest(canonical.data(),canonical.size());
        if(auto old=s.find(id)){
            cout<<(hash==old->payload?"REPLAY ":"CONFLICT ")<<old->state<<endl;
            return;
        }
        require(id && src>=0 && src<=3 && target>=5 && target<=20 && floor(target)==target && s.data.count<128);
        if(!src){
            for(unsigned k=0;k<s.data.count;k++){
                const auto &prior=s.data.rows[k];
                if(prior.source==0 && prior.payload==hash){
                    cout<<"VISIT_REPLAY "<<prior.state<<endl;
                    return;
                }
            }
        }
        require(!s.recover());
        clock_at(base);
        sample(0,0);
        if(src==0){
            require(id==((uint64_t{1}<<63)|(uint64_t{s.data.quota.dispense_id}+1)) && target==20);
            auto &v=i.vision;
            v.captured_ms=base;v.vision.valid=true;
            v.vision.exit_epoch=1;v.vision.state=petfeeder::Presence::Absent;
            ctl.tick(i);
            v.vision.state=petfeeder::Presence::Present;
        }else require(id<(uint64_t{1}<<63));
        Entry &e=s.data.rows[s.data.count++];
        j.e=&e;
        e.created_at=base;e.source=src;e.target=target;e.request_id=id;e.boot_id=b.boot;
        e.payload=hash;e.h0=i.weight.hopper.weight_g;e.b0=i.weight.bowl.weight_g;
        j.mark("CREATED",base);
        cut("R02");
        if(mode=="fail_reserve")s.injection="R17";
        fd::Request req{id,fd::Source(src),target,base,1};
        if(!src)ctl.set_auto(true);
        ctl.tick(i,src?&req:nullptr);
        ctl.set_auto(false);
        if(!ctl.state().active){
            e.failure_reason=int(ctl.state().last_rejection);
            e.terminal=!e.action_seq;
            j.mark(e.terminal?"REJECTED":"UNKNOWN",base);
            return;
        }
        require(ctl.state().request_id==id);
        for(int t=10;t<=16000;t+=10){
            clock_at(base+t);
            advance();
            if(mode=="unknown" && t==80){
                auto st=b.stop(Delivery::Disconnected);
                require(st.result==StopResult::TRANSPORT_ERROR && b.adapter.snapshot().recovery_required);
                sample(6,6);clock_at(b.now+400);sample(10,10);
                require(!b.adapter.snapshot().state.can_accept_next_action);
                require(b.adapter.transactions().stop(b.boot,j.last().ticket,b.now).ticket==st.ticket);
                require(b.adapter.snapshot().last_ticket==st.ticket);
                return;
            }
            if(mode=="lost" && t==250){
                require(b.adapter.transactions().advance(b.boot,j.last().ticket,b.now)==Result::TIMEOUT);
                b.stop();
                j.mark("ACK_TIMEOUT",b.now);
                return;
            }
            if(t%400==0)weights(t,target);
            if(t%50)continue;
            if(mode=="busy" && t==100){
                fd::Request other{99,fd::Source::RemoteManual,20,b.now,1};
                ctl.tick(i,&other);
                require(ctl.state().last_rejection==fd::Block::Busy);
            }
            b.step();
            auto &d=i.dispense;
            if(!d.active){
                e.failure_reason=int(d.reason);
                if(d.final_measurement_valid){
                    e.weight_confirmed=true;
                    e.h1=d.hopper_final_g;e.b1=d.bowl_final_g;
                    e.delivered=e.b1-e.b0;e.residual=e.h0-e.h1-e.delivered;
                    j.mark("WEIGHT",b.now);
                    cut("R09");
                    if(mode=="fail_finish")s.injection="R17";
                }
                ctl.tick(i);
                e.terminal=!(s.data.quota.flags&fd::Ledger::pending);
                bool success=d.outcome==dp::Outcome::Success && e.terminal && e.weight_confirmed &&
                    d.estimated_closed && j.last().gpio1_low && j.last().ack;
                j.mark(success?"COMPLETED":e.terminal?"FAILED":"UNKNOWN",b.now);
                cout<<"RESULT "<<e.state<<" "<<e.failure_reason<<" "<<e.action_seq<<" "
                    <<d.top_up_attempts<<" "<<e.weight_confirmed<<" "<<e.delivered<<" "
                    <<e.residual<<" "<<t<<" "<<s.data.quota.used_mg<<endl;
                return;
            }
            ctl.tick(i);
        }
        require(false);
    }
};
#ifndef D03_EMBED_FIXTURE
int main(int argc,char **argv)try{
    require(argc==6);
    mode=argv[1];
    cout<<"SIMULATION "<<mode<<endl;
    bool init=mode=="init";
    Store s(init);
    if(mode=="query"){
        auto old=s.find(stoull(argv[2]));
        require(old!=nullptr);
        cout<<"QUERY "<<old->state<<" "<<old->action_seq<<" "<<old->weight_confirmed<<endl;
        if(old->action_seq)Journal{s,old}.report();
        return 0;
    }
    bool blocked=s.recover();
    require(++s.data.boot!=0);
    if(!init)s.flush();
    Runner r(s,init);
    if(init)return 0;
    cut("R01");
    if(mode=="capacity"){
        // A full journal cannot evict an old business ID.
        s.data.count=128;
        for(unsigned k=0;k<128;k++){
            s.data.rows[k].request_id=k+1;
            s.data.rows[k].terminal=true;
        }
        s.flush();
        r.run(129,1,20,"x");
    }else if(mode=="cache"){
        for(unsigned k=1;k<=64;k++){
            r.base=1000+int64_t(k)*86400000;
            r.run(k,1,20,"x");
            require(!strcmp(s.find(k)->state,"COMPLETED"));
            require(r.ctl.contains(k) && r.ctl.contains(1)==(k<=16));
            if(k==17 || k==32 || k==33 || k==64){
                auto &tx=r.b.adapter.transactions();
                auto n=tx.snapshot().last_ticket;
                require(n==2*k && tx.query(r.b.boot,1).status==Lookup::EXPIRED);
                for(unsigned id:{1u,k}){
                    r.run(id,1,20,"x");
                    require(tx.snapshot().last_ticket==n);
                }
                cout<<"CACHE "<<k<<" "<<n<<endl;
            }
        }
    }else if(mode=="status"){
        cout<<"BLOCK "<<blocked<<endl;
        for(unsigned k=0;k<s.data.count;k++){
            auto &e=s.data.rows[k];
            cout<<"ROW "<<e.request_id<<" "<<e.state<<" "<<e.action_seq<<" "<<e.failure_reason<<endl;
        }
    }else r.run(stoull(argv[2]),stoi(argv[3]),stof(argv[4]),argv[5]);
    return 0;
}catch(const exception &ex){cerr<<"HOLD "<<ex.what()<<endl;return 70;}
#endif
