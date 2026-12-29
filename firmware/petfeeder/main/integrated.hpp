#pragma once
namespace petfeeder::integration {
void logging_start();
void drain();
[[noreturn]] void monitor();
}
