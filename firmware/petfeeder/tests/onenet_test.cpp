#include "controller.hpp"
#include "cJSON.h"

#include <cstdlib>
#include <iostream>
#include <limits>

using namespace petfeeder;
using namespace petfeeder::onenet;

#define CHECK(x) do { if (!(x)) { std::cerr << __LINE__ << ": " << #x << '\n'; std::exit(1); } } while (false)

#if CONFIG_PETFEEDER_SENSE_IOT
static_assert(subscription_count == 2);
static int traces;
void petfeeder::onenet::trace_property(uint64_t, const char *, int) { ++traces; }
#else
static_assert(subscription_count == 4);
#endif
namespace {
constexpr int64_t utc = 1760000000;
constexpr std::string_view request = R"({"id":"000","version":"1.0","params":{"request_id":"11","target_g":20.125,"created_utc":1760000000}})";

void wire()
{
    Topics topics;
    CHECK(topics.init("prod", "cam"));
    CHECK(!topics.init("bad/#", "cam"));
    CHECK(topics.match("$sys/prod/cam/thing/service/feed_once/invoke") == Topic::Feed);
    CHECK(topics.match("$sys/prod/other/thing/service/feed_once/invoke") == Topic::Invalid);
    CHECK(valid_broker("prod", "mqttstls.heclouds.com"));
    CHECK(valid_broker("prod", "prod.mqttstls.acc.cmcconenet.cn"));
    CHECK(!valid_broker("prod", "127.0.0.1"));
    CHECK(token_expiry("p", "d", "version=2018-10-31&res=products%2Fp%2Fdevices%2Fd&et=1760000000&method=sha256&sign=placeholder") == utc);
    CHECK(!token_expiry("p", "x", "version=2018-10-31&res=products%2Fp%2Fdevices%2Fd&et=1760000000&method=sha256&sign=placeholder"));

    Assembly assembly;
    const int size = static_cast<int>(request.size());
    CHECK(assembly.push(Topic::Feed, true, size, 0, request.data(), 15) == FragmentResult::Pending);
    CHECK(assembly.push(Topic::Invalid, false, size, 15, request.data() + 15, size - 15) == FragmentResult::Complete);
    CHECK(assembly.frame().retained && assembly.frame().size == request.size());
    CHECK(assembly.push(Topic::Feed, false, 4097, 0, request.data(), 10) == FragmentResult::Invalid);
    CHECK(assembly.push(Topic::Feed, false, size, 0, request.data(), 10) == FragmentResult::Pending);
    CHECK(assembly.push(Topic::Invalid, false, size, 11, request.data(), 5) == FragmentResult::Invalid);

    CHECK(decode_service(Topic::Feed, request).valid);
    CHECK(!decode_service(Topic::Cancel, request).valid);
    CHECK(!decode_service(Topic::Feed, request.substr(0, request.size() - 1)).valid);
    for (const char *invalid : {
          R"({"id":"1","id":"2","version":"1.0","params":{}})",
          R"({"id":"1","version":42,"params":{}})",
          R"({"id":"1","version":"1.0","params":{"request_id":"2","target_g":05,"created_utc":1760000000}})",
          R"({"id":"1","version":"1.0","params":{"request_id":"2","target_g":51,"created_utc":1760000000}})",
          R"({"id":"1","version":"1.0","params":{"request_id":"2","target_g":1e999,"created_utc":1760000000}})",
          R"({"id":"1","version":"1.0","params":{"request_id":"2\u0000","target_g":20,"created_utc":1760000000}})",
          R"({"id":"1","version":"1.0","params":{"request_id":"2","target_g":20,"Target_G":30,"created_utc":1760000000}})"}) {
        CHECK(!decode_service(Topic::Feed, invalid).valid);
    }
    uint64_t id = 0;
    int code = 0;
    CHECK(decode_reply(R"({"id":"11","code":200,"msg":"ok"})", id, code));
    CHECK(id == 11 && code == 200);
    CHECK(!decode_reply(R"({"id":"11","code":200,"code":500})", id, code));
}

void transport()
{
    Link off(false, true, true);
    CHECK(off.poll(0, true, true, true) == Action::None);
    Link unconfigured(true, false, true);
    CHECK(unconfigured.state().phase == Phase::Unconfigured);
    Link link(true, true, true);
    CHECK(link.poll(0, false, true, true) == Action::None);
    CHECK(link.poll(0, true, false, true) == Action::None);
    CHECK(link.state().phase == Phase::WaitingTime);
    CHECK(link.poll(0, true, true, true) == Action::Start);
    link.connected(0);
    for (uint8_t i = 0; i < subscription_count - 1; ++i) link.suback(i, true, 0);
    CHECK(!link.state().subscribed);
    link.suback(subscription_count - 1, true, 0);
    CHECK(link.state().subscribed);
    CHECK(link.poll(1, false, true, true) == Action::Stop);
    CHECK(!link.state().subscribed);
    for (int delay : {1000, 2000, 4000, 8000, 16000, 30000, 30000}) {
        static int64_t now = 2;
        CHECK(link.poll(now, true, true, true) == Action::Start);
        link.connected(now);
        link.suback(0, false, now);
        CHECK(link.poll(now, true, true, true) == Action::Stop);
        now += delay;
        CHECK(link.poll(now - 1, true, true, true) == Action::None);
    }
    for (auto error : {Error::Authentication, Error::Tls}) {
        Link broken(true, true, false);
        CHECK(broken.poll(0, true, true, true) == Action::Start);
        broken.fail(error, 1);
        CHECK(broken.poll(1, true, true, true) == Action::Stop);
        CHECK(broken.poll(90000, true, true, true) == Action::None);
        CHECK(broken.state().phase == Phase::Fault && broken.state().error == error);
        broken.stop();
        CHECK(broken.state().phase == Phase::Disabled);
    }
}

void telemetry()
{
    Snapshot state{};
    state.weight.bowl.weight_g = 55;
    state.environment.temperature_c = 23;
    Payload payload;
    CHECK(properties(payload, 1, state));
    auto *json = cJSON_Parse(payload.text.data());
    CHECK(json);
    auto *params = cJSON_GetObjectItemCaseSensitive(json, "params");
    CHECK(params && cJSON_GetObjectItemCaseSensitive(params, "bowl_weight_valid"));
    CHECK(!cJSON_GetObjectItemCaseSensitive(params, "bowl_weight_g"));
    CHECK(!cJSON_GetObjectItemCaseSensitive(params, "temperature_c"));
    cJSON_Delete(json);

    state.weight.bowl.weight_valid = true;
    state.weight.bowl.raw_valid = true;
    state.weight.bowl.calibrated = true;
    state.environment.valid = true;
    CHECK(properties(payload, 2, state));
    CHECK(std::string_view(payload.text.data()).find("bowl_weight_g") != std::string_view::npos);
    auto &h = state.weight.hopper;
    h = state.weight.bowl;
    h.sample_time_ms = 100;
    h.weight_g = 123.5f;
    system_state::expire_weight_sample(h, 849);
    CHECK(properties(payload, 5, state));
    CHECK(std::string_view(payload.text.data()).find(R"("hopper_weight_g":{"value":123.500})") != std::string_view::npos);
    system_state::expire_weight_sample(h, 850);
    CHECK(properties(payload, 6, state));
    CHECK(std::string_view(payload.text.data()).find("hopper_weight_g") == std::string_view::npos);
    CHECK(std::string_view(payload.text.data()).find("bowl_weight_g") != std::string_view::npos);
    CHECK(event_fault(payload, 3, 50));
    json = cJSON_Parse(payload.text.data());
    CHECK(json && cJSON_GetObjectItemCaseSensitive(cJSON_GetObjectItemCaseSensitive(json, "params"), "device_fault"));
    cJSON_Delete(json);
    ResultEvent event{};
    event.result = CommandState::Success;
    CHECK(event_result(payload, 4, event));
    json = cJSON_Parse(payload.text.data());
    auto *value = cJSON_GetObjectItemCaseSensitive(cJSON_GetObjectItemCaseSensitive(cJSON_GetObjectItemCaseSensitive(json, "params"), "feeding_result"), "value");
    CHECK(value && cJSON_GetObjectItemCaseSensitive(value, "source") && !cJSON_GetObjectItemCaseSensitive(value, "error_g"));
    cJSON_Delete(json);
    CHECK(service_reply(payload, decode_service(Topic::Feed, request), CommandState::Disabled));
    CHECK(std::string_view(payload.text.data()).find("403") != std::string_view::npos);

    CloudState cloud;
    Acks acks(cloud);
    CHECK(acks.submitted(Report::Property, 1, 3, 0));
    acks.puback(3);
    acks.reply(Report::Event, 1, 200, 1);
    CHECK(cloud.properties.broker_ack == 1 && cloud.properties.accepted == 0);
    acks.reply(Report::Property, 1, 200, 2);
    acks.reply(Report::Property, 1, 200, 3);
    CHECK(cloud.properties.accepted == 1 && cloud.last_success_ms == 2);
#if CONFIG_PETFEEDER_SENSE_IOT
    CHECK(traces == 1);
    CHECK(acks.submitted(Report::Property, 8, 9, 0));
    acks.expire(8000);
    CHECK(acks.submitted(Report::Property, 9, 10, 8001));
    acks.disconnect();
    CHECK(traces == 3 && cloud.properties.timeout == 1 && cloud.properties.dropped == 1);
#endif
    for (int i = 1; i <= 4; ++i) CHECK(acks.submitted(Report::Event, i, i, 0));
    CHECK(!acks.available() && !acks.submitted(Report::Event, 5, 5, 0));
    acks.reply(Report::Event, 1, 400, 0);
    acks.expire(8000);
    CHECK(cloud.pending == 0 && cloud.events.timeout == 3 && cloud.events.rejected == 1);
}

struct Port : CommandPort {
    Journal saved{};
    feeding::Submit response = feeding::Submit::Queued;
    bool fail = false;
    bool ready = true;
    unsigned feeds = 0;
    unsigned cancels = 0;
    bool persist(const Journal &j) override { if (fail) return false; saved = j; return true; }
    bool ready_to_submit(int64_t) override { return ready; }
    feeding::Submit feed(feeding::Request req) override
    {
        CHECK(req.id == local_id(saved.id) && req.source == feeding::Source::RemoteManual);
        ++feeds;
        return response;
    }
    feeding::Submit cancel(uint64_t id) override { CHECK(id == local_id(saved.target_id)); ++cancels; return response; }
};

void remote_commands()
{
    auto feed = decode_service(Topic::Feed, request);
    Port port;
    Remote remote(port);
    remote.restore({}, true);
    CHECK(remote.handle(feed, true, true, true, true, utc, 100, false) == CommandState::Invalid);
    CHECK(remote.handle(feed, false, false, true, true, utc, 100, false) == CommandState::Disabled);
    CHECK(remote.handle(feed, false, true, true, false, utc, 100, false) == CommandState::Expired);
    CHECK(remote.handle(feed, false, true, true, true, utc + 31, 100, false) == CommandState::Expired);
    CHECK(remote.handle(feed, false, true, true, true, utc - 3, 100, false) == CommandState::Expired);
    CHECK(remote.handle(feed, false, true, true, true, utc, 100, true) == CommandState::Busy);
    CHECK(remote.handle(feed, false, true, true, true, utc, 100, false) == CommandState::Queued);
    CHECK(port.feeds == 1);
    CHECK(remote.handle(feed, false, true, true, true, utc, 100, false) == CommandState::Duplicate);
    auto mismatch = feed;
    ++mismatch.command.grams_milli;
    CHECK(remote.handle(mismatch, false, true, true, true, utc, 100, false) == CommandState::Conflict);
    Remote reboot(port);
    reboot.restore(port.saved, true);
    CHECK(reboot.handle(feed, false, true, true, true, utc, 100, false) == CommandState::Duplicate);
    auto cancel = decode_service(Topic::Cancel, R"({"id":"2","version":"1.0","params":{"request_id":"12","target_id":"11","created_utc":1760000000}})");
    CHECK(remote.handle(cancel, false, true, true, true, utc, 100, true) == CommandState::Queued);
    CHECK(port.cancels == 1);
    feeding::FeedingState f{};
    dispense::DispenseState d{};
    ResultEvent result{};
    f.updated_ms = 90;
    f.request_id = local_id(11);
    f.source = feeding::Source::RemoteManual;
    f.last_outcome = dispense::Outcome::Success;
    CHECK(!remote.observe(f, d, 110, result));
    f.updated_ms = 110;
    f.active = true;
    f.dispense_id = d.request_id = 77;
    d.active = true;
    CHECK(!remote.observe(f, d, 110, result) && remote.status() == CommandState::Started);
    f.active = false;
    f.ledger_trusted = true;
    CHECK(remote.observe(f, d, 120, result));
    CHECK(result.result == CommandState::Success && !result.measured && result.command_id == 11);

    Port storage;
    Remote other(storage);
    other.restore({}, true);
    storage.fail = true;
    CHECK(other.handle(feed, false, true, true, true, utc, 100, false) == CommandState::Storage);
    CHECK(storage.feeds == 0);
    Remote expired(storage);
    storage.fail = false;
    storage.ready = false;
    expired.restore({}, true);
    CHECK(expired.handle(feed, false, true, true, true, utc, 100, false) == CommandState::Expired);
    CHECK(storage.feeds == 0 && storage.saved.id == 11);
    Port reject;
    Remote rejected(reject);
    rejected.restore({}, true);
    reject.response = feeding::Submit::Disabled;
    CHECK(rejected.handle(feed, false, true, true, true, utc, 100, false) == CommandState::Disabled);
}
}

int main()
{
    wire();
    transport();
    telemetry();
    remote_commands();
}
