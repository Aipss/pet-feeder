#include "servo_task.hpp"

#include "esp_console.h"
#include "servo.hpp"
#include "system_state.hpp"

#include <cstdio>
#include <cstring>

namespace petfeeder::servo {
namespace {

int usage()
{
    std::puts("servo status|arm|disarm|close|partial|open|stop|clear|maintenance\n"
              "servo pulse US\n"
              "servo configure CLOSED PARTIAL OPEN [MIN MAX MOVE_MS TIMEOUT_MS MAX_OPEN_MS]");
    return 1;
}

bool parse_uint16(const char *text, uint16_t &value)
{
    uint32_t parsed = 0;
    if (!*text) return false;
    for (; *text; ++text) {
        if (*text < '0' || *text > '9') return false;
        parsed = parsed * 10 + (*text - '0');
        if (parsed > UINT16_MAX) return false;
    }
    value = static_cast<uint16_t>(parsed);
    return true;
}

void print_status()
{
    const auto state = system_state::read_servo();
    std::printf("enabled=%d armed=%d configured=%d maintenance=%d status=%u fault=%u trigger=%u config=%u\n"
                "pwm=%d output_known=%d target=%u pulse_us=%lu estimated_complete=%d verified=%d\n"
                "command_ms=%lld update_ms=%lld processed=%lu last_result=%u\n",
                state.enabled, state.armed, state.configured, state.maintenance,
                static_cast<unsigned>(state.status), static_cast<unsigned>(state.fault),
                static_cast<unsigned>(state.fault_trigger), static_cast<unsigned>(state.configuration), state.pwm_active,
                state.pwm_output_known, static_cast<unsigned>(state.commanded_position),
                static_cast<unsigned long>(state.commanded_pulse_us),
                state.motion_estimated_complete, state.physical_position_verified,
                static_cast<long long>(state.command_time_ms),
                static_cast<long long>(state.last_update_ms),
                static_cast<unsigned long>(state.processed_commands),
                static_cast<unsigned>(state.last_result));
}

int queued(Result result)
{
    if (result != Result::Ok) {
        std::printf("Submission rejected: %u\n", static_cast<unsigned>(result));
        return 1;
    }
    std::puts("Queued. Check the servo status or task log for the result.");
    return 0;
}

int command(int argc, char **argv)
{
    if (argc < 2) return usage();
    if (argc == 2 && std::strcmp(argv[1], "status") == 0) {
        print_status();
        return 0;
    }
    constexpr struct { const char *name; Command command; } controls[] = {
        {"arm", Command::Arm}, {"disarm", Command::Disarm}, {"close", Command::MoveClosed},
        {"partial", Command::MovePartial}, {"open", Command::MoveOpen},
        {"stop", Command::StopPwm}, {"clear", Command::ClearFault},
    };
    if (argc == 2) {
        for (const auto &entry : controls) {
            if (std::strcmp(argv[1], entry.name) == 0) return queued(request(entry.command));
        }
    }

    Action action;
    if (argc == 2 && std::strcmp(argv[1], "maintenance") == 0) {
        action.operation = Operation::EnterMaintenance;
    } else if (argc == 3 && std::strcmp(argv[1], "pulse") == 0) {
        action.operation = Operation::TestPulse;
        if (!parse_uint16(argv[2], action.pulse_us)) return usage();
    } else if ((argc == 5 || argc == 10) && std::strcmp(argv[1], "configure") == 0) {
        action.operation = Operation::Configure;
        auto &config = action.config;
        uint16_t *const values[] = {&config.closed_us, &config.partial_us, &config.open_us,
                                   &config.min_us, &config.max_us, &config.motion_ms,
                                   &config.motion_timeout_ms, &config.max_open_ms};
        for (int i = 2; i < argc; ++i) {
            if (!parse_uint16(argv[i], *values[i - 2])) return usage();
        }
        config.valid = 1;
        if (!valid_config(config)) return usage();
    } else {
        return usage();
    }
    return queued(submit_maintenance(action));
}
}

esp_err_t register_console_command()
{
    esp_console_cmd_t config{};
    config.command = "servo";
    config.help = "Control gate or perform bounded local maintenance";
    config.func = command;
    return esp_console_cmd_register(&config);
}
}
