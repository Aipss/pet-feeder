#include "sense_diag.hpp"
#if CONFIG_INT01B
#include "property_audit.hpp"
#endif
#include <cmath>
#include <sys/time.h>
#include "onenet.hpp"

#include "controller.hpp"
#include "feeding.hpp"

#include "esp_event.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "mqtt_client.h"
#include "mbedtls/x509_crt.h"
#include "nvs.h"
#include "nvs_flash.h"

#include <atomic>

#if !CONFIG_MBEDTLS_HAVE_TIME_DATE
#error "OneNET requires TLS certificate validity dates to be checked"
#endif

#if __has_include("onenet_credentials.private.hpp")
#include "onenet_credentials.private.hpp"
#else
#include "onenet_credentials.example.hpp"
#endif

namespace petfeeder::onenet {
#if CONFIG_PETFEEDER_SENSE_IOT
#if CONFIG_INT01B
using sense::boot_id;
static PropertyAudit audit;
#else
static uint32_t boot_id;
#endif
void trace_property(uint64_t id, const char *stage, int code)
{
#if CONFIG_INT01B
    audit.observe(id, stage, code);
#endif
    if (!boot_id) boot_id = esp_random() | 1U;
    const auto utc = system_state::read_time();
    ESP_LOGI("W2","MSG sid=%08lx id=%llu ms=%lld utc=%lld stage=%s code=%d retry=0",
             (unsigned long)boot_id, (unsigned long long)id, (long long)(esp_timer_get_time()/1000),
             (long long)(utc.utc_valid ? utc.utc_seconds : -1), stage, code);
}
#endif
namespace {
constexpr char tag[] = "onenet";
extern const char mqtts_ca_start[] asm("_binary_onenet_mqtts_ca_start");
extern const char mqtts_ca_end[] asm("_binary_onenet_mqtts_ca_end");
constexpr bool remote_enabled =
#if CONFIG_PETFEEDER_ONENET_REMOTE
    true;
#else
    false;
#endif

enum class Signal { Connected, Disconnected, Subscription, Puback, Error };
struct Notice {
    Signal signal;
    int packet;
    bool granted;
    Error error;
    uint32_t tls_flags;
    int mqtt_error_type;
    esp_err_t tls_esp_error;
    int tls_stack_error;
    int socket_error;
};
constexpr Topic subscriptions[] = {Topic::PropertyReply, Topic::EventReply,
#if !CONFIG_PETFEEDER_SENSE_IOT
    Topic::Feed, Topic::Cancel
#endif
};
static_assert(std::size(subscriptions) == subscription_count);
constexpr unsigned notices = 12;
std::atomic<bool> started{false};
std::atomic<bool> stopping{false};

int64_t now_ms() { return esp_timer_get_time() / 1000; }

struct Session {
    Topics topics;
    Assembly assembly;
    StaticQueue_t queue_storage;
    alignas(Notice) uint8_t notice_storage[notices * sizeof(Notice)];
    QueueHandle_t queue = nullptr;
    esp_mqtt_client_handle_t mqtt = nullptr;
    std::atomic<bool> frame_ready{false};
    std::atomic<bool> revoked{true};
    std::atomic<bool> overflow{false};
    std::atomic<uint32_t> inbound_dropped{0};
    int subscriptions_ids[std::size(subscriptions)]{};

