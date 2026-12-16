#pragma once

#include "feeding_state.hpp"
#include "system_state.hpp"

#include <array>
#include <type_traits>

namespace petfeeder::feeding {

struct Config {
    bool auto_enabled = false;
    float default_target_g = 20;
    float bowl_low_threshold_g = 5;
    uint32_t cooldown_ms = 1800000;
    uint32_t max_daily_count = 3;
    uint32_t max_daily_mg = 60000;
    uint32_t control_period_ms = 100;
    bool one_feed_per_visit = true;
};
inline constexpr Config defaults{};
bool valid_config(const Config &config);
bool valid_external_request(const Request &request, int64_t now_ms);

struct Time {
    int64_t mono_ms = -1;
    int64_t utc_seconds = 0;
    bool trusted = false;
};

struct Ledger {
    static constexpr uint32_t format = 0x46440001;
    static constexpr uint32_t pending = 1;
    static constexpr uint32_t uncertain = 2;
    static constexpr uint32_t fault = 4;
    static constexpr uint32_t unknown_cooldown = 8;
    uint64_t used_mg = 0;
    int64_t time_floor = 0;
    int64_t last_feed_utc = 0;
    std::array<uint64_t, 16> recent{};
    uint64_t pending_id = 0;
    uint32_t version = format;
    uint32_t day = 0;
    uint32_t count = 0;
    uint32_t reserved_mg = 0;
    uint32_t dispense_id = 0;
    uint32_t next_recent = 0;
    uint32_t flags = 0;
    uint32_t reserved_zero = 0;
};
static_assert(std::is_trivially_copyable_v<Ledger> && sizeof(Ledger) == 192);
bool valid_ledger(const Ledger &ledger);

class Store {
public:
    virtual LedgerStatus load(Ledger &ledger) = 0;
    virtual bool save(const Ledger &ledger) = 0;
protected:
    ~Store() = default;
};
class Dispense {
public:
    virtual dispense::Submission submit(dispense::Request request, uint64_t feeding_id) = 0;
    virtual void cancel(uint32_t id) = 0;
    virtual bool cancellation_requested(uint64_t) const { return false; }
protected:
    ~Dispense() = default;
};

struct Inputs {
    Time time;
    system_state::VisionSnapshot vision;
    system_state::WeightState weight;
    servo::ServoState gate;
    dispense::DispenseState dispense;
};

class Controller {
public:
    Controller(bool enabled, Config config, Store &store, Dispense &dispense);
    void start();
    void tick(const Inputs &inputs, const Request *request = nullptr, bool cancel = false);
    bool commission(const Inputs &inputs, uint32_t already_count, uint32_t already_mg);
    bool recover(const Inputs &inputs, uint32_t audited_upper_mg);
    void confirm_hardware(bool confirmed);
    void set_auto(bool enabled);
    bool contains(uint64_t id) const;
    const FeedingState &state() const { return state_; }

private:
    bool observe_time(const Time &time);
    void visit(const Inputs &inputs);
    Block common(const Inputs &inputs, float target) const;
    Block automatic(const Inputs &inputs) const;
    bool save(Ledger next, const Time &time);
    void begin(Request request, const Inputs &inputs);
    void monitor(const Inputs &inputs, bool cancel);
    void settle(const Inputs &inputs, const dispense::DispenseState *result);
    void refresh(const Inputs &inputs);
    void cooldown(Ledger &next, const Time &time);
    void charge(Ledger &next, const Time &time, uint32_t amount_mg);

    Config config_;
    Store &store_;
    Dispense &dispense_;
    FeedingState state_;
    Ledger ledger_;
    int64_t high_utc_ = 0;
    int64_t last_mono_ = -1;
    int64_t cooldown_until_ = -1;
    int64_t submitted_ms_ = 0;
    int64_t cancel_ms_ = -1;
    int64_t snapshot_floor_ = -1;
    uint32_t exit_epoch_ = 0;
    bool time_rollback_ = false;
    bool storage_fault_ = false;
    bool terminal_missing_ = false;
    bool started_ = false;
};
}
