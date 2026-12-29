#pragma once
#include "usb_protocol.hpp"
namespace petfeeder::bench::usb {
// No serial command can supply the release decision. The two candidate
// firmware images grant neither permission. STOP is independent of identity.
inline Request diagnostic(const char *line, bool released) {
    if (!line) return {};
    if (!strcmp(line,"STOP") || !strcmp(line,"servo stop") || !strcmp(line,"servo power off"))
        return {Op::off};
    if (!strcmp(line,"diag status")) return {Op::status};
    if (!released) return {};
    if (!strcmp(line,"diag arm ISOLATED")) return {Op::arm,100};
    if (!strncmp(line,"diag GO ",8)) {
        line+=8;
        auto id=number(line);
        if (id && !*line) return {Op::confirm,id};
    }
    if (!strncmp(line,"diag beat ",10)) {
        line+=10;
        auto id=number(line);
        auto seq=id && *line==' ' ? number(++line) : 0;
        if (seq && !*line) return {Op::beat,id,seq};
    }
    return {};
}
}
