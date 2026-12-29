#include "bridge.hpp"
struct Probe {
    struct Action {uint64_t command_id;};
    Action &intent(act06::sv::Command,int64_t);
    uint64_t id();
    void submitted(uint32_t,int64_t);
    void stopped(act06::StopReply,int64_t);
};
template struct d03::Bridge<Probe>;
char ledger_bytes[sizeof(petfeeder::feeding::Ledger)];
char adapter_bytes[sizeof(act06::Adapter)];
char bridge_bytes[sizeof(d03::Bridge<Probe>)];
