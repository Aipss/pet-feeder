#include "protocol.hpp"

#include "cJSON.h"

#include <algorithm>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <memory>
#include <strings.h>

namespace petfeeder::onenet {
namespace {
constexpr const char *suffixes[] = {
    "property/post", "property/post/reply", "event/post", "event/post/reply",
    "service/feed_once/invoke", "service/feed_once/invoke_reply",
    "service/cancel_feed/invoke", "service/cancel_feed/invoke_reply"
};
static_assert(std::size(suffixes) == static_cast<unsigned>(Topic::Count));

bool identifier(std::string_view s)
{
    return !s.empty() && s.size() <= 40 &&
           std::all_of(s.begin(), s.end(), [](char c) {
               return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
                      (c >= '0' && c <= '9') || c == '_' || c == '-';
           });
}

uint64_t decimal(std::string_view s)
{
    if (s.empty() || s.size() > 13 || (s.size() > 1 && s.front() == '0')) return 0;
    uint64_t n = 0;
    for (char c : s) {
        if (c < '0' || c > '9') return 0;
        n = n * 10 + static_cast<unsigned>(c - '0');
    }
    return n;
}

bool wire_id(std::string_view value)
{
    return !value.empty() && value.size() <= 13 &&
           std::all_of(value.begin(), value.end(), [](char c) { return c >= '0' && c <= '9'; });
}

bool digit(char c) { return c >= '0' && c <= '9'; }

// cJSON delegates number conversion to strtod; first verify JSON number syntax.
bool number_token(std::string_view text, std::size_t &pos)
{
    auto end = pos;
    if (text[end] == '-') ++end;
    if (end == text.size() || !digit(text[end])) return false;
    if (text[end++] != '0') {
        while (end < text.size() && digit(text[end])) ++end;
    }
    if (end < text.size() && text[end] == '.') {
        if (++end == text.size() || !digit(text[end])) return false;
        while (end < text.size() && digit(text[end])) ++end;
    }
    if (end < text.size() && (text[end] == 'e' || text[end] == 'E')) {
        ++end;
        if (end < text.size() && (text[end] == '+' || text[end] == '-')) ++end;
        if (end == text.size() || !digit(text[end])) return false;
        while (end < text.size() && digit(text[end])) ++end;
    }
    if (end < text.size()) {
        const char delimiter = text[end];
        if (delimiter != ',' && delimiter != '}' && delimiter != ']' && delimiter != ' ' &&
            delimiter != '\r' && delimiter != '\n' && delimiter != '\t') return false;
    }
    pos = end - 1;
    return true;
}

bool safe_json(std::string_view s)
{
    if (s.empty() || s.size() > max_payload || s.find('\0') != s.npos ||
        s.find("\\u0000") != s.npos) return false;
    bool quoted = false;
    bool escaped = false;
    int depth = 0;
    for (std::size_t pos = 0; pos < s.size(); ++pos) {
        const char c = s[pos];
        if (quoted) {
            if (static_cast<unsigned char>(c) < 0x20) return false;
            if (escaped) escaped = false;
            else if (c == '\\') escaped = true;
            else if (c == '"') quoted = false;
        } else if (c == '"') quoted = true;
        else if ((c == '{' || c == '[') && ++depth > 8) return false;
        else if ((c == '}' || c == ']') && --depth < 0) return false;
        else if ((digit(c) || c == '-') && !number_token(s, pos)) return false;
        else if (static_cast<unsigned char>(c) < 0x20 && c != '\r' && c != '\n' && c != '\t') return false;
    }
    return !quoted && depth == 0;
}

bool unique(const cJSON *object)
{
    for (auto *a = object->child; a; a = a->next) {
        if (cJSON_IsObject(object)) {
            for (auto *b = a->next; b; b = b->next) {
                // Treat case variations as ambiguous too.
                if (a->string && b->string && strcasecmp(a->string, b->string) == 0) return false;
            }
        }
        if (a->child && !unique(a)) return false;
    }
    return true;
}

using Json = std::unique_ptr<cJSON, decltype(&cJSON_Delete)>;
Json parse(std::string_view s)
{
    Json root(nullptr, cJSON_Delete);
    if (!safe_json(s)) return root;
    const char *end = nullptr;
    root.reset(cJSON_ParseWithLengthOpts(s.data(), s.size(), &end, false));
    if (!cJSON_IsObject(root.get())) return Json(nullptr, cJSON_Delete);
    while (end != s.data() + s.size() && (*end == ' ' || *end == '\r' || *end == '\n' || *end == '\t')) ++end;
    if (end != s.data() + s.size() || !unique(root.get())) return Json(nullptr, cJSON_Delete);
    return root;
}

const cJSON *field(const cJSON *root, const char *key)
{
    return cJSON_GetObjectItemCaseSensitive(root, key);
}

const char *string(const cJSON *root, const char *key)
{
    const auto *node = field(root, key);
    return cJSON_IsString(node) ? node->valuestring : "";
}

bool integer(const cJSON *root, const char *key, double low, double high, int64_t &out)
{
    const auto *node = field(root, key);
    if (!cJSON_IsNumber(node) || !std::isfinite(node->valuedouble) ||
        node->valuedouble < low || node->valuedouble > high ||
        std::floor(node->valuedouble) != node->valuedouble) return false;
    out = static_cast<int64_t>(node->valuedouble);
    return true;
}

bool header(Payload &b, uint64_t id)
{
    b.size = 0;
    return b.add("{\"id\":\"%llu\",\"version\":\"1.0\",\"params\":{",
                 static_cast<unsigned long long>(id));
}

}

bool valid_weight(const system_state::WeightChannelState &w)
{
    return w.raw_valid && w.calibrated && w.weight_valid && std::isfinite(w.weight_g) &&
           std::abs(w.weight_g) <= 100000;
}

bool Topics::init(std::string_view product, std::string_view device)
{
    if (!identifier(product) || !identifier(device)) return false;
    for (std::size_t i = 0; i < names.size(); ++i) {
        const auto count = std::snprintf(names[i].data(), names[i].size(),
                                         "$sys/%.*s/%.*s/thing/%s", static_cast<int>(product.size()),
                                         product.data(), static_cast<int>(device.size()), device.data(), suffixes[i]);
        if (count < 0 || static_cast<std::size_t>(count) >= names[i].size()) return false;
    }
    return true;
}

Topic Topics::match(std::string_view topic) const
{
    if (topic.empty()) return Topic::Invalid;
    for (std::size_t i = 0; i < names.size(); ++i) {
        if (topic == names[i].data()) return static_cast<Topic>(i);
    }
    return Topic::Invalid;
}

bool valid_broker(std::string_view product, std::string_view host)
{
    constexpr std::string_view suffix = ".mqttstls.acc.cmcconenet.cn";
    return identifier(product) &&
           (host == "mqttstls.heclouds.com" ||
            (host.size() == product.size() + suffix.size() &&
             host.substr(0, product.size()) == product && host.substr(product.size()) == suffix));
}

int64_t token_expiry(std::string_view product, std::string_view device, std::string_view token)
{
    if (!identifier(product) || !identifier(device) || token.empty() || token.size() > 512) return 0;
    const std::array<std::string_view, 5> fields{"version", "res", "et", "method", "sign"};
    std::array<std::string_view, 5> values{};
    while (!token.empty()) {
        const auto separator = token.find('&');
        auto part = token.substr(0, separator);
        const auto eq = part.find('=');
        if (eq == part.npos) return 0;
        const auto it = std::find(fields.begin(), fields.end(), part.substr(0, eq));
        if (it == fields.end()) return 0;
        auto &value = values[it - fields.begin()];
        if (!value.empty() || eq + 1 == part.size()) return 0;
        value = part.substr(eq + 1);
        if (separator == token.npos) break;
        token.remove_prefix(separator + 1);
    }
    if (values[0] != "2018-10-31" || (values[3] != "sha256" && values[3] != "sha1" &&
        values[3] != "md5") || values[4].empty()) return 0;
    char scope[128];
    const int len = std::snprintf(scope, sizeof(scope), "products%%2F%.*s%%2Fdevices%%2F%.*s",
                                  static_cast<int>(product.size()), product.data(),
                                  static_cast<int>(device.size()), device.data());
    if (len < 0 || values[1].size() != static_cast<std::size_t>(len)) return 0;
    for (std::size_t i = 0; i < values[1].size(); ++i) {
        if (values[1][i] != scope[i] && !(scope[i] == 'F' && i >= 2 && scope[i - 2] == '%' &&
                                         values[1][i] == 'f')) return 0;
    }
    return static_cast<int64_t>(decimal(values[2]));
}

void Assembly::reset()
{
    total_ = received_ = 0;
    frame_.size = 0;
    frame_.topic = Topic::Invalid;
}

FragmentResult Assembly::push(Topic topic, bool retained, int total, int offset,
                              const char *bytes, int count)
{
    if (!offset) reset();
    if (total <= 0 || total > static_cast<int>(max_payload) || offset < 0 || count <= 0 ||
        !bytes || offset > total || count > total - offset ||
        (offset && (offset != received_ || total != total_ ||
                    (topic != Topic::Invalid && topic != frame_.topic))) ||
        (!offset && topic == Topic::Invalid)) {
        reset();
        return FragmentResult::Invalid;
    }
    if (!offset) {
        frame_.topic = topic;
        frame_.retained = retained;
        total_ = total;
    }
    std::memcpy(frame_.bytes.data() + offset, bytes, count);
    received_ = offset + count;
    if (received_ != total_) return FragmentResult::Pending;
    frame_.size = static_cast<std::size_t>(received_);
    frame_.bytes[frame_.size] = '\0';
    return FragmentResult::Complete;
}

bool Command::operator==(const Command &o) const
{
    return id == o.id && target_id == o.target_id && created_utc == o.created_utc &&
           grams_milli == o.grams_milli && cancel == o.cancel;
}

Service decode_service(Topic topic, std::string_view payload)
{
    Service out;
    if (topic != Topic::Feed && topic != Topic::Cancel) return out;
    const auto root = parse(payload);
    if (!root) return out;
    const auto id = string(root.get(), "id");
    if (!wire_id(id)) return out;
    std::strcpy(out.message_id.data(), id);
    const auto *version = field(root.get(), "version");
    if (version && (!cJSON_IsString(version) || std::strcmp(version->valuestring, "1.0") != 0)) return out;

    const auto *params = field(root.get(), "params");
    if (!cJSON_IsObject(params)) return out;
    auto &c = out.command;
    c.cancel = topic == Topic::Cancel;
    c.id = decimal(string(params, "request_id"));
    if (!c.id || !integer(params, "created_utc", 1704067200, 4102444799, c.created_utc)) return out;
    if (c.cancel) {
        c.target_id = decimal(string(params, "target_id"));
        if (!c.target_id || c.target_id >= c.id) return out;
    } else {
        const auto *target = field(params, "target_g");
        if (!cJSON_IsNumber(target) || !std::isfinite(target->valuedouble) ||
            target->valuedouble < dispense::minimum_target_g || target->valuedouble > dispense::maximum_target_g) return out;
        const auto mg = target->valuedouble * 1000.0;
        if (std::abs(mg - std::round(mg)) > 1e-8) return out;
        c.grams_milli = static_cast<uint32_t>(std::llround(mg));
    }
    out.valid = true;
    return out;
}

bool decode_reply(std::string_view payload, uint64_t &id, int &code)
{
    const auto root = parse(payload);
    int64_t number = 0;
    if (!root || !(id = decimal(string(root.get(), "id"))) ||
        !integer(root.get(), "code", 0, INT32_MAX, number)) return false;
    code = static_cast<int>(number);
    return true;
}

bool fresh_command(int64_t utc, int64_t created)
{
    return utc >= 1704067200 && utc < 4102444800 && created >= utc - 30 && created <= utc + 2;
}

bool Payload::add(const char *format, ...)
{
    if (size >= text.size()) return false;
    va_list list;
    va_start(list, format);
    const auto n = std::vsnprintf(text.data() + size, text.size() - size, format, list);
    va_end(list);
    if (n < 0 || static_cast<std::size_t>(n) >= text.size() - size) {
        size = text.size();
        return false;
    }
    size += static_cast<std::size_t>(n);
    return true;
}

int fault_reason(const Snapshot &s)
{
    if (s.servo.fault != servo::Fault::None) return 100 + static_cast<int>(s.servo.fault);
    if (s.dispense.recovery_required) return 200 + static_cast<int>(s.dispense.reason);
    if (s.feeding.enabled && s.feeding.fault_locked) return 300 + static_cast<int>(s.feeding.block);
    return 0;
}

SampleTimes sample_times(const Snapshot &s, int64_t utc_ms, int64_t monotonic_ms)
{
    // Timestamp an invalidation at detection, never backdate it to an old sample.
    auto stamp = [&](bool valid, int64_t sample) {
        return valid && sample >= 0 && sample <= monotonic_ms
            ? utc_ms - (monotonic_ms - sample) : utc_ms;
    };
    return {stamp(valid_weight(s.weight.hopper), s.weight.hopper.sample_time_ms),
            stamp(valid_weight(s.weight.bowl), s.weight.bowl.sample_time_ms),
            stamp(s.environment.valid, s.environment.sample_time_ms),
            stamp(s.vision.vision.valid, s.vision.captured_ms)};
}

bool properties(Payload &b, uint64_t id, const Snapshot &s, const SampleTimes *times)
{
    struct Stamp {
        char text[32]{};
        explicit Stamp(int64_t ms) {
            if (ms > 0) std::snprintf(text, sizeof(text), ",\"time\":%lld", (long long)ms);
        }
    };
    const Stamp ht(times ? times->hopper : 0), bt(times ? times->bowl : 0),
                et(times ? times->environment : 0), vt(times ? times->vision : 0);
    const char *yes = "true", *no = "false";
    const auto boolean = [=](bool value) { return value ? yes : no; };
    const bool bowl = valid_weight(s.weight.bowl), hopper = valid_weight(s.weight.hopper);
    const auto &env = s.environment;
    const bool environment = env.valid && std::isfinite(env.temperature_c) &&
                             std::isfinite(env.humidity_rh) && env.humidity_rh >= 0 &&
                             env.humidity_rh <= 100 && env.temperature_c >= -45 && env.temperature_c <= 130;
    const auto &f = s.feeding;
    const int fault = fault_reason(s);
    if (!header(b, id) ||
        !b.add("\"vision_valid\":{\"value\":%s%s},\"bowl_weight_valid\":{\"value\":%s%s},"
               "\"hopper_weight_valid\":{\"value\":%s%s},\"environment_valid\":{\"value\":%s%s},"
               "\"auto_feeding_enabled\":{\"value\":%s},\"feeding_active\":{\"value\":%s},"
               "\"feeding_state\":{\"value\":%u},\"daily_feeding_count\":{\"value\":%lu},"
               "\"daily_feeding_g\":{\"value\":%.3f},\"cooldown_remaining_s\":{\"value\":%lu},"
               "\"fault_active\":{\"value\":%s},\"fault_reason\":{\"value\":%d},"
               "\"time_valid\":{\"value\":%s}",
               boolean(s.vision.vision.valid), vt.text, boolean(bowl), bt.text,
               boolean(hopper), ht.text, boolean(environment), et.text,
               boolean(f.auto_enabled), boolean(f.active), static_cast<unsigned>(f.phase),
               static_cast<unsigned long>(f.daily_count), static_cast<double>(f.daily_mg) / 1000,
               static_cast<unsigned long>((uint64_t{f.cooldown_remaining_ms} + 999) / 1000),
               boolean(fault != 0), fault, boolean(s.time.utc_valid))) return false;
    if (s.vision.vision.valid && !b.add(",\"pet_present\":{\"value\":%s%s}", boolean(s.vision.vision.pet_present), vt.text)) return false;
    if (bowl && !b.add(",\"bowl_weight_g\":{\"value\":%.3f%s}", static_cast<double>(s.weight.bowl.weight_g), bt.text)) return false;
    if (hopper && !b.add(",\"hopper_weight_g\":{\"value\":%.3f%s}", static_cast<double>(s.weight.hopper.weight_g), ht.text)) return false;
    if (environment && !b.add(",\"temperature_c\":{\"value\":%.2f%s},\"humidity_rh\":{\"value\":%.2f%s}",
                              static_cast<double>(env.temperature_c), et.text, static_cast<double>(env.humidity_rh), et.text)) return false;
    if (s.net.rssi_valid && !b.add(",\"wifi_rssi\":{\"value\":%d}", s.net.rssi_dbm)) return false;
    return b.add("}}");
}

bool event_result(Payload &b, uint64_t id, const ResultEvent &e)
{
    const auto measured = e.measured && std::isfinite(e.bowl) && std::isfinite(e.hopper) && std::isfinite(e.error);
    if (!header(b, id) ||
        !b.add("\"feeding_result\":{\"value\":{\"request_id\":\"%llu\",\"dispense_id\":\"%lu\","
               "\"elapsed_ms\":%lu,\"target_g\":%.3f,\"source\":%u,\"result\":%u,\"reason\":%d,\"measurement_valid\":%s",
               static_cast<unsigned long long>(e.command_id), static_cast<unsigned long>(e.dispense_id),
               static_cast<unsigned long>(e.elapsed_ms), e.grams_milli / 1000.0,
               static_cast<unsigned>(e.source), static_cast<unsigned>(e.result), e.reason,
               measured ? "true" : "false")) return false;
    if (measured && !b.add(",\"bowl_delta_g\":%.3f,\"hopper_delta_g\":%.3f,\"error_g\":%.3f",
                           static_cast<double>(e.bowl), static_cast<double>(e.hopper), static_cast<double>(e.error))) return false;
    return b.add("}}}}");
}

bool event_fault(Payload &b, uint64_t id, int reason)
{
    return header(b, id) && b.add("\"device_fault\":{\"value\":{\"reason\":%d}}}}", reason);
}

bool service_reply(Payload &b, const Service &s, CommandState status)
{
    if (!wire_id(s.message_id.data())) return false;
    b.size = 0;
    int code = 400;
    switch (status) {
    case CommandState::Queued: code = 200; break;
    case CommandState::Disabled: code = 403; break;
    case CommandState::Expired: code = 408; break;
    case CommandState::Duplicate:
    case CommandState::Conflict:
    case CommandState::Busy:
    case CommandState::Rejected: code = 409; break;
    case CommandState::Storage: code = 503; break;
    default: break;
    }
    return b.add("{\"id\":\"%s\",\"code\":%d,\"msg\":\"%s\",\"data\":{\"status\":%u}}",
                 s.message_id.data(), code, code == 200 ? "queued" : "rejected",
                 static_cast<unsigned>(status));
}
}
