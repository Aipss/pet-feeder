#pragma once

#include "dispense_state.hpp"

namespace petfeeder::feeding {
class DispenseAdapter;
}

namespace petfeeder::dispense {

// With S12 enabled, normal dispense submissions must pass its ledger.
class FeedingPort {
    friend class feeding::DispenseAdapter;
    static Submission request(Request request);
};

}
