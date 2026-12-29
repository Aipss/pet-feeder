#pragma once

#include "roi.hpp"

#include <array>

namespace petfeeder {

// The pinned CatDetect and DogDetect postprocessors each use top_k=10.
struct DetectionBatch {
    std::array<Detection, 20> entries{};
    size_t count = 0;
};
}