    static void event(void *context, esp_event_base_t, int32_t id, void *data)
    {
        auto &s = *static_cast<Session *>(context);
        const auto &e = *static_cast<const esp_mqtt_event_t *>(data);
        if (id == MQTT_EVENT_DATA) {
            if (s.frame_ready.load() || s.revoked.load()) {
                ++s.inbound_dropped;
                return;
            }
            const auto topic = e.topic && e.topic_len > 0 ?
                s.topics.match({e.topic, static_cast<std::size_t>(e.topic_len)}) : Topic::Invalid;
            const auto frame = s.assembly.push(topic, e.retain, e.total_data_len,
                                               e.current_data_offset, e.data, e.data_len);
            if (frame == FragmentResult::Complete) s.frame_ready.store(true);
            if (frame == FragmentResult::Invalid) ++s.inbound_dropped;
            return;
        }
        Notice n{};
        n.packet = e.msg_id;
        switch (id) {
        case MQTT_EVENT_CONNECTED:
#if CONFIG_INT01B
            ++sense::mqtt_connections;
#endif
            W2_DIAG("mqtt_connected");
            n.signal = Signal::Connected;
            s.revoked.store(false);
            break;
        case MQTT_EVENT_DISCONNECTED:
            n.signal = Signal::Disconnected;
            s.revoked.store(true);
            break;
        case MQTT_EVENT_SUBSCRIBED:
            n.signal = Signal::Subscription;
            n.granted = e.data_len == 1 && e.data && static_cast<uint8_t>(e.data[0]) <= 1;
            break;
        case MQTT_EVENT_PUBLISHED:
            n.signal = Signal::Puback;
            break;
        case MQTT_EVENT_ERROR:
            s.revoked.store(true);
            n.signal = Signal::Error;
            n.error = Error::Transport;
            if (e.error_handle) {
                const auto &err = *e.error_handle;
                // The SDK drains transport errors into this event before dispatching it.
                n.tls_flags = err.esp_tls_cert_verify_flags;
                n.mqtt_error_type = err.error_type;
                n.tls_esp_error = err.esp_tls_last_esp_err;
                n.tls_stack_error = err.esp_tls_stack_err;
                n.socket_error = err.esp_transport_sock_errno;
                if (err.error_type == MQTT_ERROR_TYPE_CONNECTION_REFUSED &&
                    (err.connect_return_code == 4 || err.connect_return_code == 5)) {
                    n.error = Error::Authentication;
                } else if (n.tls_flags || (err.esp_tls_stack_err && !err.esp_transport_sock_errno)) {
                    n.error = Error::Tls;
#if CONFIG_INT01B
                    ++sense::tls_failures;
#endif
                }
            }
            break;
        default: return;
        }
        if (xQueueSend(s.queue, &n, 0) != pdTRUE) {
            s.revoked.store(true);
            s.overflow.store(true);
        }
    }

    bool open()
    {
        esp_mqtt_client_config_t config{};
        config.broker.address.hostname = onenet_host;
        config.broker.address.transport = MQTT_TRANSPORT_OVER_SSL;
        config.broker.address.port = 8883;
        config.broker.verification.skip_cert_common_name_check = false;
        // ESP-TLS also passes this name to Mbed TLS for ClientHello SNI.
        config.broker.verification.common_name = "OneNET MQTTS";
        config.broker.verification.certificate = mqtts_ca_start;
        config.broker.verification.certificate_len = mqtts_ca_end - mqtts_ca_start;
        config.credentials.client_id = onenet_device;
        config.credentials.username = onenet_product;
        config.credentials.authentication.password = onenet_token;
        config.session.protocol_ver = MQTT_PROTOCOL_V_3_1_1;
        config.session.keepalive = 45;
        config.session.message_retransmit_timeout = 1500;
        config.network.disable_auto_reconnect = true;
        config.network.timeout_ms = 6000;
        config.task.priority = 3;
        config.task.stack_size = 6144;
        config.buffer.size = 1024;
        config.buffer.out_size = 1536;
        config.outbox.limit = 4096;
        mqtt = esp_mqtt_client_init(&config);
        return mqtt && esp_mqtt_client_register_event(mqtt, MQTT_EVENT_ANY, event, this) == ESP_OK &&
               esp_mqtt_client_start(mqtt) == ESP_OK;
    }

    void close()
    {
        revoked.store(true);
        if (mqtt) esp_mqtt_client_destroy(mqtt);
        mqtt = nullptr;
        revoked.store(true);
        xQueueReset(queue);
        assembly.reset();
        frame_ready.store(false);
        overflow.store(false);
    }

    int send(Topic topic, const Payload &payload)
    {
        if (!mqtt || revoked.load() || !payload.size || payload.size >= payload.text.size()) return -1;
        return esp_mqtt_client_enqueue(mqtt, topics.get(topic), payload.text.data(),
                                       static_cast<int>(payload.size), 1, 0, true);
    }
};

Session session;

class Requests final : public CommandPort {
public:
    int64_t expiry = 0;
    bool load(Journal &journal)
    {
        if (nvs_flash_init() != ESP_OK) return false;
        nvs_handle_t h;
        auto status = nvs_open("onenet", NVS_READONLY, &h);
        if (status == ESP_ERR_NVS_NOT_FOUND) return true;
        if (status != ESP_OK) return false;
        size_t length = sizeof(journal);
        status = nvs_get_blob(h, "commands", &journal, &length);
        nvs_close(h);
        return status == ESP_OK && length == sizeof(journal);
    }

