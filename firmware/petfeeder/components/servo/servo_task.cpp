#include "servo_task.hpp"

#include "board.hpp"
#include "dispense_port.hpp"
#include "servo.hpp"
#include "system_state.hpp"

#include "driver/gpio.h"
#include "driver/ledc.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "nvs.h"
#include "nvs_flash.h"

namespace petfeeder::servo {
namespace {

constexpr char tag[] = "servo";
constexpr char nvs_namespace[] = "servo_gate";
constexpr char config_key[] = "mechanics";
constexpr auto speed = LEDC_LOW_SPEED_MODE;
constexpr auto timer = static_cast<ledc_timer_t>(board::servo_ledc_timer);
constexpr auto channel = static_cast<ledc_channel_t>(board::servo_ledc_channel);
constexpr auto gpio = static_cast<gpio_num_t>(board::servo_pwm_gpio);
constexpr auto resolution = LEDC_TIMER_14_BIT;
static_assert(SOC_LEDC_SUPPORT_XTAL_CLOCK && SOC_LEDC_TIMER_BIT_WIDTH >= resolution);
static_assert(board::servo_pwm_hz == 50 && board::servo_ledc_timer < LEDC_TIMER_MAX &&
              board::servo_ledc_channel < LEDC_CHANNEL_MAX);

bool checked(const char *operation, esp_err_t result)
{
    if (result == ESP_OK) return true;
    ESP_LOGE(tag, "%s: %s", operation, esp_err_to_name(result));
    return false;
}

class LedcPwm final : public Pwm {
public:
    bool init() override
    {
        ledc_timer_config_t timer_config{};
        timer_config.speed_mode = speed;
        timer_config.duty_resolution = resolution;
        timer_config.timer_num = timer;
        timer_config.freq_hz = board::servo_pwm_hz;
        timer_config.clk_cfg = LEDC_USE_XTAL_CLK;
        if (!checked("timer configuration", ledc_timer_config(&timer_config))) return false;
        if (ledc_get_freq(speed, timer) != board::servo_pwm_hz) {
            ESP_LOGE(tag, "unexpected PWM frequency");
            return false;
        }

        ledc_channel_config_t channel_config{};
        channel_config.gpio_num = gpio;
        channel_config.speed_mode = speed;
        channel_config.channel = channel;
        channel_config.intr_type = LEDC_INTR_DISABLE;
        channel_config.timer_sel = timer;
        channel_config.duty = 0;
        channel_config.hpoint = 0;
        pin_claimed_ = true;
        if (!checked("channel configuration", ledc_channel_config(&channel_config))) return false;
        channel_ready_ = true;
        return stop();
    }

    bool set_pulse(uint16_t pulse) override
    {
        uint32_t duty;
        return channel_ready_ &&
               pulse_to_duty(board::servo_pwm_hz, resolution, pulse, duty) &&
               checked("set duty", ledc_set_duty(speed, channel, duty)) &&
               checked("update duty", ledc_update_duty(speed, channel));
    }

    bool stop() override
    {
        if (!pin_claimed_) return true;
        if (channel_ready_ && checked("stop PWM", ledc_stop(speed, channel, 0))) return true;
        // Best effort: disconnect the pin from the peripheral and hold it low.
        // A failed LEDC stop still reports a fault, even if GPIO fallback worked.
        gpio_config_t idle_pin{};
        idle_pin.pin_bit_mask = uint64_t{1} << gpio;
        idle_pin.mode = GPIO_MODE_DISABLE;
        idle_pin.pull_down_en = GPIO_PULLDOWN_ENABLE;
        const bool idle = checked("disable PWM pin", gpio_config(&idle_pin)) &&
                          checked("set GPIO idle low", gpio_set_level(gpio, 0)) &&
                          checked("enable GPIO idle output", gpio_set_direction(gpio, GPIO_MODE_OUTPUT));
        if (idle && !channel_ready_) pin_claimed_ = false;
        return idle && !channel_ready_;
    }

private:
    bool pin_claimed_ = false;
    bool channel_ready_ = false;
};

class NvsConfigStore final : public ConfigStore {
public:
    ConfigStatus load(GateConfig &config) override
    {
        if (!checked("NVS initialization", nvs_flash_init())) return ConfigStatus::StorageError;
        nvs_handle_t handle;
        auto result = nvs_open(nvs_namespace, NVS_READONLY, &handle);
        size_t size = sizeof(config);
        if (result == ESP_OK) {
            result = nvs_get_blob(handle, config_key, &config, &size);
            nvs_close(handle);
        }
        if (result == ESP_ERR_NVS_NOT_FOUND) return ConfigStatus::Missing;
        if (result == ESP_ERR_NVS_INVALID_LENGTH || result == ESP_ERR_NVS_TYPE_MISMATCH ||
            (result == ESP_OK && size != sizeof(config))) return ConfigStatus::Invalid;
        return checked("NVS load", result) ? ConfigStatus::Valid : ConfigStatus::StorageError;
    }

