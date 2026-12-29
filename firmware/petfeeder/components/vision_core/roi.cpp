#include "roi.hpp"

#include <algorithm>

namespace petfeeder {
namespace {
bool unit_ratio(double value)
{
    return value >= 0 && value <= 1;
}

int64_t area(const Box &box)
{
    if (box.x1 >= box.x2 || box.y1 >= box.y2) {
        return 0;
    }
    return int64_t{box.x2 - box.x1} * (box.y2 - box.y1);
}
}

RoiFrameResult evaluate_roi(const Detection *detections, size_t count, int width, int height,
                            const RoiConfig &config)
{
    const auto &roi = config.half_open_roi;
    if (width <= 0 || height <= 0 || width != config.width || height != config.height ||
        roi.x1 < 0 || roi.y1 < 0 || roi.x1 >= roi.x2 || roi.y1 >= roi.y2 ||
        roi.x2 > width || roi.y2 > height || !unit_ratio(config.confidence_threshold) ||
        !unit_ratio(config.overlap_threshold) || !unit_ratio(config.min_area_ratio) ||
        (count != 0 && detections == nullptr)) {
        return {};
    }

    RoiFrameResult result{count == 0, false, false};
    const int64_t image_area = int64_t{width} * height;
    for (size_t i = 0; i < count; ++i) {
        const auto &det = detections[i];
        const auto &box = det.inclusive_box;
        if ((det.pet_class != PetClass::Cat && det.pet_class != PetClass::Dog) ||
            !unit_ratio(det.score) || box.x1 >= box.x2 || box.y1 >= box.y2) {
            continue;
        }

        // Clip with widened endpoints so even INT_MAX + 1 is safe.
        const Box clipped{std::max(0, box.x1), std::max(0, box.y1),
                          static_cast<int>(std::min<int64_t>(width, int64_t{box.x2} + 1)),
                          static_cast<int>(std::min<int64_t>(height, int64_t{box.y2} + 1))};
        const int64_t box_area = area(clipped);
        if (box_area == 0) {
            continue;
        }
        result.valid = true;
        if (det.score < config.confidence_threshold) {
            continue;
        }
        result.pet_detected = true;
        const Box overlap{std::max(roi.x1, clipped.x1), std::max(roi.y1, clipped.y1),
                          std::min(roi.x2, clipped.x2), std::min(roi.y2, clipped.y2)};
        const int64_t intersection = area(overlap);
        if (intersection != 0 &&
            static_cast<double>(box_area) / image_area >= config.min_area_ratio &&
            static_cast<double>(intersection) / box_area >= config.overlap_threshold) {
            result.pet_in_roi_raw = true;
        }
    }
    return result;
}
}
