#include "weighing_task.hpp"

#include "esp_console.h"
#include "system_state.hpp"

#include <cstdio>
#include <cstdlib>
#include <cstring>

namespace petfeeder::hx711 {
namespace {
int usage()
{
    std::puts("weight <bowl|hopper> <status|tare|calibrate GRAMS>");
    return 1;
}

int command(int argc, char **argv)
{
    if (argc < 3) {
        return usage();
    }
    const bool bowl = std::strcmp(argv[1], "bowl") == 0;
    if (!bowl && std::strcmp(argv[1], "hopper") != 0) {
        return usage();
    }
    const auto channel = bowl ? Channel::Bowl : Channel::Hopper;
    if (argc == 3 && std::strcmp(argv[2], "status") == 0) {
        const auto snapshot = system_state::read_weight();
        const auto &state = bowl ? snapshot.bowl : snapshot.hopper;
        std::printf("raw_valid=%d adc=%ld calibrated=%d weight_valid=%d grams=%.3f stable=%d "
                    "sample_ms=%lld errors=%lu error=%u calibration=%u\n",
                    state.raw_valid, static_cast<long>(state.raw_adc), state.calibrated,
                    state.weight_valid, static_cast<double>(state.weight_g), state.stable,
                    static_cast<long long>(state.sample_time_ms),
                    static_cast<unsigned long>(state.consecutive_errors),
                    static_cast<unsigned>(state.error), static_cast<unsigned>(state.calibration));
        return 0;
    }

    auto operation = Operation::Tare;
    double grams = 0.0;
    if (argc == 4 && std::strcmp(argv[2], "calibrate") == 0) {
        char *end;
        grams = std::strtod(argv[3], &end);
        if (end == argv[3] || *end != '\0') {
            return usage();
        }
        operation = Operation::Calibrate;
    } else if (argc != 3 || std::strcmp(argv[2], "tare") != 0) {
        return usage();
    }

    const auto result = request(channel, operation, grams);
    if (result != ESP_OK) {
        std::printf("Request failed: %s\n", esp_err_to_name(result));
        return 1;
    }
    std::puts("Queued. Wait for the weighing log to confirm the result.");
    return 0;
}
}

esp_err_t register_console_command()
{
    esp_console_cmd_t weight_command{};
    weight_command.command = "weight";
    weight_command.help = "View ADC or capture a stable tare/reference window";
    weight_command.func = command;
    return esp_console_cmd_register(&weight_command);
}
}
