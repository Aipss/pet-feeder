#pragma once

#include "cloud_state.hpp"
#include "system_state.hpp"

#include <array>
#include <cstddef>
#include <string_view>

namespace petfeeder::onenet {
inline constexpr std::size_t max_payload = 4096;
inline constexpr uint64_t max_id = 9999999999999ULL;
inline constexpr uint64_t remote_namespace = uint64_t{1} << 62;
constexpr uint64_t local_id(uint64_t remote_id) { return remote_namespace | remote_id; }

enum class Topic : uint8_t {
    Property, PropertyReply, Event, EventReply, Feed, FeedReply, Cancel, CancelReply, Count, Invalid
};

struct Topics {
    std::array<std::array<char, 160>, static_cast<unsigned>(Topic::Count)> names{};
    bool init(std::string_view product, std::string_view device);
    const char *get(Topic topic) const { return names[static_cast<unsigned>(topic)].data(); }
    Topic match(std::string_view topic) const;
};

bool valid_broker(std::string_view product, std::string_view host);
int64_t token_expiry(std::string_view product, std::string_view device, std::string_view token);

struct Frame {
    std::array<char, max_payload + 1> bytes{};
    std::size_t size = 0;
    Topic topic = Topic::Invalid;
    bool retained = false;
};
enum class FragmentResult { Pending, Complete, Invalid };
class Assembly {
public:
    FragmentResult push(Topic topic, bool retained, int total, int offset,
                        const char *bytes, int size);
    void reset();
    const Frame &frame() const { return frame_; }
private:
    Frame frame_;
    int total_ = 0;
    int received_ = 0;
};

struct Command {
    uint64_t id = 0;
    uint64_t target_id = 0;
    int64_t created_utc = 0;
    uint32_t grams_milli = 0;
    bool cancel = false;
    bool operator==(const Command &other) const;
};

struct Service {
    std::array<char, 14> message_id{};
    Command command;
    bool valid = false;
};
Service decode_service(Topic topic, std::string_view payload);
bool decode_reply(std::string_view payload, uint64_t &id, int &code);
bool fresh_command(int64_t utc, int64_t created);

struct Snapshot {
    system_state::VisionSnapshot vision;
    system_state::WeightState weight;
    system_state::EnvironmentState environment;
    servo::ServoState servo;
    dispense::DispenseState dispense;
    feeding::FeedingState feeding;
    network::NetworkState net;
    time_service::TimeState time;
};
int fault_reason(const Snapshot &state);

struct Payload {
    std::array<char, 1536> text{};
    std::size_t size = 0;
    bool add(const char *format, ...) __attribute__((format(printf, 2, 3)));
};

struct ResultEvent {
    uint64_t command_id = 0;
    uint32_t dispense_id = 0;
    uint32_t elapsed_ms = 0;
    uint32_t grams_milli = 0;
    bool measured = false;
    float bowl = 0;
    float hopper = 0;
    float error = 0;
    feeding::Source source = feeding::Source::RemoteManual;
    CommandState result = CommandState::None;
    int reason = 0;
};

bool valid_weight(const system_state::WeightChannelState &w);
struct SampleTimes {
    int64_t hopper, bowl, environment, vision;
};
SampleTimes sample_times(const Snapshot &s, int64_t utc_ms, int64_t monotonic_ms);
bool properties(Payload &payload, uint64_t id, const Snapshot &state, const SampleTimes *times = nullptr);
bool event_result(Payload &payload, uint64_t id, const ResultEvent &event);
bool event_fault(Payload &payload, uint64_t id, int reason);
bool service_reply(Payload &payload, const Service &service, CommandState status);
}
