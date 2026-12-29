#include "capture.hpp"
#include <cassert>
#include <cstdio>
using namespace pad2;
int main() {
    unsigned n=0;
    for (unsigned frames=3;frames<=15;frames++) {
        for (unsigned us=1300;us<=1700;us++) {
            Report r{};
            r.hz=80000000;
            r.before_low=r.after_low=r.unchanged=true;
            r.elapsed_us=frames*20000+24000;
            for (unsigned i=0;i<frames;i++) {
                uint32_t start=0xffff0000u+1600000*i;
                r.edges[r.count++]={start,true};
                r.edges[r.count++]={start+us*80,false};
            }
            assert(check(r,us,frames,0,0));
            assert(r.high[0]==us*80 && r.high[frames-1]==us*80 && r.period[frames-2]==1600000);
            ++n;
            for (int j=0;j<12;j++) {
                auto bad=r;
                switch(j) {
                    case 0: bad.edges[0].rise=false; break;
                    case 1: bad.edges[1].ticks-=200; break;
                    case 2: bad.edges[bad.count-1].ticks+=200; break;
                    case 3: bad.edges[2].ticks+=300; bad.edges[3].ticks+=300; break;
                    case 4: --bad.count; break;
                    case 5: bad.after_low=false; break;
                    case 6: bad.before_low=false; break;
                    case 7: bad.overflow=true; break;
                    case 8: bad.unchanged=false; break;
                    case 9: bad.hz=40000000; break;
                    case 10: bad.elapsed_us=500001; break;
                    case 11: bad.edges[bad.count-1].rise=true; break;
                }
                assert(!check(bad,us,frames,80,80));
            }
        }
    }
    printf("PASS synthetic PAD capture math: %u valid windows, %u negative cases incl. endpoints, wrap, lost edges, timing, route and overflow\n",n,12*n);
}
