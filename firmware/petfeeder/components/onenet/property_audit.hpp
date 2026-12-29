#pragma once
#include <cstdint>
#include <cstring>

namespace petfeeder::onenet {
// Single writer on the OneNET task. No control decisions use these observations.
struct PropertyAudit {
    struct Counts { unsigned scheduled{}, sent{}, confirmed{}; };
    Counts periodic{}, event{};
    unsigned failed{}, timeout{}, duplicate{}, late{}, unmatched{}, disconnected{}, preempted{};
    int64_t due=-1, log_due=0;
    enum class State : uint8_t { Empty, Pending, Answered, Timeout, Disconnected };
    struct Entry { uint64_t id{}; State state{}; bool periodic{}; };
    Entry history[8]{};
    unsigned head{};

    // Mirror the moving report deadline. Extend it over outages without
    // modifying Reports::next_property or scheduling catch-up transmissions.
    int64_t poll(int64_t now, unsigned interval) {
        if (due<0) due=now+interval;
        if (now<due) return -1;
        const auto elapsed=(now-due)/interval+1;
        periodic.scheduled+=unsigned(elapsed);
        due+=elapsed*interval;
        return due-interval;
    }
    void attempt(uint64_t id, bool regular, bool submitted, int64_t next) {
        if (!regular) {
            ++event.scheduled;
            if (next>due) ++preempted;
        }
        due=next;
        if (!submitted) { ++failed; return; }
        ++(regular ? periodic : event).sent;
        // At most four pending IDs in Acks. Never evict one of them.
        for (unsigned i=0;i<8;++i) {
            auto &row=history[head++%8];
            if (row.state!=State::Pending) {
                row={id,State::Pending,regular};
                return;
            }
        }
    }
    void observe(uint64_t id, const char *stage, int code) {
        for (auto &row:history) {
            if (!id || row.id!=id) continue;
            if (!std::strcmp(stage,"UNMATCHED")) {
                if (row.state==State::Answered) ++duplicate;
                else if (row.state==State::Timeout) ++late;
                else ++unmatched;
            } else if (row.state==State::Pending) {
                if (!std::strcmp(stage,"REPLY")) {
                    row.state=State::Answered;
                    if (code==200) ++(row.periodic ? periodic : event).confirmed;
                } else if (!std::strcmp(stage,"TIMEOUT")) {
                    row.state=State::Timeout;
                    ++timeout;
                } else if (!std::strcmp(stage,"DISCONNECT")) {
                    row.state=State::Disconnected;
                    ++disconnected;
                }
            }
            return;
        }
        if (!std::strcmp(stage,"UNMATCHED")) ++unmatched;
    }
};
}
