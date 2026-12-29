// Built with the original R3 host register/USB doubles and the candidate RX/TX.
int main(int argc,char **argv) {
    using namespace power;
    assert(argc==2);
    std::string mode=argv[1];
    initialize();
    feed("servo power on 500\nservo power GO 77\ndiag arm ISOLATED\ndiag GO 77\nweight bowl tare\ndiag status\n");
    drain();
    assert(!highs && !guard.busy() && !guard.previous && output.find("ACT01-GPIO-DIAG status")!=std::string::npos);
    usb::Weight item;
    assert(!take_weight(item));
    // Only call the internal guard in the host double. Never enable USB authorization.
    assert(guard.request(usb::diagnostic("diag arm ISOLATED",true),77,true,now));
    assert(guard.request(usb::diagnostic("diag GO 77",true),0,true,now));
    assert(guard.request(usb::diagnostic("diag beat 77 1",true),0,true,now));
    assert(guard.deadline==now+100000 && guard.lease==now+130000 && highs==1);
    if (mode=="CONFIG_FAULT") regs[8]=0;
    force_input=mode=="PERSISTENT_HIGH" || mode=="TRANSIENT_READBACK_HIGH";
    force_latch=mode=="OUTPUT_LATCH_HIGH";
    if (mode=="STOP") feed("\x03");
    else if (mode=="disconnect") guard.link(false,now);
    else { now=guard.deadline; tick(); }
    assert(!guard.busy() && burst.n>=1 && burst.n<=4);
    auto &d=guard.trace;
    assert(d.samples==1 && d.first_physical==force_input && (d.latch_bits!=0)==force_latch);
    if (force_input || force_latch) assert(burst.before==1 && burst.writes==1 && burst.n==1);
    if (mode=="TRANSIENT_READBACK_HIGH") { force_input=false; regs[2]=0; }
    if (mode=="SHUTDOWN_UNCONFIRMED") assert(!strcmp(burst.classify(d,true,true),"SHUTDOWN_UNCONFIRMED"));
    if (mode=="STOP" || mode=="disconnect") {
        assert(d.trigger==(mode=="STOP"?Cause::manual:Cause::disconnected));
        return 0;
    }
    for (int i=1;i<=4;i++) {
        if (i==2 && mode=="REBOUND_HIGH") regs[2]=2;
        now+=10000;
        tick();
    }
    assert(d.samples==5);
    if (mode=="SHUTDOWN_UNCONFIRMED") { blocked=true; report("test"); drain(); blocked=false; }
    output.clear();
    report("status"); drain();
    std::cout<<mode<<" "<<output<<std::endl;
    assert(output.find("class="+mode+" ")!=std::string::npos);
    assert(output.find("p0=")!=std::string::npos);
    auto first=d.input_bits;
    feed("STOP\n");
    assert(first==d.input_bits && highs==1 && !guard.request({Op::arm,100},123,true,now+3000000));
    if (mode!="IMMEDIATE_LOW" && mode!="SHUTDOWN_UNCONFIRMED") assert(guard.phase==Phase::fault);
}
