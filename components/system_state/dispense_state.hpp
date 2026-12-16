#pragma once

#include "servo_state.hpp"

#include <limits>

namespace petfeeder::dispense {

enum class Phase : uint8_t { Idle, Precheck, Coarse, Fine, Closing, Settling, TopUp, Aborting, Finished };
enum class Outcome : uint8_t { None, Success, Incomplete, Excess, Rejected, Cancelled, Fault };
enum class Reason : uint8_t {
    None, Target, Configuration, WeightInvalid, WeightUnstable, CalibrationChanged, Stock,
    ServoUnavailable, Ownership, CommandRejected, ServoFault, CloseFailed, ExternalStop,
    Cancelled, BowlLoss, BowlJump, HopperIncrease, HopperJump, Imbalance, HopperExcess, NoFlow,
    OpenBudget, TransactionTimeout, SettleTimeout, TopUpLimit, OverTarget, InvalidTime, Task
};
enum class Submission : uint8_t { Queued, Disabled, Invalid, Busy, Duplicate, NoMatch, FaultLocked };

inline constexpr float default_target_g = 20.0f;
inline constexpr float minimum_target_g = 5.0f;
inline constexpr float maximum_target_g = 50.0f;
inline constexpr float default_stock_reserve_g = 5.0f;

struct Request {
    uint32_t request_id = 0;
    float target_g = default_target_g;
};

inline constexpr float unavailable_g = std::numeric_limits<float>::quiet_NaN();

struct DispenseState {
    bool enabled = false;
    bool active = false;
    bool opening_possible = false;
    bool measurement_valid = false;
    bool final_measurement_valid = false;
    bool estimated_closed = false;
    bool physical_position_verified = false;
    bool recovery_required = false;
    uint32_t request_id = 0;
    Phase phase = Phase::Idle;
    Outcome outcome = Outcome::None;
    Reason reason = Reason::None;
    Reason abort_trigger = Reason::None;
    servo::Fault servo_fault = servo::Fault::None;
    float target_g = unavailable_g;
    float bowl_initial_g = unavailable_g;
    float hopper_initial_g = unavailable_g;
    int64_t bowl_initial_ms = -1;
    int64_t hopper_initial_ms = -1;
    float bowl_delta_g = unavailable_g;
    float hopper_delta_g = unavailable_g;
    float remaining_g = unavailable_g;
    float bowl_final_g = unavailable_g;
    float hopper_final_g = unavailable_g;
    float measured_dispensed_g = unavailable_g;
    float error_g = unavailable_g;
    uint32_t top_up_attempts = 0;
    uint32_t total_open_ms = 0;
    uint32_t elapsed_ms = 0;
    int64_t updated_ms = -1;
};

}
