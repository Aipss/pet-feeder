#pragma once
using portMUX_TYPE=int;
constexpr int portMUX_INITIALIZER_UNLOCKED=0;
inline void portENTER_CRITICAL(int *) {}
inline void portEXIT_CRITICAL(int *) {}
