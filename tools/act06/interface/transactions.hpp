#pragma once
#include "actuator_port.hpp"
#include <array>
#include <stdexcept>

namespace act06 {
enum class Execution { QUEUED, RUNNING, COMPLETED, FAILED, CANCELLED, INTERRUPTED };
enum class Confirmation { NOT_REQUESTED, STOP_PENDING, DIGITAL_STOP_CONFIRMED,
                          PHYSICAL_STOP_CONFIRMED, STOP_UNKNOWN };
enum class StopResult { STOP_REQUESTED, STOP_IN_PROGRESS, ALREADY_STOPPED, STOP_CONFIRMED,
                        STOP_UNKNOWN, TRANSPORT_ERROR, STALE_SESSION, INVALID };
enum class Lookup { FOUND, PENDING, NOT_FOUND, EXPIRED, STALE_SESSION, TRANSPORT_ERROR, QUERY_TIMEOUT };
enum class Delivery { Immediate, Pending, Disconnected };
enum class Cause { None, ExecutionTimeout, StopTimeout, Disconnect, Reset, Clock };
struct Command {
    uint64_t boot_id{}, business_request_id{}, command_id{};
    Action action{Action::QUERY};
    uint32_t duration_ms{100};
    int64_t requested_at_ms{};
    Source source{Source::Operator};
    bool same(const Command &b) const {
        return boot_id==b.boot_id && business_request_id==b.business_request_id &&
            command_id==b.command_id && action==b.action && duration_ms==b.duration_ms &&
            requested_at_ms==b.requested_at_ms && source==b.source;
    }
};
struct Submission { Result result; uint32_t ticket{}; bool replay{}; };
struct StopReply { StopResult result; uint32_t ticket{}; };
struct Record {
    Command command{};
    Mode backend{Mode::REAL_LOCKED};
    uint32_t ticket{}, target_ticket{};
    uint64_t event_seq{};
    int64_t timestamp_ms{};
    Result submission{Result::ACCEPTED};
    Execution execution{Execution::QUEUED};
    Confirmation stop{Confirmation::NOT_REQUESTED};
    Cause cause{Cause::None};
    bool acknowledged{}, ack_timeout{};
    State evidence{};
};
struct Reply { Lookup status; std::optional<Record> record{}; };
struct Snapshot {
    uint64_t boot_id;
    uint32_t last_ticket, action_ticket;
    bool recovery_required;
    State state;
};
struct Change {
    uint64_t boot_id, business_request_id, command_id;
    uint32_t ticket, target_ticket;
    uint64_t event_seq;
    int64_t timestamp_ms;
    Mode backend;
    Execution execution;
    Confirmation stop;
};

// Single serialized owner per Port. No transport, real signing or automatic retries.
class Transactions {
public:
    static constexpr unsigned capacity=32;
    static constexpr int64_t ack_ms=250, stop_ms=100, query_ms=50;
private:
    Port &port;
    uint64_t boot, high{}, seq{};
    uint32_t last{}, action{}, stopping{};
    bool recovery{}, disconnected{};
    std::array<Record,capacity> cache{};
    std::vector<Change> changes;
    std::optional<Record> interrupted;
    Record &slot(uint32_t t) { return cache[t%capacity]; }
    void publish(Record &r,int64_t at,bool capture=true) {
        r.timestamp_ms=at;
        r.event_seq=++seq;
        r.backend=port.state().mode;
        if (capture) r.evidence=port.state();
        changes.push_back({boot,r.command.business_request_id,r.command.command_id,
            r.ticket,r.target_ticket,seq,at,r.backend,r.execution,r.stop});
    }
    Record &allocate(Command c) {
        auto &r=slot(++last);
        r=Record{};
        r.command=c;
        r.ticket=last;
        return r;
    }
    static bool pending(const Record &r) {
        return r.execution==Execution::RUNNING || r.execution==Execution::QUEUED;
    }
    bool cutoff_due(int64_t now) {
        if (!action || !pending(slot(action))) return false;
        auto &a=slot(action);
        if (now<a.command.requested_at_ms || now-a.command.requested_at_ms<185) return false;
        port.tick(port.state().session_id,a.command.command_id,now);
        a.execution=Execution::FAILED;
        a.cause=Cause::ExecutionTimeout;
        a.stop=Confirmation::DIGITAL_STOP_CONFIRMED;
        recovery=true;
        publish(a,now);
        return true;
    }
    void resolve_stop(int64_t now, Cause why) {
        auto &st=slot(stopping);
        const bool unknown=why!=Cause::None;
        if (unknown) {
            recovery=true;
            disconnected=why==Cause::Disconnect;
            port.reset_model(true);
        } else {
            port.stop(now);
        }
        st.stop=unknown ? Confirmation::STOP_UNKNOWN :
                port.state().digital_low_confirmed ? Confirmation::DIGITAL_STOP_CONFIRMED :
                                                     Confirmation::NOT_REQUESTED;
        st.cause=why;
        st.execution=unknown ? Execution::INTERRUPTED : Execution::COMPLETED;
        st.acknowledged=!unknown;
        if (st.target_ticket) {
            auto &r=slot(st.target_ticket);
            if (pending(r)) {
                r.execution=unknown ? Execution::INTERRUPTED : Execution::CANCELLED;
                r.cause=why;
            }
            r.stop=st.stop;
            publish(r,now);
        }
        publish(st,now);
    }
public:
    explicit Transactions(Port &p,uint64_t boot_id=1,uint32_t simulated_counter=0)
      :port(p),boot(boot_id),last(simulated_counter) {
        if (!boot || (simulated_counter && p.state().mode!=Mode::SIMULATION))
            throw std::invalid_argument("invalid boot or fixture");
    }
    Transactions(const Transactions&)=delete;
    Transactions& operator=(const Transactions&)=delete;
    Snapshot snapshot() const {
        Snapshot view{boot,last,action,recovery,port.state()};
        if (recovery || (stopping && pending(cache[stopping%capacity]))) {
            view.state.can_accept_next_action=false;
            view.state.next_action_block_reason=view.state.fault ?
                Result::FAULT_LATCHED : Result::REVIEW_REQUIRED;
        } else if (last>=UINT32_MAX-1 || high==UINT64_MAX) {
            view.state.can_accept_next_action=false;
            view.state.next_action_block_reason=Result::EXHAUSTED;
        }
        return view;
    }
    const auto &events() const { return changes; }
    const auto &reset_record() const { return interrupted; }
    uint64_t next_id() const { return high==UINT64_MAX ? 0 : high+1; }

