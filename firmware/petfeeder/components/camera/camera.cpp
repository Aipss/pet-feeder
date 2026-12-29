#include "camera.hpp"

#include "board.hpp"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "sdkconfig.h"

namespace petfeeder::camera {
namespace {
constexpr char TAG[] = "camera";
// With physical SCCB pins, SCCB_Init selects the controller via Kconfig.
#if !defined(CONFIG_SCCB_HARDWARE_I2C_PORT1)
#error "The board requires camera SCCB on I2C controller 1"
#endif
static_assert(board::camera_sccb_controller == 1);
}

esp_err_t init()
{
    camera_config_t config = {};

    config.pin_pwdn = CAM_PIN_PWDN;
    config.pin_reset = CAM_PIN_RESET;

    config.pin_xclk = CAM_PIN_XCLK;

    config.pin_sccb_sda = CAM_PIN_SIOD;
    config.pin_sccb_scl = CAM_PIN_SIOC;

    config.pin_d0 = CAM_PIN_D0;
    config.pin_d1 = CAM_PIN_D1;
    config.pin_d2 = CAM_PIN_D2;
    config.pin_d3 = CAM_PIN_D3;
    config.pin_d4 = CAM_PIN_D4;
    config.pin_d5 = CAM_PIN_D5;
    config.pin_d6 = CAM_PIN_D6;
    config.pin_d7 = CAM_PIN_D7;

    config.pin_vsync = CAM_PIN_VSYNC;
    config.pin_href = CAM_PIN_HREF;
    config.pin_pclk = CAM_PIN_PCLK;

    config.xclk_freq_hz = board::camera_xclk_hz;

    config.ledc_timer = static_cast<ledc_timer_t>(board::camera_ledc_timer);
    config.ledc_channel = static_cast<ledc_channel_t>(board::camera_ledc_channel);

    config.pixel_format = PIXFORMAT_JPEG;
    config.frame_size = FRAMESIZE_QVGA;

    config.jpeg_quality = board::jpeg_quality;
    config.fb_count = 1;

    config.fb_location = CAMERA_FB_IN_PSRAM;
    config.grab_mode = CAMERA_GRAB_WHEN_EMPTY;

    esp_err_t err = esp_camera_init(&config);

    if (err != ESP_OK)
    {
        ESP_LOGE(
            TAG,
            "Camera initialization failed: %s",
            esp_err_to_name(err)
        );

        return err;
    }

    sensor_t *sensor = esp_camera_sensor_get();

    if (sensor != nullptr)
    {
        ESP_LOGI(
            TAG,
            "Camera PID: 0x%04x",
            (unsigned)sensor->id.PID
        );
    }

    ESP_LOGI(TAG, "Camera initialized");

    return ESP_OK;
}

JpegFrame::JpegFrame() : frame_(esp_camera_fb_get()) {}

JpegFrame::~JpegFrame()
{
    if (frame_ != nullptr) {
        esp_camera_fb_return(frame_);
    }
}

bool JpegFrame::valid() const
{
    return frame_ != nullptr && frame_->buf != nullptr && frame_->format == PIXFORMAT_JPEG &&
           frame_->width == board::image_width && frame_->height == board::image_height &&
           frame_->len > 0 && frame_->len <= 256 * 1024;
}

int64_t JpegFrame::captured_ms() const
{
    // esp32-camera 2.2.0 sets this from esp_timer_get_time() in cam_hal.c.
    return int64_t{frame_->timestamp.tv_sec} * 1000 + frame_->timestamp.tv_usec / 1000;
}

bool JpegFrame::decode(DecodedFrame &decoded) const
{
    if (!valid() || decoded.image_.data != nullptr) {
        return false;
    }
    const dl::image::jpeg_img_t jpeg{.data = data(), .data_len = size()};
    decoded.image_ = dl::image::sw_decode_jpeg(jpeg, dl::image::DL_IMAGE_PIX_TYPE_RGB888);
    return decoded.image_.data != nullptr && decoded.image_.width == board::image_width &&
           decoded.image_.height == board::image_height;
}

DecodedFrame::~DecodedFrame()
{
    heap_caps_free(image_.data);
}
}
