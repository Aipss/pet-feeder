#pragma once

#include "detection_batch.hpp"
#include "esp_err.h"

#include <memory>

namespace petfeeder::debug_transport {

struct FreeJpeg {
    void operator()(uint8_t *ptr) const;
};
using JpegCopy = std::unique_ptr<uint8_t, FreeJpeg>;

esp_err_t start();
JpegCopy copy_jpeg(const uint8_t *data, size_t size);
void submit(JpegCopy jpeg, size_t size, uint32_t frame_id, const DetectionBatch &detections,
            double cat_ms, double dog_ms);

}
