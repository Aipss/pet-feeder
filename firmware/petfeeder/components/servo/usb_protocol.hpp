#pragma once
#include "power_control.hpp"

namespace petfeeder::bench::usb {
using namespace power;
struct Line {
    char text[64]{};
    unsigned used{};
    bool bad{};
    int64_t started{};

    template<class Dispatch>
    void feed(uint8_t byte, int64_t now, Dispatch dispatch) {
        if (byte == 3) {
            *this = {};
            dispatch("STOP");
            return;
        }
        if (used && now - started > 3000000) bad = true;
        if (byte == '\r' || byte == '\n') {
            text[used] = 0;
            if (bad || used) dispatch(bad ? nullptr : text);
            *this = {};
        } else if (byte < 32 || byte > 126 || used >= sizeof(text)-1) {
            bad = true;
        } else {
            if (!used) started = now;
            text[used++] = char(byte);
        }
    }
};

inline uint32_t number(const char *&s) {
    if (*s < '1' || *s > '9') return 0;
    uint32_t value = 0;
    while (*s >= '0' && *s <= '9') {
        unsigned digit = *s++ - '0';
        if (value > (UINT32_MAX - digit) / 10) return 0;
        value = value * 10 + digit;
    }
    return value;
}

template<bool Dry>
Request decode(const char *s) {
    if (!s) return {};
    if (!strcmp(s,"STOP") || !strcmp(s,"servo stop") || !strcmp(s,"servo power off"))
        return {Op::off};
    if constexpr (Dry) {
        if (strncmp(s,"usb bench ",10)) return {};
        s += 10;
        if (!strcmp(s,"status")) return {Op::status};
        if (!strcmp(s,"stop")) return {Op::off};
    } else {
        if (strncmp(s,"servo power ",12)) return {};
        if (strncmp(s+12,"beat ",5)) return parse(s);
        s += 12;
    }
    const bool beat = !strncmp(s,"beat ",5);
    if (!beat && (!Dry || strncmp(s,"start ",6))) return {};
    s += beat ? 5 : 6;
    auto first = number(s);
    auto second = first && *s == ' ' ? number(++s) : 0;
    if (!second || *s) return beat ? Request{Op::beat} : Request{};
    return {beat ? Op::beat : Op::simulate,first,second};
}

inline bool readonly(const char *s) {
    return !strcmp(s,"weight status") || !strcmp(s,"weight bowl status") ||
           !strcmp(s,"weight hopper status");
}
struct Weight {
    char text[64]{};
    bool reserved{};
};
}