    bool save(const GateConfig &config) override
    {
        // NVS init is idempotent and internally locked. Never erase the shared partition.
        if (!checked("NVS initialization", nvs_flash_init())) return false;
        nvs_handle_t handle;
        auto result = nvs_open(nvs_namespace, NVS_READWRITE, &handle);
        if (!checked("NVS open", result)) return false;
        result = nvs_set_blob(handle, config_key, &config, sizeof(config));
        if (result == ESP_OK) result = nvs_commit(handle);
        nvs_close(handle);
        return checked("NVS save", result);
    }
};

portMUX_TYPE queue_lock = portMUX_INITIALIZER_UNLOCKED;
Mailbox mailbox;
bool accepting = false;

Result submit(const Action &action)
{
    portENTER_CRITICAL(&queue_lock);
    const auto result = accepting ? mailbox.submit(action) : Result::Rejected;
    portEXIT_CRITICAL(&queue_lock);
    return result;
}

void run(void *)
{
    LedcPwm pwm;
    NvsConfigStore storage;
    Gate gate{true, pwm, storage};
    gate.initialize(esp_timer_get_time() / 1000);
    system_state::publish_servo(gate.state());
    portENTER_CRITICAL(&queue_lock);
    accepting = true;
    portEXIT_CRITICAL(&queue_lock);

    Fault previous = Fault::None;
    for (;;) {
        Action action;
        portENTER_CRITICAL(&queue_lock);
        const bool has_action = mailbox.take(action);
        portEXIT_CRITICAL(&queue_lock);

        const auto now = esp_timer_get_time() / 1000;
        if (has_action) {
            const auto result = gate.execute(action, now);
            if (result != Result::Ok || action.operation != Operation::Control) {
                ESP_LOGI(tag, "action %u/%u result=%u", static_cast<unsigned>(action.operation),
                         static_cast<unsigned>(action.command), static_cast<unsigned>(result));
            }
        } else {
            gate.tick(now);
        }
        const auto &state = gate.state();
        system_state::publish_servo(state);
        if (has_action) {
            portENTER_CRITICAL(&queue_lock);
            mailbox.complete();
            portEXIT_CRITICAL(&queue_lock);
        }
        if (state.fault != previous) {
            if (state.fault != Fault::None) {
                ESP_LOGE(tag, "fault=%u trigger=%u target=%u; physical position unverified",
                         static_cast<unsigned>(state.fault), static_cast<unsigned>(state.fault_trigger),
                         static_cast<unsigned>(state.commanded_position));
            }
            previous = state.fault;
        }
        vTaskDelay(1);
    }
}
}

esp_err_t start()
{
    if (xTaskCreate(run, "servo", 4096, nullptr, 3, nullptr) == pdPASS) return ESP_OK;
    ServoState state;
    state.enabled = true;
    state.status = Status::Fault;
    state.fault = state.fault_trigger = Fault::Task;
    system_state::publish_servo(state);
    return ESP_ERR_NO_MEM;
}

Result request(Command command)
{
#if CONFIG_PETFEEDER_FEEDING
    if (command == Command::MoveOpen || command == Command::MovePartial) return Result::Rejected;
#endif
    Action action;
    action.command = command;
    return valid_command(command) ? submit(action) : Result::Invalid;
}

uint32_t DispensePort::acquire()
{
    portENTER_CRITICAL(&queue_lock);
    const auto lease = accepting ? mailbox.acquire() : 0;
    portEXIT_CRITICAL(&queue_lock);
    return lease;
}

void DispensePort::release(uint32_t lease)
{
    portENTER_CRITICAL(&queue_lock);
    mailbox.release(lease);
    portEXIT_CRITICAL(&queue_lock);
}

bool DispensePort::interrupted(uint32_t lease)
{
    portENTER_CRITICAL(&queue_lock);
    const bool interrupted = mailbox.interrupted(lease);
    portEXIT_CRITICAL(&queue_lock);
    return interrupted;
}

Result DispensePort::request(uint32_t lease, Command command, uint32_t &ticket)
{
    portENTER_CRITICAL(&queue_lock);
    const auto result = mailbox.submit_owned(lease, command, ticket);
    portEXIT_CRITICAL(&queue_lock);
    return result;
}

#if CONFIG_PETFEEDER_SERVO_CONSOLE
Result submit_maintenance(const Action &action)
{
#if CONFIG_PETFEEDER_FEEDING
    if (action.operation != Operation::Configure) return Result::Rejected;
#endif
    return action.operation == Operation::Control ? Result::Invalid : submit(action);
}
#endif
}
