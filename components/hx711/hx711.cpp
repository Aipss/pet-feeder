#include "hx711.hpp"

#include "esp_attr.h"
#include "esp_rom_sys.h"
#include "hal/gpio_ll.h"

namespace petfeeder::hx711 {
namespace {
// Worst-case settling time at the common 10 SPS setting.
constexpr int64_t settling_ms = 400;

struct Bus {
    gpio_num_t sck;
    gpio_num_t dout;

    [[gnu::always_inline]] bool dout_high() const { return gpio_ll_get_level(&GPIO, dout); }
    [[gnu::always_inline]] void delay_us(unsigned us) const { esp_rom_delay_us(us); }

    [[gnu::always_inline]] bool pulse() const
    {
        gpio_ll_set_level(&GPIO, sck, 1);
        delay_us(1);
        const bool bit = dout_high();
        gpio_ll_set_level(&GPIO, sck, 0);
        delay_us(1);
        return bit;
    }
};
}

Hx711::Hx711(int sck, int dout, Mode mode, int64_t ready_timeout_ms)
    : sck_(static_cast<gpio_num_t>(sck)), dout_(static_cast<gpio_num_t>(dout)),
      mode_(mode), ready_timeout_ms_(ready_timeout_ms)
{
}

esp_err_t Hx711::init(int64_t now_ms)
{
    if (!GPIO_IS_VALID_OUTPUT_GPIO(sck_) || !GPIO_IS_VALID_GPIO(dout_) || sck_ == dout_ ||
        (mode_ != Mode::A128 && mode_ != Mode::B32 && mode_ != Mode::A64) ||
        ready_timeout_ms_ <= 0) {
        return ESP_ERR_INVALID_ARG;
    }

    gpio_config_t input{};
    input.pin_bit_mask = 1ULL << dout_;
    input.mode = GPIO_MODE_INPUT;
#if CONFIG_PETFEEDER_HX_RAW
    input.pull_down_en = GPIO_PULLDOWN_ENABLE;
#else
    input.pull_up_en = GPIO_PULLUP_ENABLE;
#endif
    auto result = gpio_config(&input);
    if (result != ESP_OK) {
        return result;
    }

    result = gpio_set_level(sck_, 0);
    if (result != ESP_OK) {
        return result;
    }
    gpio_config_t output{};
    output.pin_bit_mask = 1ULL << sck_;
    output.mode = GPIO_MODE_OUTPUT;
    result = gpio_config(&output);
    if (result == ESP_OK) {
        reset(now_ms);
    }
    return result;
}

void IRAM_ATTR Hx711::reset(int64_t now_ms)
{
#if !CONFIG_PETFEEDER_HX_RAW
    // Deliberate power-down pulse, followed by a return to conversion mode.
    portENTER_CRITICAL(&pulse_lock_);
    gpio_ll_set_level(&GPIO, sck_, 1);
    esp_rom_delay_us(80);
    gpio_ll_set_level(&GPIO, sck_, 0);
    portEXIT_CRITICAL(&pulse_lock_);
#endif
    settle_until_ms_ = now_ms + settling_ms;
    wait_since_ms_ = settle_until_ms_;
    needs_mode_selection_ = true;
}

ReadResult IRAM_ATTR Hx711::clock_sample(int32_t &adc)
{
    Bus bus{sck_, dout_};
    portENTER_CRITICAL(&pulse_lock_);
    const auto result = transfer(bus, mode_, adc);
    portEXIT_CRITICAL(&pulse_lock_);
    return result;
}

ReadResult Hx711::poll(int64_t now_ms, int32_t &adc)
{
    if (now_ms < settle_until_ms_) {
        return ReadResult::Waiting;
    }
    const auto readiness = ready_status(gpio_get_level(dout_), now_ms - wait_since_ms_,
                                        ready_timeout_ms_);
    if (readiness == ReadResult::Timeout) {
        reset(now_ms);
        return readiness;
    }
    if (readiness == ReadResult::Waiting) {
        return readiness;
    }
    const auto result = clock_sample(adc);
    if (result == ReadResult::ProtocolError) {
        reset(now_ms);
    }
    if (result != ReadResult::Sample) {
        return result;
    }

    if (needs_mode_selection_) {
        // The mode selected by these pulses applies to the next conversion.
        needs_mode_selection_ = false;
        settle_until_ms_ = now_ms + settling_ms;
        wait_since_ms_ = settle_until_ms_;
        return ReadResult::Waiting;
    }
    wait_since_ms_ = now_ms;
    return ReadResult::Sample;
}
}
