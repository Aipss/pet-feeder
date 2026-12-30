#include "controller.hpp"

#include <algorithm>

namespace petfeeder::onenet {
namespace {
Command command_of(const Journal &j)
{
    return {j.id, j.target_id, j.created_utc, j.mg, j.cancel != 0};
}

CommandState result_of(feeding::Submit status)
{
    switch (status) {
    case feeding::Submit::Queued: return CommandState::Queued;
    case feeding::Submit::Busy: return CommandState::Busy;
    case feeding::Submit::Duplicate: return CommandState::Duplicate;
    case feeding::Submit::Disabled: return CommandState::Disabled;
    default: return CommandState::Rejected;
    }
}
}

Link::Link(bool enabled, bool configured, bool remote)
{
    state_.enabled = enabled;
    state_.configured = configured;
    state_.remote_enabled = enabled && remote;
    if (enabled) phase(configured ? Phase::WaitingNetwork : Phase::Unconfigured,
                       configured ? Error::None : Error::Configuration);
}

void Link::phase(Phase next, Error error)
{
    state_.phase = next;
    state_.error = error;
    state_.subscribed = next == Phase::Online;
}

Action Link::poll(int64_t now, bool ip, bool utc, bool token)
{
    if (!state_.enabled || !state_.configured) {
        if (!client_) return Action::None;
        client_ = false;
        return Action::Stop;
    }
    if (!ip || !utc || !token || fatal_ != Error::None) {
        if (fatal_ != Error::None) phase(Phase::Fault, fatal_);
        else if (!ip) phase(Phase::WaitingNetwork, Error::Network);
        else if (!utc) phase(Phase::WaitingTime, Error::Time);
        else phase(Phase::Unconfigured, Error::TokenExpired);
        if (!client_) return Action::None;
        client_ = false;
        return Action::Stop;
    }
    if ((state_.phase == Phase::Connecting || state_.phase == Phase::Subscribing) && now >= deadline_) {
        fail(state_.phase == Phase::Subscribing ? Error::Subscription : Error::Transport, now);
    }
    if (state_.phase == Phase::RetryWait || state_.phase == Phase::Fault) {
        if (client_) {
            client_ = false;
            return Action::Stop;
        }
        if (now < retry_at_ || fatal_ != Error::None) return Action::None;
    }
    if (client_) return Action::None;
    // WaitingNetwork/WaitingTime can replace RetryWait while the IP flaps.
    if (now < retry_at_) {
        phase(Phase::RetryWait, state_.error);
        return Action::None;
    }
    client_ = true;
    subscribed_ = 0;
    deadline_ = now + 12000;
    phase(Phase::Connecting, Error::None);
    return Action::Start;
}

void Link::connected(int64_t now)
{
    if (state_.phase != Phase::Connecting) return;
    phase(Phase::Subscribing, Error::None);
    deadline_ = now + 5000;
}

void Link::suback(uint8_t index, bool granted, int64_t now)
{
    if (state_.phase != Phase::Subscribing || index >= subscription_count) return;
    if (!granted) return fail(Error::Subscription, now);
    subscribed_ |= uint8_t{1} << index;
    if (subscribed_ == (1U << subscription_count) - 1) {
        phase(Phase::Online, Error::None);
        backoff_ = 1000;
    }
}

void Link::fail(Error error, int64_t now)
{
    if (!client_ || state_.phase == Phase::Fault) return;
    if (error == Error::Authentication || error == Error::Tls || error == Error::Configuration) {
        fatal_ = error;
        phase(Phase::Fault, error);
    } else if (state_.phase != Phase::RetryWait) {
        retry_at_ = now + backoff_;
        backoff_ = std::min<uint32_t>(30000, backoff_ * 2);
        phase(Phase::RetryWait, error);
    }
}

void Link::stop()
{
    state_.enabled = false;
    state_.remote_enabled = false;
    phase(Phase::Disabled, Error::None);
}

Stats &Acks::stats(Report type)
{
    return type == Report::Property ? state_.properties : state_.events;
}

bool Acks::available() const
{
    return state_.pending < outstanding_.size();
}

bool Acks::submitted(Report type, uint64_t id, int packet, int64_t now)
{
    for (auto &entry : outstanding_) {
        if (!entry.id && id && packet > 0) {
            entry = {id, now + 8000, packet, type};
            ++state_.pending;
            ++stats(type).submitted;
            return true;
        }
    }
    ++stats(type).dropped;
    return false;
}

void Acks::prune(Entry &entry)
{
    entry = {};
    --state_.pending;
}

void Acks::puback(int packet)
{
    for (auto &entry : outstanding_) {
        if (entry.id && entry.packet == packet && !entry.broker) {
            entry.broker = true;
            ++stats(entry.type).broker_ack;
            if (entry.application) prune(entry);
            return;
        }
    }
}

void Acks::reply(Report type, uint64_t id, int code, int64_t now)
{
    for (auto &entry : outstanding_) {
        if (entry.id && entry.id == id && entry.type == type && !entry.application &&
            now < entry.deadline) {
            entry.application = true;
#if CONFIG_PETFEEDER_SENSE_IOT
            if (type == Report::Property) trace_property(id, "REPLY", code);
#endif
            if (code == 200) {
                ++stats(type).accepted;
                state_.last_success_ms = now;
            } else {
                ++stats(type).rejected;
            }
            if (entry.broker) prune(entry);
            return;
        }
    }
#if CONFIG_INT01B
    if (type == Report::Property) trace_property(id, "UNMATCHED", code);
#endif
}

void Acks::expire(int64_t now)
{
    for (auto &entry : outstanding_) {
        if (entry.id && now >= entry.deadline) {
            if (!entry.application) {
                ++stats(entry.type).timeout;
#if CONFIG_PETFEEDER_SENSE_IOT
                if (entry.type == Report::Property) trace_property(entry.id, "TIMEOUT", -1);
#endif
            }
            prune(entry);
        }
    }
}

void Acks::disconnect()
{
    for (auto &entry : outstanding_) {
        if (entry.id) {
            if (!entry.application) {
                ++stats(entry.type).dropped;
#if CONFIG_PETFEEDER_SENSE_IOT
                if (entry.type == Report::Property) trace_property(entry.id, "DISCONNECT", -1);
#endif
            }
            prune(entry);
        }
    }
}

bool valid_journal(const Journal &j)
{
    if (j.version != Journal{}.version || j.reserved || j.cancel > 1 || j.id > max_id) return false;
    if (!j.id) return !j.created_utc && !j.target_id && !j.cancel && !j.mg;
    if (!fresh_command(j.created_utc, j.created_utc)) return false;
    return j.cancel ? j.target_id && j.target_id < j.id && !j.mg :
           !j.target_id && j.mg >= 5000 && j.mg <= 50000;
}

void Remote::restore(const Journal &journal, bool ok)
{
    storage_ok_ = ok && valid_journal(journal);
    if (storage_ok_) { journal_ = journal; status_id_ = journal.id; }
}

CommandState Remote::handle(const Service &s, bool retained, bool enabled, bool online,
                            bool utc_valid, int64_t utc, int64_t now, bool feeding_busy)
{
    if (!s.valid || retained) return CommandState::Invalid;
    if (!enabled || !online) return CommandState::Disabled;
    const auto &cmd = s.command;
    if (!utc_valid || !fresh_command(utc, cmd.created_utc)) return CommandState::Expired;
    if (!storage_ok_) return CommandState::Storage;
    if (cmd.id == active_.id && active_.id) {
        return cmd == active_ ? CommandState::Duplicate : CommandState::Conflict;
    }
    if (cmd.id == journal_.id) {
        return cmd == command_of(journal_) ? CommandState::Duplicate : CommandState::Conflict;
    }
    if (cmd.id < journal_.id) return CommandState::Duplicate;
    if (!cmd.cancel && (active_.id || feeding_busy)) return CommandState::Busy;
    const Journal next{cmd.created_utc, cmd.id, cmd.target_id, journal_.version,
                       cmd.grams_milli, cmd.cancel ? 1u : 0u};
    if (!valid_journal(next)) return CommandState::Invalid;
    if (!port_.persist(next)) {
        storage_ok_ = false;
        return CommandState::Storage;
    }
    journal_ = next;
    if (!port_.ready_to_submit(cmd.created_utc)) return CommandState::Expired;
    const auto result = result_of(cmd.cancel ? port_.cancel(local_id(cmd.target_id)) :
        port_.feed({local_id(cmd.id), feeding::Source::RemoteManual,
                    static_cast<float>(cmd.grams_milli) / 1000.0f, now, 0}));
    if (!cmd.cancel) {
        status_ = result;
        status_id_ = cmd.id;
        if (result == CommandState::Queued) {
            active_ = cmd;
            submitted_ms_ = now;
        }
    }
    return result;
}

void apply_feeding_result(const feeding::FeedingState &f, const dispense::DispenseState &d,
                          int64_t min_time, ResultEvent &result)
{
    result.source = f.source;
    result.dispense_id = f.dispense_id;
    result.reason = static_cast<int>(f.dispense_reason);
    if (f.last_outcome == dispense::Outcome::Success && f.ledger_trusted && !f.uncertain &&
        f.reserved_count == 0 && !f.fault_locked) result.result = CommandState::Success;
    else if (f.last_outcome == dispense::Outcome::Cancelled) result.result = CommandState::Cancelled;
    else if (f.last_outcome == dispense::Outcome::Rejected) result.result = CommandState::Rejected;
    else result.result = CommandState::Failed;
    if (d.request_id && d.request_id == f.dispense_id && d.updated_ms >= min_time &&
        d.phase == dispense::Phase::Finished && d.final_measurement_valid) {
        result.measured = true;
        result.bowl = d.bowl_delta_g;
        result.hopper = d.hopper_delta_g;
        result.error = d.error_g;
    }

}

bool Remote::observe(const feeding::FeedingState &f, const dispense::DispenseState &d,
                     int64_t now, ResultEvent &result)
{
    if (!active_.id) return false;
    const auto id = local_id(active_.id);
    result = {};
    result.command_id = active_.id;
    result.grams_milli = active_.grams_milli;
    result.elapsed_ms = static_cast<uint32_t>(now - submitted_ms_);
    const bool current = f.updated_ms >= submitted_ms_ && f.request_id == id &&
                         f.source == feeding::Source::RemoteManual;
    if (current && f.active) {
        status_ = d.active && d.request_id == f.dispense_id ? CommandState::Started : CommandState::Approved;
    } else if (current && f.last_outcome != dispense::Outcome::None) {
        apply_feeding_result(f, d, submitted_ms_, result);
    } else if (f.updated_ms >= submitted_ms_ && f.decision_request_id == id &&
               f.last_rejection != feeding::Block::None) {
        result.result = CommandState::Rejected;
        result.reason = 1000 + static_cast<int>(f.last_rejection);
    }
    if (result.result == CommandState::None && now - submitted_ms_ >= 27000) {
        result.result = CommandState::Unknown;
    }
    if (result.result == CommandState::None) return false;
    status_ = result.result;
    active_ = {};
    return true;
}
}
