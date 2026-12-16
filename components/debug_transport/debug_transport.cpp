#include "debug_transport.hpp"

#include "board.hpp"
#include "driver/usb_serial_jtag.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "mbedtls/base64.h"

#include <algorithm>
#include <cstdio>
#include <cstring>
#include <type_traits>

namespace petfeeder::debug_transport {
namespace {
constexpr char TAG[] = "usb_debug";
constexpr size_t max_jpeg_size = 256 * 1024;

struct DebugFrame {
    uint8_t *jpeg;
    size_t jpeg_size;
    uint32_t frame_id;
    DetectionBatch detections;
    double cat_ms;
    double dog_ms;
};
static_assert(std::is_trivially_copyable_v<DebugFrame>);

QueueHandle_t pending_frames;
uint32_t boot_id;

// UART owns logging. The USB task is the sole writer of protocol packets.
bool write_usb(const void *data, size_t length, int64_t deadline)
{
    const auto *bytes = static_cast<const uint8_t *>(data);
    while (length != 0)
    {
        const int64_t remaining = deadline - esp_timer_get_time();
        if (remaining <= 0)
            return false;

        const size_t chunk = std::min(length, size_t{1024});
        const auto ticks = pdMS_TO_TICKS(remaining / 1000);
        if (usb_serial_jtag_write_bytes(bytes, chunk, ticks) != static_cast<int>(chunk))
            return false;
        bytes += chunk;
        length -= chunk;
    }
    return true;
}

bool write_detections(const DetectionBatch &batch, int64_t deadline)
{
    for (size_t i = 0; i < batch.count; ++i) {
        const auto &det = batch.entries[i];
        const auto &box = det.inclusive_box;
        char entry[128];
        const int len = snprintf(entry, sizeof(entry),
            "%s{\"class\":\"%s\",\"score\":%.4f,\"box\":[%d,%d,%d,%d]}",
            i == 0 ? "" : ",", det.pet_class == PetClass::Cat ? "cat" : "dog", det.score,
            box.x1, box.y1, box.x2, box.y2);
        if (len < 0 || static_cast<size_t>(len) >= sizeof(entry) || !write_usb(entry, len, deadline)) {
            return false;
        }
    }
    return true;
}

bool send_debug_frame(const DebugFrame &frame)
{
    const auto jpeg_size = frame.jpeg_size;
    const auto *jpeg_data = frame.jpeg;
    const int width = board::image_width;
    const int height = board::image_height;
    const uint32_t frame_id = frame.frame_id;
    const double cat_ms = frame.cat_ms;
    const double dog_ms = frame.dog_ms;
    // The limit also bounds the receiver's line buffer.
    if (jpeg_size == 0 || jpeg_size > 256 * 1024)
        return false;

    const size_t capacity = 4 * ((jpeg_size + 2) / 3) + 1;
    auto *encoded = static_cast<unsigned char *>(
        heap_caps_malloc(capacity, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT));
    if (encoded == nullptr)
        return false;

    size_t encoded_len = 0;
    const int ret = mbedtls_base64_encode(encoded, capacity, &encoded_len, jpeg_data, jpeg_size);
    const uint32_t internal = MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT;
    const uint32_t psram = MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT;
    char header[512];
    const int len = snprintf(header, sizeof(header),
        "\n@PETFRAME@{\"type\":\"pet_frame\",\"transport\":\"usb-jtag-v1\","
        "\"boot_id\":%lu,\"frame\":%lu,\"width\":%d,\"height\":%d,"
        "\"cat_ms\":%.3f,\"dog_ms\":%.3f,\"internal_free\":%u,"
        "\"internal_min\":%u,\"internal_largest\":%u,\"psram_free\":%u,\"detections\":[",
        (unsigned long)boot_id, (unsigned long)frame_id, width, height, cat_ms, dog_ms,
        (unsigned)heap_caps_get_free_size(internal),
        (unsigned)heap_caps_get_minimum_free_size(internal),
        (unsigned)heap_caps_get_largest_free_block(internal),
        (unsigned)heap_caps_get_free_size(psram));

    // The leading LF ends any incomplete packet from a timed-out write.
    const int64_t deadline = esp_timer_get_time() + 500000;
    const bool sent = ret == 0 && len > 0 && static_cast<size_t>(len) < sizeof(header) &&
        write_usb(header, len, deadline) &&
        write_detections(frame.detections, deadline) &&
        write_usb("],\"jpeg\":\"", sizeof("],\"jpeg\":\"") - 1, deadline) &&
        write_usb(encoded, encoded_len, deadline) &&
        write_usb("\"}\n", 3, deadline);

    heap_caps_free(encoded);
    return sent;
}

void usb_task(void *)
{
    DebugFrame frame{};
    while (true) {
        if (xQueueReceive(pending_frames, &frame, portMAX_DELAY) == pdTRUE) {
            const JpegCopy jpeg(frame.jpeg);
            if (usb_serial_jtag_is_connected() && !send_debug_frame(frame)) {
                ESP_LOGW(TAG, "TX dropped frame %lu", static_cast<unsigned long>(frame.frame_id));
            }
        }
    }
}
}

void FreeJpeg::operator()(uint8_t *ptr) const
{
    heap_caps_free(ptr);
}

esp_err_t start()
{
    pending_frames = xQueueCreate(1, sizeof(DebugFrame));
    if (pending_frames == nullptr) {
        return ESP_ERR_NO_MEM;
    }
    auto config = USB_SERIAL_JTAG_DRIVER_CONFIG_DEFAULT();
    config.tx_buffer_size = 4096;
    auto err = usb_serial_jtag_driver_install(&config);
    if (err == ESP_OK) {
        boot_id = esp_random();
        if (xTaskCreate(usb_task, "usb_debug", 4096, nullptr, 4, nullptr) == pdPASS) {
            return ESP_OK;
        }
        usb_serial_jtag_driver_uninstall();
        err = ESP_ERR_NO_MEM;
    }
    vQueueDelete(pending_frames);
    pending_frames = nullptr;
    return err;
}

JpegCopy copy_jpeg(const uint8_t *data, size_t size)
{
    if (pending_frames == nullptr || !usb_serial_jtag_is_connected() ||
        uxQueueSpacesAvailable(pending_frames) == 0 || size == 0 || size > max_jpeg_size) {
        return {};
    }
    JpegCopy copy(static_cast<uint8_t *>(heap_caps_malloc(size, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT)));
    if (copy) {
        memcpy(copy.get(), data, size);
    }
    return copy;
}

void submit(JpegCopy jpeg, size_t size, uint32_t frame_id, const DetectionBatch &detections,
            double cat_ms, double dog_ms)
{
    if (!jpeg) {
        return;
    }
    DebugFrame frame{jpeg.release(), size, frame_id, detections, cat_ms, dog_ms};
    if (xQueueSend(pending_frames, &frame, 0) != pdTRUE) {
        heap_caps_free(frame.jpeg);
    }
}
}
