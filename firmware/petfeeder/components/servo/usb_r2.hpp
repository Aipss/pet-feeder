#pragma once
#include "usb_protocol.hpp"

namespace petfeeder::bench {
bool take_weight(usb::Weight &cmd);
void release_weight();
}