    Submission submit(Command c) {
        if (c.boot_id!=boot) return {Result::STALE_SESSION};
        if (!c.command_id) return {Result::INVALID};
        if (c.command_id<=high) {
            for (const auto &r:cache) {
                if (r.ticket && r.command.action!=Action::STOP && r.command.command_id==c.command_id) {
                    if (!r.command.same(c)) return {Result::CONFLICT};
                    return {r.submission,r.ticket,true};
                }
            }
            return {Result::EXPIRED};
        }
        if (!c.business_request_id || c.action==Action::STOP || c.action==Action::QUERY ||
            c.requested_at_ms<0) return {Result::INVALID};
        if (recovery || (stopping && pending(slot(stopping)))) return {Result::REVIEW_REQUIRED};
        // Reserve the last nonzero ticket for emergency STOP. Never wrap in one boot.
        if (last>=UINT32_MAX-1) return {Result::EXHAUSTED};
        const auto result=port.submit({c.command_id,c.action,c.duration_ms,c.source,
            c.requested_at_ms,port.state().session_id,c.business_request_id,boot,last+1u});
        if (result!=Result::ACCEPTED) return {result};
        high=c.command_id;
        auto &r=allocate(c);
        action=r.ticket;
        stopping=0;
        r.execution=Execution::RUNNING;
        publish(r,c.requested_at_ms);
        return {result,r.ticket};
    }

