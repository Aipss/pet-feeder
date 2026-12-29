#pragma once
#include "weight_channel.hpp"
#include <cstdlib>
#include <cstring>

namespace petfeeder::hx711 {
enum class Action { Both, Status, Tare, Calibrate, Clear, Invalid };
struct Command {
    Channel id = Channel::Bowl;
    Action action = Action::Invalid;
    double grams = 0;

    static Command parse(const char *s)
    {
        Command cmd;
        if (std::strcmp(s, "weight status") == 0) cmd.action = Action::Both;
        else {
            if (std::strncmp(s, "weight hopper ", 14) == 0) {
                cmd.id = Channel::Hopper;
                s += 14;
            } else if (std::strncmp(s, "weight bowl ", 12) == 0) s += 12;
            else return cmd;
            if (!std::strcmp(s, "status")) cmd.action = Action::Status;
            else if (!std::strcmp(s, "tare")) cmd.action = Action::Tare;
            else if (!std::strcmp(s, "clear CONFIRM")) cmd.action = Action::Clear;
            else if (!std::strncmp(s, "calibrate ", 10)) {
                char *end;
                cmd.grams = std::strtod(s + 10, &end);
                if (end != s + 10 && !*end) cmd.action = Action::Calibrate;
            }
        }
        return cmd;
    }
};

struct Line {
    char text[64]{};
    unsigned used = 0;
    bool bad = false;
    int64_t started = 0;

    bool feed(uint8_t c, int64_t now, Command &out)
    {
        if (used && now - started > 3000) bad = true;
        if (c == '\r' || c == '\n') {
            if (!used && !bad) return false;
            text[used] = 0;
            out = bad ? Command{} : Command::parse(text);
            used = 0;
            bad = false;
            return true;
        }
        if (!used) started = now;
        if (c < 32 || c > 126 || used >= sizeof(text)-1) bad = true;
        else text[used++] = char(c);
        return false;
    }
};
}
