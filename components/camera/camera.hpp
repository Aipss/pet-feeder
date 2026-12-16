#pragma once

#include "dl_image_jpeg.hpp"
#include "esp_camera.h"

#include <cstdint>

namespace petfeeder::camera {

esp_err_t init();

class DecodedFrame {
public:
    DecodedFrame() = default;
    ~DecodedFrame();
    DecodedFrame(const DecodedFrame &) = delete;
    DecodedFrame &operator=(const DecodedFrame &) = delete;

    const dl::image::img_t &image() const { return image_; }

private:
    friend class JpegFrame;
    dl::image::img_t image_{};
};

class JpegFrame {
public:
    JpegFrame();
    ~JpegFrame();
    JpegFrame(const JpegFrame &) = delete;
    JpegFrame &operator=(const JpegFrame &) = delete;

    bool valid() const;
    int64_t captured_ms() const;
    uint8_t *data() const { return frame_->buf; }
    size_t size() const { return frame_->len; }
    bool decode(DecodedFrame &decoded) const;

private:
    camera_fb_t *const frame_;
};
}
