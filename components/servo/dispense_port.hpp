#pragma once

#include "servo_state.hpp"

namespace petfeeder::dispense {
class ServoAdapter;
}

namespace petfeeder::servo {

class DispensePort {
    friend class dispense::ServoAdapter;
    static uint32_t acquire();
    static void release(uint32_t lease);
    static bool interrupted(uint32_t lease);
    static Result request(uint32_t lease, Command command, uint32_t &ticket);
};

}
