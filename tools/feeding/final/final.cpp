// All measurements and clocks are fixture inputs. No device or transport.
#define D03_EMBED_FIXTURE
#include "../d03/run.cpp"
#include "behavior.hpp"
#include <iomanip>
using P=petfeeder::Presence;
using B=fd::Block;
using namespace petfeeder::behavior;
struct Row {string segment;int ms,hms,bms;float h,b;bool valid,stable;};
struct Trial {float loss,gain;int wait;};
vector<Row> rows,low,noise;
vector<Trial> trials;
void load(){
    string name;
    while(cin>>name){
        if(name=="trial"){
            Trial t{};cin>>t.loss>>t.gain>>t.wait;trials.push_back(t);continue;
        }
        Row x{};string h,b;
        cin>>x.ms>>x.hms>>x.bms>>h>>b>>x.valid>>x.stable;
        x.segment=name;
        x.h=h=="NA"?NAN:stof(h);x.b=b=="NA"?NAN:stof(b);
        rows.push_back(x);
        if(name=="static" && x.stable)noise.push_back(x);
        if(name=="low3" && x.stable)low.push_back(x);
    }
    require(rows.size()==1866 && low.size()==26 && noise.size()==267 && trials.size()==5);
}
void clock_sample(Runner &r,int at,float h,float b,bool stable=true){
    r.clock_at(at);
    auto &w=r.i.weight;
    w.hopper.weight_g=h;w.bowl.weight_g=b;
    for(auto p:{&w.hopper,&w.bowl}){
        p->stable=stable;p->sample_time_ms=at;
        p->error=petfeeder::system_state::WeightError::None;
    }
}
void event(Runner &r,int t,P presence,float grams,unsigned epoch,int frame,int age=0){
    clock_sample(r,t,100,grams);
    auto &v=r.i.vision;
    v.captured_ms=t-age;
    v.vision.valid=presence!=P::Unknown;
    v.vision.state=presence;v.vision.exit_epoch=epoch;
    v.vision.frame_id=frame;v.vision.has_frame=true;
    r.ctl.tick(r.i);
}
void prepare(Runner &r){
    auto &e=r.s.data.rows[r.s.data.count++];
    r.j.e=&e;e.boot_id=r.b.boot;e.target=20;
    e.request_id=(uint64_t{1}<<63)|(r.s.data.quota.dispense_id+1ull);
}
void visit(Runner &r,string test){
    auto &c=r.ctl;
    c.set_auto(true);
    if(test=="reboot"){
        event(r,2000000,P::Present,3,1,2);
        require(c.state().auto_block==B::Visit && !c.state().active);
        return;
    }
    if(test=="unresolved"){
        event(r,2000000,P::Absent,3,2,1);
        event(r,2000100,P::Present,3,2,2);
        require(c.state().fault_locked && !c.state().active && !r.b.adapter.snapshot().last_ticket);
        return;
    }
    event(r,10,P::Unknown,3,0,0);
    event(r,20,P::Present,3,0,1);
    require(c.state().auto_block==B::Visit);
    event(r,30,P::Absent,3,1,2);
    if(test=="edge"){
        prepare(r);
        float g=stof(mode);
        event(r,40,P::Present,g,1,3);
        Tracker tracker;
        auto x=tracker.update({r.i.vision,r.i.weight.bowl,40,1,1,true,false});
        require(x.rule_a_valid && (x.rule_a_state==petfeeder::behavior::State::Eating)==(g<5));
        require(c.state().active==(g<=5));
        cerr<<"threshold "<<g<<" VIS04 "<<(x.rule_a_state==petfeeder::behavior::State::Eating)<<" feeding "<<c.state().active<<endl;
        return;
    }
    if(test=="paired"){
        for(auto &x:low){
            clock_sample(r,x.ms,x.h,x.b);
            r.i.vision.captured_ms=x.ms;
            r.i.vision.vision.state=P::Present;
            ++r.i.vision.vision.frame_id;
            c.tick(r.i);c.tick(r.i);
            require(!c.state().active && c.state().auto_block==B::Stock);
        }
        cerr<<"26 original pairs, 52 deliveries blocked by stock"<<endl;
        return;
    }
    if(test=="rollback"){
        fd::Request req{77,fd::Source::RemoteManual,20,40,1};
        clock_sample(r,39,100,3);c.tick(r.i,&req);
        require(c.state().last_rejection==B::Invalid);
        clock_sample(r,40000,100,3);c.tick(r.i,&req);
        require(c.state().last_rejection==B::Invalid);
        clock_sample(r,39000,100,3);req.created_ms=39000;c.tick(r.i,&req);
        require(c.state().time_rollback && !c.state().active);
        return;
    }
    if(test=="unknown"){
        r.run((uint64_t{1}<<63)+1,0,20,"visit");
        require(!strcmp(r.j.e->state,"STOP_UNKNOWN"));
        return;
    }
    r.run((uint64_t{1}<<63)+1,0,20,"visit");
    require(!strcmp(r.j.e->state,"COMPLETED"));
    c.set_auto(true);
    event(r,4000,P::Present,3,1,3);
    require(c.state().auto_block==B::Cooldown);
    event(r,1900000,P::Present,3,1,3,1896000);
    require(!c.state().active);
    int crossings=0;
    float prev=0;
    for(int k=0;k<26;k++){
        float grams=test=="low"?low[k].b:(k%2?5.12f:4.85f);
        crossings+=k && (grams<5)!=(prev<5);
        prev=grams;
        int t=1900010+low[k].ms-low[0].ms;
        for(int q=0;q<2;q++){
            event(r,t,P::Present,grams,1,4+k);
            require(!c.state().active && c.state().auto_block==B::Visit);
        }
    }
    require(crossings==(test=="low"?12:25) && r.s.data.quota.count==1);
    cerr<<test<<" 26 pairs 52 deliveries "<<crossings<<" crossings. Visit block after cooldown"<<endl;
    event(r,1920000,P::Unknown,3,1,30);
    event(r,1920100,P::Present,3,1,31);
    event(r,1920200,P::Absent,3,1,32);
    event(r,1920300,P::Present,3,1,33);
    require(c.state().auto_block==B::Visit && r.b.adapter.snapshot().last_ticket==2);
    Runner reconstructed(r.s,false);
    reconstructed.ctl.set_auto(true);
    event(reconstructed,1920400,P::Present,3,1,34);
    require(reconstructed.ctl.state().auto_block==B::Visit);
    if(test=="low")return;
    prepare(r);
    event(r,1920500,P::Absent,3,2,35);
    event(r,1920600,P::Present,3,2,36);
    require(c.state().active && r.b.adapter.snapshot().last_ticket==3);
    fd::Request remote{73,fd::Source::RemoteManual,20,1920600,1};
    c.tick(r.i,&remote);
    require(c.state().last_rejection==B::Busy);
    // Probe stale but still fresh-enough, out-of-order exit. No third command is requested.
    event(r,1920700,P::Absent,3,1,32,500);
    cerr<<"out-of-order exit unlatched="<<!c.state().visit_latched<<endl;
}
void replay(Runner &r){
    ofstream f("observer.csv");
    f<<"ms,block,active\n";
    for(auto &x:rows){
        clock_sample(r,x.ms,x.h,x.b,x.stable);
        auto &w=r.i.weight;
        w.hopper.sample_time_ms=x.hms;w.bowl.sample_time_ms=x.bms;
        w.hopper.weight_valid=w.bowl.weight_valid=x.valid;
        r.ctl.tick(r.i);
        require(!r.ctl.state().active && !r.b.adapter.snapshot().last_ticket);
        f<<x.ms<<","<<int(r.ctl.state().block)<<",0\n";
    }
}
void begin(Runner &r,float target){
    prepare(r);
    auto &e=*r.j.e;e.request_id=81;e.target=target;
    fd::Request req{81,fd::Source::LocalManual,target,r.b.now,1};
    r.ctl.tick(r.i,&req);
    require(r.ctl.state().active);
}
void boundary(Runner &r,Trial trial){
    clock_sample(r,1000,100,3);
    begin(r,20);
    for(int t=10;t<=1000;t+=10){
        clock_sample(r,1000+t,100-trial.loss*(t>=800?1.f:t>=400?.5f:0.f),3+trial.gain*(t>=800?1.f:t>=400?.5f:0.f),false);
        r.advance();
        if(!(t%50))r.b.step();
    }
    auto &d=r.i.dispense;
    require(d.phase==dp::Phase::Settling);
    auto step=[&](int dt){
        clock_sample(r,2000+dt,100-trial.loss,3+trial.gain);
        r.b.step();r.ctl.tick(r.i);
    };
    step(trial.wait);
    if(trial.wait==299){
        require(d.active && !d.final_measurement_valid);
        step(300);
    }
    if(trial.wait>=3000)require(d.reason==dp::Reason::SettleTimeout && r.ctl.state().uncertain);
    else require(d.outcome==dp::Outcome::Success && abs(d.bowl_delta_g-trial.gain)<.001 &&
                 abs(d.hopper_delta_g-trial.loss)<.001 && !r.ctl.state().active);
    cerr<<"settle "<<trial.wait<<" gain "<<trial.gain<<" loss "<<trial.loss<<" final reason "<<int(d.reason)<<endl;
}
// Controlled counterfactual. Fixed imposed mass curve, not a calibrated plant.
void model(Runner &r,int model,int offset,int target){
    double mh=0,mb=0;
    for(auto &x:noise){mh+=x.h;mb+=x.b;}
    mh/=noise.size();mb/=noise.size();
    int next=0,settled=-1,k=offset;
    for(int t=0;t<=5000;t+=10){
        int now=1000+t;
        r.clock_at(now);
        if(k<int(noise.size()) && next<=t){
            auto &x=noise[k];
            int dt=model==2?x.ms-noise[offset].ms:(k-offset)*20;
            auto mass=[&](int ms){return target*clamp(ms/1000.,0.,1.);};
            double n=.025*sin((dt+20)/33.);
            int ht=model==2?dt+x.hms-x.ms:dt,bt=model==2?dt+x.bms-x.ms:dt;
            clock_sample(r,now,120-mass(ht)+(model?x.h-mh:n),2+mass(bt-160)+(model?x.b-mb:-n),dt>=1340||dt==0);
            r.i.weight.hopper.sample_time_ms=1000+ht;
            r.i.weight.bowl.sample_time_ms=1000+bt;
            ++k;
            if(k<int(noise.size()))next=model==2?noise[k].ms-noise[offset].ms:dt+20;
        }
        if(!t){begin(r,target);continue;}
        r.advance();
        if(t%50)continue;
        r.b.step();
        auto &d=r.i.dispense;
        if(d.phase==dp::Phase::Settling && settled<0)settled=t;
        r.ctl.tick(r.i);
        if(!d.active){
            cerr<<"MODEL,"<<model<<","<<offset<<","<<target<<","<<int(d.outcome)<<","<<int(d.reason)
                <<","<<d.final_measurement_valid<<","<<d.bowl_delta_g-target<<","<<d.hopper_delta_g-d.bowl_delta_g
                <<","<<(settled<0?-1:t-settled)<<","<<d.top_up_attempts<<","<<r.j.e->action_seq<<endl;
            return;
        }
    }
    require(false);
}
int main(int argc,char **argv){
    require(argc>=2);
    load();
    mode=argv[1];
    bool init=mode!="reboot" && mode!="unresolved";
    Store store(init);
    ++store.data.boot;
    if(!init){store.recover();store.flush();}
    Runner r(store,init);
    if(mode=="model")model(r,stoi(argv[2]),stoi(argv[3]),stoi(argv[4]));
    else if(mode=="observe")replay(r);
    else if(mode=="trial")boundary(r,trials.at(stoi(argv[2])));
    else if(mode=="time")boundary(r,{20,20,stoi(argv[2])});
    else if(mode=="edge"){mode=argv[2];visit(r,"edge");}
    else visit(r,mode);
}