    Reply query(uint64_t id,uint32_t t,int64_t waited_ms=0) const {
        if (id!=boot) return {Lookup::STALE_SESSION};
        if (!t || t>last) return {Lookup::NOT_FOUND};
        if (waited_ms>=query_ms) return {Lookup::QUERY_TIMEOUT};
        const auto &r=cache[t%capacity];
        if (r.ticket!=t) return {Lookup::EXPIRED};
        // Keep the last local record visible even when transport is gone.
        if (disconnected) return {Lookup::TRANSPORT_ERROR,r};
        return {pending(r)?Lookup::PENDING:Lookup::FOUND,r};
    }
    bool observe_simulation(uint64_t id,uint32_t ticket,PhysicalObservation observation) {
        if (id!=boot || !ticket || ticket!=action || recovery || pending(slot(action)) ||
            !port.record_observation(observation)) return false;
        auto &r=slot(ticket);
        publish(r,r.timestamp_ms);
        return true;
    }
    bool acknowledge(uint64_t id,uint32_t t,int64_t now) {
        if (id!=boot || !t || t!=action || disconnected) return false;
        auto &r=slot(t);
        if (now<r.timestamp_ms || r.acknowledged || r.execution==Execution::INTERRUPTED) return false;
        r.ack_timeout|=now-r.command.requested_at_ms>=ack_ms;
        r.acknowledged=true;
        publish(r,now,false);
        return true;
    }
    StopReply stop(uint64_t id,uint32_t target,int64_t now,Delivery delivery=Delivery::Immediate) {
        if (id!=boot) return {StopResult::STALE_SESSION};
        if (target!=action) return {StopResult::INVALID};
        if (now<0) now=0;
        if (action && now<slot(action).timestamp_ms) now=slot(action).timestamp_ms;
        if (stopping) {
            auto &st=slot(stopping);
            if (pending(st) && delivery==Delivery::Disconnected) {
                resolve_stop(now,Cause::Disconnect);
                return {StopResult::TRANSPORT_ERROR,stopping};
            }
            if (pending(st) && now>=st.command.requested_at_ms) {
                cutoff_due(now);
                if (now-st.command.requested_at_ms>=stop_ms) resolve_stop(now,Cause::StopTimeout);
            }
            if (pending(st)) return {StopResult::STOP_IN_PROGRESS,stopping};
            return {st.stop==Confirmation::STOP_UNKNOWN ? StopResult::STOP_UNKNOWN :
                    StopResult::ALREADY_STOPPED,stopping};
        }
        if (last==UINT32_MAX) return {StopResult::STOP_UNKNOWN};
        if (delivery!=Delivery::Disconnected) cutoff_due(now);
        const bool running=action && pending(slot(action));
        const auto business=action ? slot(action).command.business_request_id : 0;
        auto &st=allocate({boot,business,0,Action::STOP,0,now,Source::Operator});
        stopping=st.ticket;
        st.target_ticket=target;
        st.stop=Confirmation::STOP_PENDING;
        if (running) {
            slot(action).stop=st.stop;
            publish(slot(action),now);
        }
        publish(st,now);
        if (delivery==Delivery::Disconnected || disconnected || port.state().mode!=Mode::SIMULATION ||
            (recovery && !port.state().digital_low_confirmed)) {
            resolve_stop(now,Cause::Disconnect);
            return {StopResult::TRANSPORT_ERROR,stopping};
        }
        if (delivery==Delivery::Pending) return {StopResult::STOP_REQUESTED,stopping};
        resolve_stop(now,Cause::None);

        return {running ? StopResult::STOP_CONFIRMED : StopResult::ALREADY_STOPPED,stopping};
    }
    bool confirm_stop(uint64_t id,uint32_t ticket,int64_t now) {
        if (id!=boot || !ticket || ticket!=stopping || !pending(slot(ticket))) return false;
        const auto start=slot(ticket).command.requested_at_ms;
        if (now<start) return false;
        cutoff_due(now);
        if (now-start>=stop_ms) { resolve_stop(now,Cause::StopTimeout); return false; }
        resolve_stop(now,Cause::None);
        return true;
    }
    Result advance(uint64_t id,uint32_t ticket,int64_t now,bool link=true) {
        if (id!=boot) return Result::STALE_SESSION;
        if (!ticket || (ticket!=action && ticket!=stopping)) return Result::REJECTED;
        if (stopping && pending(slot(stopping))) {
            auto &st=slot(stopping);
            if (now<st.command.requested_at_ms) return Result::REJECTED;
            const bool cutoff=link && cutoff_due(now);
            if (!link || now-st.command.requested_at_ms>=stop_ms) {
                resolve_stop(now,link?Cause::StopTimeout:Cause::Disconnect);
                return link?Result::TIMEOUT:Result::FAULT_LATCHED;
            }
            return cutoff ? Result::TIMEOUT : Result::BUSY;
        }
        if (ticket!=action) return Result::REJECTED;
        auto &r=slot(action);
        if (now<r.timestamp_ms) return Result::REJECTED;
        const bool late=!r.acknowledged && !r.ack_timeout &&
                        now-r.command.requested_at_ms>=ack_ms;
        r.ack_timeout|=late;
        if (pending(r)) {
            const auto result=port.tick(port.state().session_id,r.command.command_id,now,link);
            const auto &s=port.state();
            if (s.phase==Phase::Fault) {
                r.execution=link?Execution::FAILED:Execution::INTERRUPTED;
                r.cause=!link?Cause::Disconnect:result==Result::TIMEOUT?Cause::ExecutionTimeout:Cause::Clock;
                disconnected=!link;
                recovery=true;
            } else if (s.phase==Phase::Review) r.execution=Execution::COMPLETED;
            if (!pending(r)) r.stop=s.digital_low_confirmed?Confirmation::DIGITAL_STOP_CONFIRMED:
                                                      Confirmation::STOP_UNKNOWN;
            publish(r,now);
            if (result!=Result::ACCEPTED) return result;
        }
        if (late) {
            publish(r,now,false);
            return Result::TIMEOUT;
        }
        return Result::ACCEPTED;
    }
    bool reset(uint64_t new_boot,int64_t now) {
        if (port.state().mode!=Mode::SIMULATION || new_boot<=boot) return false;
        if ((action && pending(slot(action))) || (stopping && pending(slot(stopping)))) {
            const bool unfinished_action=action && pending(slot(action));
            recovery=true;
            port.reset_model(true);
            if (stopping && pending(slot(stopping))) resolve_stop(now,Cause::Reset);
            else {
                auto &r=slot(action);
                r.execution=Execution::INTERRUPTED;
                r.cause=Cause::Reset;
                r.stop=Confirmation::STOP_UNKNOWN;
                publish(r,now);
            }
            interrupted=slot(unfinished_action?action:stopping);
        }
        recovery|=port.state().fault || port.state().review_required;
        port.reset_model(recovery);
        boot=new_boot;
        high=seq=last=action=stopping=0;
        cache={};
        disconnected=false;
        return true;
    }
};
}
