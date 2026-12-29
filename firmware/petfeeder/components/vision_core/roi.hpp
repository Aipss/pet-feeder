#pragma once

#include <cstddef>
#include <cstdint>

namespace petfeeder {

enum class PetClass : uint8_t { Cat, Dog, Unsupported };

struct Box {
    int x1, y1, x2, y2;
};

struct Detection {
    PetClass pet_class;
    double score;
    Box inclusive_box;
};

struct RoiConfig {
    int width = 320;
    int height = 240;
    Box half_open_roi{0, 160, 320, 240};
    double confidence_threshold = 0.6;
    double overlap_threshold = 0.2;
    double min_area_ratio = 0.0;
};

struct RoiFrameResult {
    bool valid = false;
    bool pet_detected = false;
    bool pet_in_roi_raw = false;
};

RoiFrameResult evaluate_roi(const Detection *detections, size_t count, int width, int height,
                            const RoiConfig &config = {});

}
