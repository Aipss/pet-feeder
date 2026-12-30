#pragma once

#include "protocol.hpp"

#ifdef ESP_PLATFORM
#include "sdkconfig.h"
#endif
namespace petfeeder::onenet {
#if CONFIG_PETFEEDER_SENSE_IOT
inline constexpr unsigned subscription_count = 2;
void trace_property(uint64_t id, const char *stage, int code);
#else
inline constexpr unsigned subscription_count = 4;
#endif
enum class Action { None, Start, Stop };

class Link {
public:
    Link(bool enabled, bool configured, bool remote);
    Action poll(int64_t now, bool ip_valid, bool utc_valid, bool token_valid);
    void connected(int64_t now);
    void suback(uint8_t index, bool granted, int64_t now);
    void fail(Error error, int64_t now);
    void stop();
    CloudState &state() { return state_; }
private:
    void phase(Phase phase, Error error);
    CloudState state_;
    uint8_t subscribed_ = 0;
    int64_t deadline_ = 0;
    int64_t retry_at_ = 0;
    uint32_t backoff_ = 1000;
    bool client_ = false;
    Error fatal_ = Error::None;
};

enum class Report { Property, Event };
class Acks {
public:
    explicit Acks(CloudState &state) : state_(state) {}
    Stats &stats(Report type);
    bool available() const;
    bool submitted(Report type, uint64_t id, int packet, int64_t now);
    void puback(int packet);
    void reply(Report type, uint64_t id, int code, int64_t now);
    void expire(int64_t now);
    void disconnect();
private:
    struct Entry {
        uint64_t id = 0;
        int64_t deadline = 0;
        int packet = 0;
        Report type = Report::Property;
        bool broker = false;
        bool application = false;
    };
    void prune(Entry &entry);
    CloudState &state_;
    std::array<Entry, 4> outstanding_{};
};

// Persist the most recent command and strictly enforce a device-wide monotonic
// ID across feeds and cancels. Older IDs cannot execute, even after reboot.
struct Journal {
    int64_t created_utc = 0;
    uint64_t id = 0;
    uint64_t target_id = 0;
    uint32_t version = 0x4f4e0001;
    uint32_t mg = 0;
    uint32_t cancel = 0;
    uint32_t reserved = 0;
};
static_assert(sizeof(Journal) == 40);
bool valid_journal(const Journal &journal);
void apply_feeding_result(const feeding::FeedingState &feeding, const dispense::DispenseState &dispense,
                          int64_t min_time, ResultEvent &event);

class CommandPort {
public:
    virtual bool persist(const Journal &journal) = 0;
    virtual bool ready_to_submit(int64_t) { return true; }
    virtual feeding::Submit feed(feeding::Request request) = 0;
    virtual feeding::Submit cancel(uint64_t id) = 0;
protected:
    ~CommandPort() = default;
};

class Remote {
public:
    explicit Remote(CommandPort &port) : port_(port) {}
    void restore(const Journal &journal, bool ok);
    CommandState handle(const Service &service, bool retained, bool enabled, bool online,
                        bool utc_valid, int64_t utc, int64_t now, bool feeding_busy);
    bool observe(const feeding::FeedingState &feeding, const dispense::DispenseState &dispense,
                 int64_t now, ResultEvent &result);
    uint64_t id() const { return active_.id ? active_.id : status_id_; }
    CommandState status() const { return status_; }
private:
    CommandPort &port_;
    Journal journal_;
    Command active_;
    int64_t submitted_ms_ = 0;
    uint64_t status_id_ = 0;
    bool storage_ok_ = false;
    CommandState status_ = CommandState::None;
};
}
