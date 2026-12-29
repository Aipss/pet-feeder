#pragma once
#include "runtime.hpp"
namespace petfeeder::vis03 {
void start();
void emit(uint32_t frame, unsigned failure, int64_t captured=-1, int64_t inferred=-1,
          int64_t roi=-1, int64_t cat=-1, int64_t dog=-1);
Result read();
bool service(char *line, size_t capacity);
}
