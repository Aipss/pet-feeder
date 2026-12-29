// Host doubles only. Never compiled in either firmware.
#ifdef ESP_PLATFORM
#error host-only
#endif
#include <chrono>
#include <unistd.h>
#include <poll.h>
int main(int argc,char**argv) {
    assert(argc==2);
    const std::string mode=argv[1];
    initialize();
    assert(!highs && pins.input_only() && !pins.read());
    using namespace std::chrono;
    const auto start=steady_clock::now();
    int64_t next=10000;
    for (int i=0;i<3000;i++) {
        pollfd p={STDIN_FILENO,POLLIN,0};
        int k=poll(&p,1,2);
        if (k<0 || p.revents&(POLLHUP|POLLERR)) break;
        const auto t=duration_cast<microseconds>(steady_clock::now()-start).count()+1000;
        if (t>2500000) break;
        while (next<=t) {
            now=next;
            if (mode=="transient" && guard.phase==power::Phase::on && now>=guard.deadline)
                force_input=true;
            tick();
            if (force_input) { force_input=false; regs[2]=0; }
            report();
            next+=10000;
        }
        now=t;
        if (k) {
            char buf[128];
            const int n=read(STDIN_FILENO,buf,sizeof(buf));
            if (n<=0) break;
            feed(std::string(buf,n));
        }
        if (mode=="sealed") assert(!highs);
        assert(highs<=1);
        drain();
        if (!output.empty()) {
            std::cout<<output<<std::flush;
            output.clear();
        }
    }
    return 0;
}
