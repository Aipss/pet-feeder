#pragma once

#include <cstdint>

namespace petfeeder::servo {

enum class Status : uint8_t { Disabled, Disarmed, Idle, Moving, Fault };
enum class GatePosition : uint8_t { Unknown, Closed, Partial, Open };
enum class Fault : uint8_t {
    None, Task, PwmInit, PwmUpdate, OpenTimeout, MotionTimeout, CloseFailed, PwmStop
};
enum class ConfigStatus : uint8_t { Missing, Invalid, StorageError, Valid };
enum class Result : uint8_t { Ok, Disabled, Rejected, Busy, Invalid, QueueFull, Hardware, Storage };
enum class Command : uint8_t {
    Arm, Disarm, MoveClosed, MovePartial, MoveOpen, StopPwm, ClearFault
};

struct ServoState {
    bool enabled = false;
    bool armed = false;
    bool configured = false;
    bool pwm_active = false;
    bool pwm_output_known = true;
    bool maintenance = false;
    Status status = Status::Disabled;
    GatePosition commanded_position = GatePosition::Unknown;
    uint32_t commanded_pulse_us = 0;
    bool motion_estimated_complete = false;
    bool physical_position_verified = false;
    int64_t command_time_ms = -1;
    int64_t last_update_ms = -1;
    Fault fault = Fault::None;
    Fault fault_trigger = Fault::None;
    ConfigStatus configuration = ConfigStatus::Missing;
    Result last_result = Result::Ok;
    uint32_t processed_commands = 0;
    uint32_t last_ticket = 0;
    uint16_t motion_ms = 0;
    uint16_t motion_timeout_ms = 0;
    uint16_t max_open_ms = 0;
};

}
