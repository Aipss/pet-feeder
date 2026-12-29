#pragma once
#include "sdkconfig.h"
#if CONFIG_PETFEEDER_SENSE_IOT
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include <atomic>
namespace petfeeder::sense {
inline uint32_t boot_id{};
#if CONFIG_INT01B
inline std::atomic<unsigned> wifi_connections{}, mqtt_connections{}, tls_failures{};
inline std::atomic<unsigned> camera_frames{}, camera_errors{}, inferences{}, frame_held{};
#endif
inline std::atomic<unsigned> failures{0}, last_size{0}, last_caps{0};
inline void failed(size_t bytes, uint32_t caps, const char *) {
    // Never allocate or log in the allocator failure path.
    last_size.store(bytes, std::memory_order_relaxed);
    last_caps.store(caps, std::memory_order_relaxed);
    failures.fetch_add(1, std::memory_order_relaxed);
}
inline void diag(const char *phase) {
    constexpr unsigned mem = MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT;
    ESP_LOGI("W2","MEM stage=%s task=%s stack=%u free=%u min=%u largest=%u psram=%u psmin=%u dma=%u fail=%u size=%u caps=%u",
        phase, pcTaskGetName(nullptr), unsigned(uxTaskGetStackHighWaterMark(nullptr)),
        unsigned(heap_caps_get_free_size(mem)), unsigned(heap_caps_get_minimum_free_size(mem)),
        unsigned(heap_caps_get_largest_free_block(mem)), unsigned(heap_caps_get_free_size(MALLOC_CAP_SPIRAM)),
        unsigned(heap_caps_get_minimum_free_size(MALLOC_CAP_SPIRAM)),
        unsigned(heap_caps_get_free_size(MALLOC_CAP_DMA | MALLOC_CAP_INTERNAL)),
        failures.load(), last_size.load(), last_caps.load());
}
}
#define W2_DIAG(phase) ::petfeeder::sense::diag(phase)
#else
#define W2_DIAG(phase) ((void)0)
#endif
