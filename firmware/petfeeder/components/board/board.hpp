#pragma once

#include "camera_pins.hpp"

#ifdef ESP_PLATFORM
#include "sdkconfig.h"
#endif

namespace petfeeder::board {
inline constexpr int image_width = 320;
inline constexpr int image_height = 240;
inline constexpr int camera_xclk_hz = 20000000;
inline constexpr int jpeg_quality = 12;
inline constexpr int camera_sccb_controller = 1;
// Config fields retained for esp32-camera. ESP32-S3 XCLK uses LCD_CAM.
inline constexpr int camera_ledc_timer = 0;
inline constexpr int camera_ledc_channel = 0;

inline constexpr int peripheral_i2c_controller = 0;
inline constexpr int peripheral_i2c_initial_hz = 100000;
inline constexpr int servo_ledc_timer = 1;
inline constexpr int servo_ledc_channel = 1;
inline constexpr int servo_pwm_hz = 50;

struct AdcInput {
    int gpio;
    int unit;
    int channel;
};

struct PinMap {
    int oled_sda, oled_scl;
    int environment_rx, hopper_rx;
    int hopper_dt, hopper_sck, bowl_dt, bowl_sck;
    int servo_pwm, servo_en;
    AdcInput battery_a, battery_b;
};

inline constexpr PinMap historical{
    1, 14, -1, -1, 39, 38, 42, 41, 21, -1, {-1, -1, -1}, {-1, -1, -1},
};
// UNVERIFIED: GPIO2/48 are board LED candidates, GPIO38–42 need schematic review.
inline constexpr PinMap carrier_v14{
    41, 42, 38, 39, 40, 21, 47, 14, 2, 48, {1, 1, 0}, {-1, -1, -1},
};

inline constexpr PinMap deploy{
    41, 42, 38, 39, 40, 21, 47, 14, 2, 1, {-1, -1, -1}, {-1, -1, -1},
};
// PER_READY is hardware-controlled and has no GPIO feedback to the ESP32.
inline constexpr int deploy_peripheral_settle_ms = 500;
inline constexpr int ads1115_address = 0x48;
inline constexpr int ads1115_battery_a_input = 0;
inline constexpr int ads1115_battery_b_input = 1;
#ifdef CONFIG_PETFEEDER_BOARD_DEPLOY
inline constexpr auto pins = deploy;
inline constexpr char profile_name[] = "Deploy Final SAFE";
#elif defined(CONFIG_PETFEEDER_BOARD_CARRIER_V14)
inline constexpr auto pins = carrier_v14;
inline constexpr char profile_name[] = "Carrier V1.4 (UNVERIFIED)";
#else
inline constexpr auto pins = historical;
inline constexpr char profile_name[] = "historical";
#endif

inline constexpr int peripheral_i2c_sda = pins.oled_sda;
inline constexpr int peripheral_i2c_scl = pins.oled_scl;
inline constexpr int BOWL_HX711_SCK = pins.bowl_sck;
inline constexpr int BOWL_HX711_DOUT = pins.bowl_dt;
inline constexpr int HOPPER_HX711_SCK = pins.hopper_sck;
inline constexpr int HOPPER_HX711_DOUT = pins.hopper_dt;
inline constexpr int servo_pwm_gpio = pins.servo_pwm;
inline constexpr int environment_uart = 1;
inline constexpr int hopper_uart = 2;
inline constexpr int sht40_baud = 9600;
#ifndef CONFIG_PETFEEDER_BOARD_DEPLOY
inline constexpr int battery_a_ratio_numerator = 133;
inline constexpr int battery_a_ratio_denominator = 33;
#endif

inline constexpr int sd_socket_gpio[] = {38, 39, 40};
inline constexpr int external_jtag_gpio[] = {39, 40, 41, 42};
inline constexpr int reserved_gpio[] = {
    0, 3, 45, 46,         // Strapping
    2, 48,               // Board LEDs pending electrical review
    19, 20, 43, 44,       // Native USB Serial/JTAG and UART0
    38, 39, 40, 41, 42,   // Unverified SD and external JTAG branches
};

enum class ResourceError { None, DisabledPin, InvalidPin, ReservedPin, DuplicatePin };

class GpioClaims {
public:
    constexpr ResourceError claim(int pin, bool active, bool verified_branch = false)
    {
        if (!active) return ResourceError::None;
        if (pin == -1) return ResourceError::DisabledPin;
        // GOOUUU header GPIOs, excluding Flash/PSRAM on 26–37.
        if (!((pin >= 0 && pin <= 21) || (pin >= 38 && pin <= 48))) {
            return ResourceError::InvalidPin;
        }
        for (const int reserved : reserved_gpio) {
            if (pin == reserved && !(verified_branch && pin >= 38 && pin <= 42)) {
                return ResourceError::ReservedPin;
            }
        }
        const auto bit = 1ULL << pin;
        if (used_ & bit) return ResourceError::DuplicatePin;
        used_ |= bit;
        return ResourceError::None;
    }

private:
    unsigned long long used_ = 0;
};

struct Features {
    bool oled = false;
    bool sht40 = false;
    bool hx711 = false;
    bool servo = false;
    bool battery_a = false;
    bool battery_b = false;
    bool closed_loop = false;
};

constexpr bool valid_adc(AdcInput input)
{
    // ESP32-S3 ADC1 GPIO1–10 and ADC2 GPIO11–20.
    return (input.unit == 1 || input.unit == 2) &&
           input.channel >= 0 && input.channel < 10 &&
           input.gpio == (input.unit == 1 ? 1 : 11) + input.channel;
}

constexpr bool valid_uart_pair(int environment, int hopper)
{
    // UART0 is reserved for the console.
    return environment >= 1 && environment <= 2 &&
           hopper >= 1 && hopper <= 2 && environment != hopper;
}

constexpr bool valid_i2c(int sccb, int peripheral)
{
    return sccb >= 0 && sccb <= 1 && peripheral >= 0 && peripheral <= 1 &&
           sccb != peripheral;
}

constexpr bool valid_ledc(int timer, int channel)
{
    // Retain the historical timer/channel 0 reservation. LCD_CAM produces XCLK.
    return timer >= 0 && timer < 4 && channel >= 0 && channel < 8 &&
           timer != camera_ledc_timer && channel != camera_ledc_channel;
}

constexpr ResourceError validate_gpio(PinMap map, Features features, bool is_carrier_v14,
                                     bool display_test = false, bool deploy_probe = false)
{
    GpioClaims claims;
    const bool i2c_active = features.oled || (features.sht40 && !is_carrier_v14);
    const bool uart_active = features.sht40 && is_carrier_v14;
    struct Claim { int pin; bool active; bool verified_branch = false; };
    const Claim assigned[] = {
        {CAM_PIN_PWDN, CAM_PIN_PWDN != -1}, {CAM_PIN_RESET, CAM_PIN_RESET != -1},
        {CAM_PIN_SIOD, true}, {CAM_PIN_SIOC, true}, {CAM_PIN_VSYNC, true},
        {CAM_PIN_HREF, true}, {CAM_PIN_XCLK, true}, {CAM_PIN_D0, true},
        {CAM_PIN_D1, true}, {CAM_PIN_D2, true}, {CAM_PIN_D3, true},
        {CAM_PIN_D4, true}, {CAM_PIN_D5, true}, {CAM_PIN_D6, true},
        {CAM_PIN_D7, true}, {CAM_PIN_PCLK, true},
        {map.oled_sda, i2c_active, display_test && is_carrier_v14},
        {map.oled_scl, i2c_active, display_test && is_carrier_v14},
        {map.environment_rx, uart_active || deploy_probe, deploy_probe},
        {map.hopper_rx, uart_active || deploy_probe, deploy_probe},
        {map.hopper_dt, features.hx711, deploy_probe && map.hopper_dt == 40}, {map.hopper_sck, features.hx711},
        {map.bowl_dt, features.hx711}, {map.bowl_sck, features.hx711},
        {map.servo_pwm, features.servo}, {map.servo_en, features.servo && is_carrier_v14},
        {map.battery_a.gpio, features.battery_a}, {map.battery_b.gpio, features.battery_b},
    };
    for (const auto &entry : assigned) {
        const auto error = claims.claim(entry.pin, entry.active, entry.verified_branch);
        if (error != ResourceError::None) return error;
    }
    return ResourceError::None;
}

constexpr bool valid_dependencies(Features features)
{
    return !features.closed_loop || (features.servo && features.hx711);
}

#ifdef ESP_PLATFORM
// Keep the H01 broad permissions and actuator gates closed independently of Kconfig.
#if CONFIG_PETFEEDER_BOARD_PERIPHERALS_ALLOWED || CONFIG_PETFEEDER_BOARD_ACTUATION_ALLOWED || \
    CONFIG_PETFEEDER_PERIPHERAL_I2C || CONFIG_PETFEEDER_OLED || CONFIG_PETFEEDER_SHT40 || \
    CONFIG_PETFEEDER_HX711 || CONFIG_PETFEEDER_HX711_CONSOLE || CONFIG_PETFEEDER_SERVO || \
    CONFIG_PETFEEDER_SERVO_CONSOLE || CONFIG_PETFEEDER_DISPENSE || CONFIG_PETFEEDER_FEEDING || \
    CONFIG_PETFEEDER_ONENET_REMOTE || CONFIG_PETFEEDER_BAT_ADC_A || CONFIG_PETFEEDER_BAT_ADC_B
#error "H01: peripheral and actuation features require hardware verification"
#endif
#if CONFIG_PETFEEDER_SSD1309
#if !(CONFIG_PETFEEDER_BOARD_CARRIER_V14 || CONFIG_PETFEEDER_BOARD_DEPLOY) || CONFIG_PETFEEDER_BOARD_HISTORICAL || \
    !CONFIG_SCCB_HARDWARE_I2C_DRIVER_NEW || !CONFIG_SCCB_HARDWARE_I2C_PORT1
#error "H02 SSD1309 requires a supported profile and camera SCCB on I2C1"
#endif
static_assert(pins.oled_sda == 41 && pins.oled_scl == 42 &&
              peripheral_i2c_controller == 0 && peripheral_i2c_initial_hz == 100000);
static_assert(validate_gpio(pins, {true}, true, true) == ResourceError::None);
#endif
#endif

#if CONFIG_PETFEEDER_SENSE_IOT
#if !CONFIG_PETFEEDER_BOARD_DEPLOY || !CONFIG_PETFEEDER_HX_RAW || !CONFIG_PETFEEDER_HX_CAL || !CONFIG_PETFEEDER_UART_ENVIRONMENT || !CONFIG_PETFEEDER_SSD1309
#error "W2 requires the complete calibrated Deploy dashboard"
#endif
#if !CONFIG_PETFEEDER_NETWORK || !CONFIG_PETFEEDER_TIME_SERVICE || !CONFIG_PETFEEDER_ONENET || !CONFIG_MBEDTLS_HAVE_TIME_DATE
#error "W2 requires trusted time and OneNET TLS"
#endif
#if CONFIG_PF_R2_USB || CONFIG_PETFEEDER_UART_PROBE || CONFIG_PETFEEDER_USB_DEBUG || !CONFIG_ESP_CONSOLE_SECONDARY_USB_SERIAL_JTAG
#error "W2 reserves the USB text console, UART sensors and passive GPIOs"
#endif
static_assert(pins.servo_en == 1 && pins.servo_pwm == 2);
#endif
#if CONFIG_PETFEEDER_HX_RAW
#if !CONFIG_PETFEEDER_SENSE_IOT && (!CONFIG_PETFEEDER_BOARD_DEPLOY || !CONFIG_PETFEEDER_UART_ENVIRONMENT || !CONFIG_PETFEEDER_SSD1309 || CONFIG_PETFEEDER_NETWORK || CONFIG_PETFEEDER_TIME_SERVICE || CONFIG_PETFEEDER_ONENET)
#error "H04-A requires offline Deploy dashboard"
#endif
static_assert(pins.hopper_dt == 40 && pins.hopper_sck == 21 && pins.bowl_dt == 47 && pins.bowl_sck == 14);
static_assert(validate_gpio(pins, {true,false,true}, true,true,true) == ResourceError::None);
#endif
static_assert(deploy.servo_en == 1 && deploy.servo_pwm == 2 &&
              !valid_adc(deploy.battery_a) && !valid_adc(deploy.battery_b));
static_assert(validate_gpio(deploy, {true}, true, true, true) == ResourceError::None);
#if CONFIG_PETFEEDER_UART_PROBE && CONFIG_PETFEEDER_UART_ENVIRONMENT
#error "UART_PROBE and UART_ENVIRONMENT cannot both own UART1/UART2"
#endif
#if CONFIG_PETFEEDER_UART_ENVIRONMENT && !CONFIG_PETFEEDER_BOARD_DEPLOY
#error "UART_ENVIRONMENT requires the final Deploy Board"
#endif
#if defined(CONFIG_PETFEEDER_UART_PROBE) && !defined(CONFIG_PETFEEDER_BOARD_DEPLOY)
#error "H03-A UART probe requires the final Deploy Board"
#endif
static_assert(validate_gpio(pins, {}, false) == ResourceError::None);
static_assert(valid_uart_pair(environment_uart, hopper_uart));
static_assert(valid_i2c(camera_sccb_controller, peripheral_i2c_controller));
static_assert(valid_ledc(servo_ledc_timer, servo_ledc_channel));
static_assert(valid_adc(carrier_v14.battery_a));
static_assert(!valid_adc(carrier_v14.battery_b));
static_assert(valid_dependencies({}));
}
