#pragma once

#include "servo_state.hpp"

#include <array>
#include <cstddef>

namespace petfeeder::servo {

inline constexpr uint16_t pulse_min_us = 1000;
inline constexpr uint16_t pulse_max_us = 2000;
inline constexpr uint16_t maintenance_pulse_ms = 500;

struct GateConfig {
    static constexpr uint16_t version_current = 1;
    uint16_t version = version_current;
    uint16_t valid = 0;
    uint16_t min_us = pulse_min_us;
    uint16_t max_us = pulse_max_us;
    uint16_t closed_us = 0;
    uint16_t partial_us = 0;
    uint16_t open_us = 0;
    uint16_t motion_ms = 700;
    uint16_t motion_timeout_ms = 1200;
    uint16_t max_open_ms = 3000;
};
static_assert(sizeof(GateConfig) == 20, "NVS GateConfig layout changed");

bool valid_config(const GateConfig &config);
bool pulse_to_duty(uint32_t hz, uint8_t bits, uint32_t pulse_us, uint32_t &duty);

class Pwm {
public:
    virtual bool init() = 0;
    virtual bool set_pulse(uint16_t pulse_us) = 0;
    virtual bool stop() = 0;
protected:
    ~Pwm() = default;
};

class ConfigStore {
public:
    virtual ConfigStatus load(GateConfig &config) = 0;
    virtual bool save(const GateConfig &config) = 0;
protected:
    ~ConfigStore() = default;
};

enum class Operation : uint8_t { Control, EnterMaintenance, TestPulse, Configure };

struct Action {
    Operation operation = Operation::Control;
    Command command = Command::StopPwm;
    uint16_t pulse_us = 0;
    GateConfig config;
    uint32_t lease = 0;
    uint32_t ticket = 0;
};

bool valid_command(Command command);

// Single owner; the platform wraps submit/take with one short lock.
class Mailbox {
public:
    static constexpr std::size_t capacity = 4;
    Result submit(const Action &action);
    bool take(Action &action);
    void complete() { executing_ = false; }
    uint32_t acquire();
    void release(uint32_t lease);
    bool interrupted(uint32_t lease) const;
    Result submit_owned(uint32_t lease, Command command, uint32_t &ticket);
private:
    std::array<Action, capacity> queue_{};
    std::size_t count_ = 0;
    Action urgent_;
    bool has_urgent_ = false;
    bool executing_ = false;
    uint32_t lease_ = 0;
    uint32_t next_lease_ = 0;
    uint32_t next_ticket_ = 0;
    bool interrupted_ = false;
};

class Gate {
public:
    Gate(bool enabled, Pwm &pwm, ConfigStore &store);
    void initialize(int64_t now);
    void tick(int64_t now);
    Result execute(const Action &action, int64_t now);
    const ServoState &state() const { return state_; }

private:
    Result control(Command command, int64_t now);
    Result maintenance(const Action &action, int64_t now);
    Result move(GatePosition target, int64_t now);
    bool emit(GatePosition target, uint16_t pulse, int64_t now);
    bool stop(bool forget_target);
    bool prepare();
    void recover_close(Fault fault, int64_t now);
    void latch(Fault fault);

    enum class Phase { None, Normal, CloseAndDisarm, FaultClose, Test };
    Pwm &pwm_;
    ConfigStore &store_;
    GateConfig config_;
    ServoState state_;
    Phase phase_ = Phase::None;
    int64_t opened_ms_ = -1;
    int64_t maintenance_ms_ = -1;
    bool initialized_ = false;
    bool pwm_ready_ = false;
};

}
