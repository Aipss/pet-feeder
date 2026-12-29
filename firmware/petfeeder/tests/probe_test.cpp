#include <initializer_list>
#include "../main/probe_frame.hpp"
#include <cstdlib>
using petfeeder::probe::Frame;
int main() {
    Frame a{}, b{};
    int seen = 0;
    auto emit = [&](auto data, unsigned n, auto dt, int) {
        if (n != 2 || data[0] != 'a' || data[1] != 'b' || dt != -1) std::abort();
        ++seen;
    };
    a.push('a', 20, emit);
    b.push(0, 25, emit);
    a.push('b', 30, emit);
    a.push(13, 31, emit);
    a.push(10, 32, emit);
    b.tick(4000);
    for(int i=0;i<129;++i) b.push('x',4010,emit);
    b.push(10,4020,emit);
    for(char ch : {'a','b','\n'}) b.push(ch,5000,emit);
    return seen != 2 || a.frames != 1 || b.frames != 1 || b.bad != 1 ||
           b.timeout != 1 || b.overflow != 1 || a.overflow;
}