    bool persist(const Journal &journal) override
    {
        nvs_handle_t h;
        if (nvs_open("onenet", NVS_READWRITE, &h) != ESP_OK) return false;
        auto status = nvs_set_blob(h, "commands", &journal, sizeof(journal));
        if (status == ESP_OK) status = nvs_commit(h);
        nvs_close(h);
        return status == ESP_OK;
    }

    bool ready_to_submit(int64_t created) override
    {
        const auto time = system_state::read_time();
        return !session.revoked.load() && system_state::read_network().ip_valid &&
               time.utc_valid && time.utc_seconds < expiry && fresh_command(time.utc_seconds, created);
    }

    feeding::Submit feed(feeding::Request request) override
    {
        return feeding::request(request);
    }

    feeding::Submit cancel(uint64_t id) override { return feeding::cancel(id); }
};

Snapshot read()
{
    return {system_state::read_vision(), system_state::read_weight(), system_state::read_environment(),
            system_state::read_servo(), system_state::read_dispense(), system_state::read_feeding(),
            system_state::read_network(), system_state::read_time()};
}

void receive_notice(Link &link, Acks &acks, const Notice &n, int64_t now)
{
    switch (n.signal) {
    case Signal::Connected:
        if (link.state().phase != Phase::Connecting) return;
        link.connected(now);
        for (std::size_t i = 0; i < std::size(subscriptions); ++i) {
            session.subscriptions_ids[i] = esp_mqtt_client_subscribe_single(
                session.mqtt, session.topics.get(subscriptions[i]), 1);
            if (session.subscriptions_ids[i] < 0) {
                link.fail(Error::Subscription, now);
                break;
            }
        }
        break;
    case Signal::Disconnected: link.fail(Error::Transport, now); break;
    case Signal::Subscription:
        for (std::size_t i = 0; i < std::size(subscriptions); ++i) {
            if (session.subscriptions_ids[i] == n.packet) link.suback(i, n.granted, now);
        }
        break;
    case Signal::Puback: acks.puback(n.packet); break;
    case Signal::Error: {
        ESP_LOGW(tag, "MQTT error_type=%d esp_tls=%s (0x%x) tls_stack=0x%x verify_flags=0x%lx socket_errno=%d",
                 n.mqtt_error_type, esp_err_to_name(n.tls_esp_error),
                 static_cast<unsigned>(n.tls_esp_error), static_cast<unsigned>(n.tls_stack_error),
                 static_cast<unsigned long>(n.tls_flags), n.socket_error);
        if (n.tls_flags) {
            char reason[256]{};
            mbedtls_x509_crt_verify_info(reason, sizeof(reason), "", n.tls_flags);
            ESP_LOGW(tag, "TLS certificate verification: %s", reason);
        } else if (n.tls_stack_error == MBEDTLS_ERR_X509_CERT_VERIFY_FAILED ||
                   n.tls_stack_error == -MBEDTLS_ERR_X509_CERT_VERIFY_FAILED) {
            ESP_LOGW(tag, "TLS certificate verification failed; SDK supplied no detailed flags");
        }
        link.state().tls_flags = n.tls_flags;
        link.fail(n.error, now);
        break;
    }
    }
}

void inbound(CloudState &state, Acks &acks, Remote &remote, const Snapshot &snapshot, int64_t now)
{
    if (!session.frame_ready.load()) return;
    const auto &frame = session.assembly.frame();
    if (state.subscribed && !session.revoked.load() && !frame.retained) {
        const std::string_view bytes(frame.bytes.data(), frame.size);
        if (frame.topic == Topic::PropertyReply || frame.topic == Topic::EventReply) {
            uint64_t id;
            int code;
            if (decode_reply(bytes, id, code)) {
                acks.reply(frame.topic == Topic::PropertyReply ? Report::Property : Report::Event,
                           id, code, now);
            } else ++state.inbound_dropped;
        } else if (frame.topic == Topic::Feed || frame.topic == Topic::Cancel) {
            const auto service = decode_service(frame.topic, bytes);
            const auto result = remote.handle(service, false, state.remote_enabled, true,
                                              snapshot.time.utc_valid, snapshot.time.utc_seconds,
                                              now, snapshot.feeding.active);
            Payload reply;
            const auto topic = frame.topic == Topic::Feed ? Topic::FeedReply : Topic::CancelReply;
            if (!service_reply(reply, service, result) || session.send(topic, reply) <= 0) {
                ++state.inbound_dropped;
            }
            state.last_command_result = result;
            state.last_command_id = service.command.id;
        }
    } else ++state.inbound_dropped;
    session.frame_ready.store(false);
}

struct Reports {
    ResultEvent event;
    int fault = 0;
    int previous_fault = 0;
    uint64_t last_local_result = 0;
    bool has_result = false;
    uint64_t sequence = uint64_t{esp_random()} + 1;
    int64_t next_property = 0;
    unsigned fingerprint = 0;

