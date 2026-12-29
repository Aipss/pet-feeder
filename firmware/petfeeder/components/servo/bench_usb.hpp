#pragma once
namespace petfeeder::bench {
void initialize();
// Only the existing USB RX owner calls these. Null denotes a damaged frame.
void poll();
bool consume(const char *line);
}
