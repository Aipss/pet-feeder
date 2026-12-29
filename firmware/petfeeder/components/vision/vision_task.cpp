#include "sense_diag.hpp"
#include "vision_task.hpp"
#if CONFIG_INT01B && defined(VIS04_STANDALONE)
#include "device.hpp"
#endif

#include "camera.hpp"
#include "cat_detect.hpp"
#include "detection_batch.hpp"
#include "dog_detect.hpp"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "sdkconfig.h"
#include "system_state.hpp"

#if CONFIG_PETFEEDER_USB_DEBUG
#include "debug_transport.hpp"
#endif

#include <cinttypes>

namespace petfeeder::vision {
namespace {
constexpr char TAG[] = "vision";
constexpr int frame_delay_ms = 200;
// ESP-IDF specifies bytes. Allow headroom above the baseline 3584-byte main task.
constexpr uint32_t task_stack_bytes = 6144;

struct InferenceResult {
    DetectionBatch detections;
    int64_t cat_us = 0;
    int64_t dog_us = 0;
    int64_t completed_ms = -1;
};

bool append_detections(DetectionBatch &batch, PetClass pet_class,
                       const std::list<dl::detect::result_t> &results)
{
    for (const auto &result : results) {
        if (batch.count == batch.entries.size()) {
            return false;
        }
        const auto &box = result.box;
        if (box.size() != 4) {
            // Preserve the invalid entry for the S04 mixed-frame rules.
            batch.entries[batch.count++] = {pet_class, result.score, {0, 0, 0, 0}};
        } else {
            batch.entries[batch.count++] = {pet_class, result.score, {box[0], box[1], box[2], box[3]}};
        }
    }
    return true;
}

bool infer(CatDetect &cat, DogDetect &dog, const dl::image::img_t &image, InferenceResult &result)
{
    const auto cat_start = esp_timer_get_time();
    const auto &cats = cat.run(image);
    result.cat_us = esp_timer_get_time() - cat_start;
    if (!append_detections(result.detections, PetClass::Cat, cats)) {
        return false;
    }

    const auto dog_start = esp_timer_get_time();
    const auto &dogs = dog.run(image);
    const auto completed = esp_timer_get_time();
    result.dog_us = completed - dog_start;
    result.completed_ms = completed / 1000;
    return append_detections(result.detections, PetClass::Dog, dogs);
}

bool process_frame(CatDetect &cat, DogDetect &dog, uint32_t &frame_id)
{
    InferenceResult result;
#if CONFIG_PETFEEDER_USB_DEBUG
    debug_transport::JpegCopy debug_jpeg;
    size_t jpeg_size = 0;
#endif
    {
        camera::DecodedFrame decoded;
        int64_t captured_ms;
        {
            camera::JpegFrame jpeg;
            if (!jpeg.valid()) {
                system_state::invalidate_vision(VisionReason::CaptureError);
#if CONFIG_INT01B && defined(VIS04_STANDALONE)
                vis03::emit(frame_id, 1);
#endif
                ESP_LOGW(TAG, "JPEG capture failed");
                return false;
            }
#if CONFIG_INT01B && defined(VIS04_STANDALONE)
            ++sense::camera_frames;
            sense::frame_held = 1;
#endif
            captured_ms = jpeg.captured_ms();
            if (!jpeg.decode(decoded)) {
                system_state::invalidate_vision(VisionReason::DecodeError);
#if CONFIG_INT01B && defined(VIS04_STANDALONE)
                sense::frame_held = 0;
                vis03::emit(frame_id, 2, captured_ms);
#endif
                ESP_LOGW(TAG, "JPEG decode failed");
                return false;
            }
#if CONFIG_PETFEEDER_USB_DEBUG
            jpeg_size = jpeg.size();
            debug_jpeg = debug_transport::copy_jpeg(jpeg.data(), jpeg_size);
#endif
        }

        // Same sequence point as S01, immediately after a successful decode.
#if CONFIG_INT01B && defined(VIS04_STANDALONE)
        sense::frame_held = 0;
#endif
        ++frame_id;
        const auto &image = decoded.image();
        if (!infer(cat, dog, image, result)) {
            system_state::invalidate_vision(VisionReason::InferenceError);
#if CONFIG_INT01B && defined(VIS04_STANDALONE)
            vis03::emit(frame_id, 3, captured_ms, result.completed_ms, -1, result.cat_us, result.dog_us);
#endif
            ESP_LOGW(TAG, "Detector result exceeded the configured capacity");
            return false;
        }
        const auto &batch = result.detections;
        const auto roi = evaluate_roi(batch.entries.data(), batch.count, image.width, image.height);
#if CONFIG_INT01B && defined(VIS04_STANDALONE)
        ++sense::inferences;
        const auto roi_ms = esp_timer_get_time() / 1000;
        float best = -1;
        for (size_t i = 0; i < batch.count; ++i) {
            if (batch.entries[i].score > best) best = batch.entries[i].score;
        }
#endif
        system_state::publish_vision(roi, frame_id, captured_ms, result.completed_ms);
#if CONFIG_INT01B && defined(VIS04_STANDALONE)
        vis03::emit(frame_id, 0, captured_ms, result.completed_ms, roi_ms,
                    result.cat_us, result.dog_us, best);
#endif
    }
#if CONFIG_PETFEEDER_USB_DEBUG
    debug_transport::submit(std::move(debug_jpeg), jpeg_size, frame_id, result.detections,
                            result.cat_us / 1000.0, result.dog_us / 1000.0);
#endif
    return true;
}

void vision_task(void *)
{
    W2_DIAG("camera_before");
    if (camera::init() != ESP_OK) {
        system_state::invalidate_vision(VisionReason::CaptureError);
#if CONFIG_INT01B && defined(VIS04_STANDALONE)
        vis03::emit(0, 4);
#endif
        vTaskDelete(nullptr);
        return;
    }
    vTaskDelay(pdMS_TO_TICKS(1000));

    W2_DIAG("camera_after");
    W2_DIAG("models_before");
    CatDetect cat;
    DogDetect dog;
    W2_DIAG("models_after");
    uint32_t frame_id = 0;
    while (true) {
        const bool processed = process_frame(cat, dog, frame_id);
#if CONFIG_INT01B && defined(VIS04_STANDALONE)
        if (!processed) ++sense::camera_errors;
#endif
        if (processed && (frame_id == 1 || frame_id % 20 == 0)) {
            W2_DIAG(frame_id == 1 ? "first_inference" : "inference");
            const auto snapshot = system_state::read_vision();
            ESP_LOGI(TAG, "frame=%" PRIu32 " valid=%d presence=%d reason=%d stack_min=%u B",
                     frame_id, snapshot.vision.valid, static_cast<int>(snapshot.vision.state),
                     static_cast<int>(snapshot.vision.reason),
                     static_cast<unsigned>(uxTaskGetStackHighWaterMark(nullptr)));
        }
        vTaskDelay(pdMS_TO_TICKS(frame_delay_ms));
    }
}
}

esp_err_t start()
{
    return xTaskCreate(vision_task, "vision", task_stack_bytes, nullptr, 5, nullptr) == pdPASS
               ? ESP_OK : ESP_ERR_NO_MEM;
}
}
