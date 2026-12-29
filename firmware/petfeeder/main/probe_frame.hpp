#pragma once
#include <cstdint>

namespace petfeeder::probe {
struct Frame {
    uint8_t data[128]{};
    unsigned used{}, frames{}, bad{}, overflow{}, timeout{}, suppressed{};
    int64_t last{}, previous{}, next_log{};
    bool dropping{}, abnormal{};

    void tick(int64_t now) {
        if (now - last < 3000) return;
        ++timeout;
        if (used) ++bad;
        used = 0;
        dropping = abnormal = false;
        last = now;
    }

    template<class Emit>
    void push(uint8_t ch, int64_t now, Emit emit) {
        tick(now);
        last = now;
        if (ch == 13 || ch == 10) {
            if (used && !dropping) {
                ++frames;
                if (abnormal) ++bad;
                if (now >= next_log) {
                    emit(data, used, previous ? now - previous : -1, ch);
                    next_log = now + 250;
                } else ++suppressed;
                previous = now;
            }
            used = 0;
            dropping = abnormal = false;
        } else if (!dropping) {
            if (used == sizeof(data)) {
                ++overflow;
                used = 0;
                dropping = true;
            } else {
                data[used++] = ch;
                abnormal |= ch < 32 || ch > 126;
            }
        }
    }
};
}
