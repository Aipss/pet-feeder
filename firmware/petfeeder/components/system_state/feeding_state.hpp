#pragma once

#include "dispense_state.hpp"

namespace petfeeder::feeding {

enum class Source : uint8_t { AutoVision, LocalManual, RemoteManual, Scheduled };
enum class Phase : uint8_t { Disabled, Idle, Reserving, Dispensing, Accounting, Cooldown, Recovery };
enum class Block : uint8_t {
    None, Disabled, Configuration, Hardware, Busy, Invalid, Duplicate, TimeUnknown, TimeRollback,
    LedgerMissing, LedgerInvalid, Storage, Recovery, Cooldown, CountLimit, MassLimit, Vision,
    Visit, BowlThreshold, Weight, Stock, Servo, Dispense, Cancelled, Uncertain
};
enum class Submit : uint8_t { Queued, Disabled, Busy, Invalid, Duplicate, NoMatch, Blocked };
enum class LedgerStatus : uint8_t { Missing, Valid, Invalid, IoError };

struct Request {
    uint64_t id = 0;  // External sources share a caller-namespaced ID space; high bit reserved.
    Source source = Source::LocalManual;
    float target_g = dispense::default_target_g;
    int64_t created_ms = -1;
    uint32_t source_key = 0;
};

struct FeedingState {
    bool enabled = false;
    bool auto_enabled = false;
    bool hardware_confirmed = false;
    bool active = false;
    bool time_trusted = false;
    bool time_rollback = false;
    bool ledger_trusted = false;
    bool visit_latched = true;
    bool visit_present = false;
    bool auto_allowed = false;
    bool manual_allowed = false;
    bool uncertain = false;
    bool fault_locked = false;
    Phase phase = Phase::Disabled;
    Block block = Block::Disabled;
    Block auto_block = Block::Disabled;
    Block last_rejection = Block::None;
    LedgerStatus ledger = LedgerStatus::Missing;
    uint64_t request_id = 0;
    uint64_t decision_request_id = 0;
    bool last_admin_ok = false;
    uint32_t admin_updates = 0;
    Source source = Source::LocalManual;
    uint32_t source_key = 0;
    uint32_t dispense_id = 0;
    float target_g = 0;
    dispense::Outcome last_outcome = dispense::Outcome::None;
    dispense::Reason dispense_reason = dispense::Reason::None;
    uint32_t utc_day = 0;
    uint32_t clock_day = 0;
    uint32_t daily_count = 0;
    uint64_t daily_mg = 0;
    uint32_t reserved_count = 0;
    uint32_t reserved_mg = 0;
    uint32_t remaining_count = 0;
    uint64_t remaining_mg = 0;
    uint32_t cooldown_remaining_ms = 0;
    int64_t updated_ms = -1;
};

}
