#include "inhibit.hpp"
#include <cstdio>
using namespace petfeeder::servo;
struct Mock {
    bool readback = true, timer_ok = true, pause_ok = true;
    int lows = 0, timers = 0, pauses = 0;
    bool low() { ++lows; return readback; }
    bool timer(Timing t) { ++timers; return timer_ok && t.hz == 50 && t.bits == 14; }
    bool pause() { ++pauses; return pause_ok; }
    Result reject(const char *, Result reason) { return reason; }
};
#define CHECK(x) do { if (!(x)) { std::puts(#x); return 1; } } while (0)
int main() {
    constexpr Timing t{50,14};
    Mock m;
    Inhibit g(m);
    CHECK(!g.enabled() && g.enable() == Result::locked && !m.timers);
    CHECK(g.init(t) == Result::ok && m.pauses == 1 && m.timers == 1);
    CHECK(g.enable() == Result::locked && g.output(1234) == Result::locked);
    CHECK(g.stop() == Result::ok && m.pauses == 2);
    int before = m.lows;
    CHECK(g.off() == Result::ok && m.lows == before + 1);
    CHECK(g.output(20000) == Result::invalid && g.fault() && m.pauses == 3);
    CHECK(g.output(1234) == Result::fault && g.enable() == Result::fault);
    CHECK(g.init(t) == Result::fault && m.timers == 1);
    for (int i = 0; i < 5; ++i) {
        Mock h;
        h.readback = i != 0;
        h.timer_ok = i != 1;
        h.pause_ok = i != 2;
        Inhibit f(h);
        CHECK(f.init(i == 3 ? Timing{0,14} : i == 4 ? Timing{50,32} : t) == Result::fault);
        CHECK(!f.enabled() && f.fault() && h.lows >= 2 && f.output(1) == Result::fault);
        CHECK(h.timers == (i == 1 || i == 2));
    }
}