    void collect(const Snapshot &s, CloudState &state, Remote &remote, int64_t now)
    {
        ResultEvent next;
        bool finished = remote.observe(s.feeding, s.dispense, now, next);
        const auto &f = s.feeding;
        const auto &d = s.dispense;
        if (!finished && f.request_id && f.request_id != last_local_result &&
            f.source != feeding::Source::RemoteManual && !f.active &&
            f.last_outcome != dispense::Outcome::None) {
            last_local_result = f.request_id;
            next = {};
            next.command_id = f.request_id;
            if (f.target_g >= dispense::minimum_target_g && f.target_g <= dispense::maximum_target_g) {
                next.grams_milli = static_cast<uint32_t>(f.target_g * 1000.0f + 0.5f);
            }
            if (d.request_id == f.dispense_id) next.elapsed_ms = d.elapsed_ms;
            apply_feeding_result(f, d, 0, next);
            finished = true;
        }
        if (finished) {
            if (has_result) ++state.events.dropped;
            event = next;
            has_result = true;
        }
        const auto error = fault_reason(s);
        if (error && error != previous_fault) {
            if (fault) ++state.events.dropped;
            fault = error;
        }
        previous_fault = error;
    }

    void telemetry(const Snapshot &s, CloudState &state, Acks &acks, int64_t now)
    {
#if CONFIG_INT01B
        const auto planned=audit.poll(now,CONFIG_PETFEEDER_ONENET_REPORT_MS);
#endif
        if (!state.subscribed || session.revoked.load()) return;
#if CONFIG_PETFEEDER_SENSE_IOT
        // enqueue copies before return. Share one buffer for event/property on this task.
        static Payload payload;
#endif
        const unsigned current = static_cast<unsigned>(s.feeding.phase) |
            (static_cast<unsigned>(s.vision.vision.state) << 4) |
            (static_cast<unsigned>(fault_reason(s)) << 8) |
            (static_cast<unsigned>(s.weight.bowl.weight_valid) << 20) |
            (static_cast<unsigned>(s.weight.hopper.weight_valid) << 21) |
            (static_cast<unsigned>(s.environment.valid) << 22);
        if (acks.available() && (has_result || fault)) {
#if !CONFIG_PETFEEDER_SENSE_IOT
            Payload payload;
#endif
            auto &stats = acks.stats(Report::Event);
            ++stats.attempted;
            const auto id = sequence++;
            const bool encoded = has_result ? event_result(payload, id, event) :
                                              event_fault(payload, id, fault);
            if (encoded) ++stats.generated;
            const auto packet = encoded ? session.send(Topic::Event, payload) : -1;
            acks.submitted(Report::Event, id, packet, now);
            if (has_result) has_result = false;
            else fault = 0;
        }
        if (now < next_property && current == fingerprint) return;
#if CONFIG_INT01B
        const bool periodic=next_property!=0 && now>=next_property && planned>=0;
#endif
        fingerprint = current;
        next_property = now + (s.feeding.active ? CONFIG_PETFEEDER_ONENET_ACTIVE_MS :
                                                   CONFIG_PETFEEDER_ONENET_REPORT_MS);
#if !CONFIG_PETFEEDER_SENSE_IOT
        Payload payload;
#endif
        ++state.properties.attempted;
        const auto id = sequence++;
#if CONFIG_PETFEEDER_SENSE_IOT
        timeval tv{};
        const bool clock_ok = s.time.utc_valid && gettimeofday(&tv, nullptr) == 0 &&
                              std::abs(int64_t(tv.tv_sec) - s.time.utc_seconds) <= 2;
        const auto utc_ms = int64_t(tv.tv_sec) * 1000 + tv.tv_usec / 1000;
        const auto times = sample_times(s, utc_ms, now_ms());
        const bool encoded = clock_ok && acks.available() && properties(payload, id, s, &times);
#else
        const bool encoded = acks.available() && properties(payload, id, s);
#endif
        if (encoded) ++state.properties.generated;
        const auto packet = encoded ? session.send(Topic::Property, payload) : -1;
        const bool submitted = acks.submitted(Report::Property, id, packet, now);
#if CONFIG_PETFEEDER_SENSE_IOT
#if CONFIG_INT01B
        audit.attempt(id,periodic,submitted,next_property);
        ESP_LOGI("W2","PLAN sid=%08lx id=%llu reason=%s due=%lld now=%lld next=%lld",
            (unsigned long)boot_id,(unsigned long long)id,periodic?"PERIODIC":"EVENT",
            (long long)(periodic?planned:now),(long long)now,(long long)next_property);
#endif
        trace_property(id, submitted ? "SUBMIT" : "FAILED", packet);
        ESP_LOGI("W2","STAMP sid=%08lx id=%llu hu=%lld bu=%lld utc=%lld encoded=%d",
                 (unsigned long)boot_id, (unsigned long long)id, (long long)times.hopper,
                 (long long)times.bowl, (long long)utc_ms, encoded);
        const auto &h = s.weight.hopper;
        const auto &b = s.weight.bowl;
        ESP_LOGI("W2","PAIR sid=%08lx id=%llu seq=%lu hv=%d bv=%d hs=%d bs=%d hr=%lu br=%lu ht=%lld bt=%lld hg=%.3f bg=%.3f",
                 (unsigned long)boot_id, (unsigned long long)id, (unsigned long)state.properties.attempted,
                 valid_weight(h), valid_weight(b), h.stable, b.stable,
                 (unsigned long)h.calibration_revision, (unsigned long)b.calibration_revision,
                 (long long)h.sample_time_ms, (long long)b.sample_time_ms, valid_weight(h) ? double(h.weight_g) : NAN,
                 valid_weight(b) ? double(b.weight_g) : NAN);
        W2_DIAG(state.properties.attempted == 1 ? "first_post" : "post");
#else
        (void)submitted;
#endif
    }
};

void report_status(const CloudState &state)
{
    ESP_LOGI(tag, "phase=%u error=%u tls_flags=0x%lx pending=%lu attempted=%lu submitted=%lu accepted=%lu rejected=%lu timeout=%lu",
             static_cast<unsigned>(state.phase), static_cast<unsigned>(state.error),
             static_cast<unsigned long>(state.tls_flags), static_cast<unsigned long>(state.pending),
             static_cast<unsigned long>(state.properties.attempted),
             static_cast<unsigned long>(state.properties.submitted),
             static_cast<unsigned long>(state.properties.accepted),
             static_cast<unsigned long>(state.properties.rejected),
             static_cast<unsigned long>(state.properties.timeout));
    W2_DIAG("cloud_phase");
    constexpr auto caps = MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT;
    ESP_LOGI(tag, "internal free=%u min=%u largest=%u PSRAM free=%u cloud_stack_min=%u",
             static_cast<unsigned>(heap_caps_get_free_size(caps)),
             static_cast<unsigned>(heap_caps_get_minimum_free_size(caps)),
             static_cast<unsigned>(heap_caps_get_largest_free_block(caps)),
             static_cast<unsigned>(heap_caps_get_free_size(MALLOC_CAP_SPIRAM)),
             static_cast<unsigned>(uxTaskGetStackHighWaterMark(nullptr)));
}

void run()
{
    Requests requests;
    requests.expiry = token_expiry(onenet_product, onenet_device, onenet_token);
    const bool configured = requests.expiry && valid_broker(onenet_product, onenet_host) &&
                            session.topics.init(onenet_product, onenet_device);
    Link link(!stopping.load(), configured, remote_enabled);
    auto &state = link.state();
    system_state::publish_cloud(state);
    report_status(state);
    if (!configured || stopping.load()) return;

    session.queue = xQueueCreateStatic(notices, sizeof(Notice), session.notice_storage, &session.queue_storage);
    Acks acks(state);
    Remote remote(requests);
    Journal journal;
    if (remote_enabled) remote.restore(journal, requests.load(journal));
    Reports reports;
    auto phase = state.phase;
    auto error = state.error;
    int64_t log_due = 0;
    while (!stopping.load()) {
        const auto now = now_ms();
        const auto snapshot = read();
        if (session.mqtt) {
            Notice n;
            for (unsigned i = 0; i < notices && xQueueReceive(session.queue, &n, 0) == pdTRUE; ++i) {
                receive_notice(link, acks, n, now);
            }
            if (session.overflow.exchange(false)) link.fail(Error::Queue, now);
        }
        switch (link.poll(now, snapshot.net.ip_valid, snapshot.time.utc_valid,
                          snapshot.time.utc_seconds < requests.expiry)) {
        case Action::Start:
            W2_DIAG("tls_before");
            report_status(state);
            if (!session.open()) link.fail(Error::Transport, now);
            reports.next_property = 0;
            break;
        case Action::Stop:
            session.close();
            acks.disconnect();
            break;
        case Action::None: break;
        }
        acks.expire(now);
        inbound(state, acks, remote, snapshot, now);
#if CONFIG_PETFEEDER_SENSE_IOT
        static bool first_ack;
        if (!first_ack && state.properties.accepted) {
            first_ack = true;
            W2_DIAG("first_ack");
        }
#endif
        reports.collect(snapshot, state, remote, now);
        reports.telemetry(snapshot, state, acks, now);
#if CONFIG_INT01B
        if (now>=audit.log_due) {
            audit.log_due=now+2000;
            const auto &p=audit.periodic, &e=audit.event;
            ESP_LOGI("W2","STAT sid=%08lx ms=%lld due=%lld ps=%u pt=%u pc=%u es=%u et=%u ec=%u retry=0 fail=%u timeout=%u dup=%u late=%u other=%u disc=%u reset_due=%u",
                (unsigned long)boot_id,(long long)now,(long long)audit.due,
                p.scheduled,p.sent,p.confirmed,e.scheduled,e.sent,e.confirmed,audit.failed,
                audit.timeout,audit.duplicate,audit.late,audit.unmatched,audit.disconnected,audit.preempted);
        }
#endif
        state.inbound_dropped += session.inbound_dropped.exchange(0);
        state.request_id = remote.id();
        state.request_state = remote.status();
        system_state::publish_cloud(state);
        if (state.phase != phase || state.error != error || now >= log_due) {
            report_status(state);
#if CONFIG_PETFEEDER_SENSE_IOT
            ESP_LOGI("W2","NET reconnects=%lu mqtt=%u lost=%lu attempts=%lu submitted=%lu accepted=%lu rejected=%lu timeout=%lu", (unsigned long)snapshot.net.reconnects,
                     unsigned(state.phase), (unsigned long)state.properties.dropped,
                     (unsigned long)state.properties.attempted, (unsigned long)state.properties.submitted,
                     (unsigned long)state.properties.accepted, (unsigned long)state.properties.rejected,
                     (unsigned long)state.properties.timeout);
#endif
            phase = state.phase;
            error = state.error;
            log_due = now + 60000;
        }
        vTaskDelay(pdMS_TO_TICKS(100));
    }
    session.close();
    acks.disconnect();
    link.stop();
    system_state::publish_cloud(state);
}

void task(void *)
{
    run();
    vTaskDelete(nullptr);
}
}

esp_err_t start()
{
    if (started.exchange(true)) return ESP_ERR_INVALID_STATE;
    if (xTaskCreate(task, "onenet", 6144, nullptr, 2, nullptr) == pdPASS) return ESP_OK;
    CloudState state;
    state.enabled = true;
    state.phase = Phase::Fault;
    state.error = Error::Transport;
    system_state::publish_cloud(state);
    return ESP_ERR_NO_MEM;
}

void stop()
{
    stopping.store(true);
}
}
