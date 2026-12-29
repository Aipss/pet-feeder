// One boot per process. No reset or clearing the fault between commands.
int scenario(std::string mode) {
    using namespace power;
    assert(guard.phase == Phase::off && pins.registers().configured());
    std::string status = dry ? "usb bench status\n" : "servo power status\n";
    feed("weight status\nweight hopper status\nweight bowl status\n");
    usb::Weight cmd;
    for (int i=0; i<3; ++i) assert(take_weight(cmd) && !cmd.reserved);
    assert(!take_weight(cmd));
    if (mode=="interlock") {
        feed("servo pwm 1400\nservo arm B2\nservo power GO 77\nfeed\n");
        assert(!highs && !guard.busy());
        if (dry) {
            feed("servo power on 500\nservo power GO 77\n");
            assert(!highs && !guard.busy());
        } else {
            feed("servo power on 500\n");
            assert(guard.deadline==now+15000000);
            now=guard.deadline;
            tick();
            feed("servo power GO 77\n");
            assert(guard.cause==Cause::expired && !highs);
        }
        return 0;
    }
    feed(dry ? (mode=="lease" ? "usb bench start 500 77\n" : "usb bench start 100 77\n") : "servo power on 2000\nservo power GO 77\n");
    assert(guard.phase==Phase::on && highs==unsigned(!dry));
    const auto start = now;
    const auto deadline = guard.deadline;
    assert(deadline == start+(dry?(mode=="lease"?500000:100000):1980000));
    if (mode=="lease" || mode=="disconnect" || mode=="live") {
        assert(guard.lease==now+130000);
        if (mode=="disconnect") {
            connected=false;
            guard.link(false,now);
            assert(guard.cause==Cause::disconnected);
        } else if (mode=="lease") {
            now=guard.lease;
            tick();
            assert(guard.cause==Cause::lost);
        } else {
            regs[5] |= 4;
            tick();
            assert(guard.trace.pre_fault && guard.trace.bad_config && guard.phase==Phase::fault);
        }
        assert(!guard.busy() && !pins.read() && !pins.latch());
        return 0;
    }
    if (!dry) {
        for (int i=1; i<=49; i++) {
            now+=40000; tick();
            feed("servo power beat 77 "+std::to_string(i)+"\n");
        }
        assert(guard.valid==49 && guard.deadline==deadline);
    }
    drain();
    output.clear();
    if (mode=="delayed" || mode=="stuck" || mode=="rebound") {
        if (dry) feed("usb bench inject "+mode+"\n");
        else force_input = mode!="rebound";
    }
    if (mode=="latch") force_latch=true;
    if (mode=="config") regs[8] |= BIT(9);
    if (mode=="gpio2") regs[5] |= 4;
    if (mode=="hold") regs[10]=2;
    if (mode=="rtc") { regs[12]=BIT(31); regs[13]=BIT(19); }
    now=deadline;
    blocked=true;
    tick();
    const auto &d=guard.trace;
    assert(!guard.busy() && guard.token==0 && guard.deadline==0 && guard.stopped==deadline);
    assert(d.samples==1 && d.pending() && d.first_us==deadline && d.trigger==Cause::done);
    if (mode!="normal" && mode!="rebound") assert(guard.phase==Phase::fault);
    if (mode=="delayed") { force_input=false; regs[2]=0; }
    if (mode=="rebound" && !dry) regs[2]=0;
    if (mode=="latch") { force_latch=false; regs[6]=0; }
    auto first=d.input_bits;
    feed("STOP\nservo power off\n");
    feed(dry ? "usb bench start 500 123\n" : "servo power on 500\n");
    assert(!guard.busy() && d.samples==1 && d.input_bits==first);
    drain();
    const auto resumed = now; // mock TX failures advanced wall time without servicing ticks
    for (int i=1;i<=6;i++) {
        now+=10000;
        if (!dry && mode=="rebound" && i==2) regs[2]=2;
        tick();
        assert(guard.stopped==deadline && guard.deadline==0);
    }
    assert(!d.pending() && d.samples==5 && d.last_us==resumed+40000);
    if (mode=="normal") {
        assert(guard.phase==Phase::off && !d.anomaly_us && d.first_low_n==1);
        assert(!strcmp(d.result(),"immediate_low"));
        if (!dry) assert(guard.cooldown==deadline+2000000);
    } else {
        assert(guard.phase==Phase::fault && guard.cause==Cause::hardware);
        if (mode=="delayed") {
            assert(d.first_low_us==resumed+10000 && d.first_low_n==2 && !guard.low_seen);
            assert(d.input_bits==1 && !d.latch_bits && !strcmp(d.result(),"delayed_low"));
            assert(d.first_physical==!dry && d.retries==unsigned(!dry));
        } else if (mode=="stuck") {
            assert(!d.first_low_n && d.input_bits==31 && !strcmp(d.result(),"persistent_high"));
        } else if (mode=="rebound") {
            assert(d.rebound && d.input_bits==4 && !strcmp(d.result(),"rebound"));
        } else if (mode=="latch") {
            assert(d.latch_bits==1 && !d.input_bits && d.retries && !strcmp(d.result(),"latch_fault"));
        } else assert(!strcmp(d.result(),"config_fault"));
        assert(d.anomaly_us==(mode=="rebound"?resumed+20000:deadline));
        now+=3000000;
        assert(!guard.request({dry?Op::simulate:Op::arm,500},123,true,now));
        feed(dry ? "usb bench start 500 123\n" : "servo power on 500\nservo power GO 77\n");
        assert(guard.phase==Phase::fault && !guard.token && highs==unsigned(!dry));
    }
    blocked=false;
    drain(); output.clear();
    feed("STOP\nservo power off\n"+status);
    drain();
    assert(output.find(" off id=77 ")!=std::string::npos && output.find("off_applied=1")!=std::string::npos);
    assert(output.find(" status id=77 ")!=std::string::npos && d.extra_off>=4 && !truncated);
    assert(d.first_us==deadline && (d.input_bits&1)==first && d.trigger==Cause::done);
    assert(output.find("rail=unknown")!=std::string::npos && output.find("requested_level=0")!=std::string::npos);
    assert(highs==unsigned(!dry));
    std::cout<<output;
    return 0;
}
