#include "board.hpp"
#include "dispense.hpp"
#include "feeding.hpp"
#include "servo.hpp"

#include <cstdio>
#include <initializer_list>

namespace pf = petfeeder;
using namespace pf::board;

static_assert(validate_gpio(historical, {}, false) == ResourceError::None);
static_assert(validate_gpio(carrier_v14, {}, true) == ResourceError::None);
static_assert(validate_gpio(historical, {true, true}, false) == ResourceError::None);
static_assert(validate_gpio(carrier_v14, {true}, true) == ResourceError::ReservedPin);
static_assert(validate_gpio(carrier_v14, {false, true}, true) == ResourceError::ReservedPin);
static_assert(validate_gpio(carrier_v14, {false, false, true}, true) == ResourceError::ReservedPin);
static_assert(validate_gpio(carrier_v14, {false, false, false, true}, true) == ResourceError::ReservedPin);
static_assert(validate_gpio(carrier_v14, {false, false, false, false, true}, true) == ResourceError::None);
static_assert(validate_gpio(carrier_v14, {false, false, false, false, false, true}, true) ==
              ResourceError::DisabledPin);

static_assert([] {
    auto map = historical;
    map.oled_sda = CAM_PIN_SIOD;
    return validate_gpio(map, {true}, false) == ResourceError::DuplicatePin;
}());
static_assert([] {
    auto map = historical;
    map.oled_sda = 25;
    return validate_gpio(map, {true}, false) == ResourceError::InvalidPin;
}());
static_assert(deploy.servo_en == 1 && deploy.servo_pwm == 2);
static_assert(!valid_adc(deploy.battery_a) && !valid_adc(deploy.battery_b));
static_assert(ads1115_address == 0x48 && ads1115_battery_a_input == 0 &&
              ads1115_battery_b_input == 1);
static_assert(validate_gpio(deploy, {true}, true, true, true) == ResourceError::None);
static_assert([] {
    auto map = deploy;
    map.hopper_rx = map.environment_rx;
    return validate_gpio(map, {true}, true, true, true) == ResourceError::DuplicatePin;
}());
static_assert(!valid_uart_pair(1, 1) && !valid_uart_pair(0, 2));
static_assert(!valid_i2c(1, 1) && !valid_i2c(0, 2));
static_assert(!valid_ledc(0, 1) && !valid_ledc(1, 0) && !valid_ledc(1, 8));
static_assert(!valid_adc({1, 2, 0}) && !valid_adc({1, 1, 1}));
static_assert(!valid_dependencies({false, false, true, false, false, false, true}));
static_assert(valid_dependencies({false, false, true, true, false, false, true}));

int main()
{
    using pf::feeding::Source;
    for (const auto source : {Source::AutoVision, Source::LocalManual,
                              Source::RemoteManual, Source::Scheduled}) {
        pf::feeding::Request request{};
        request.source = source;
        if (pf::feeding::request(request) != pf::feeding::Submit::Disabled) {
            std::fprintf(stderr, "Feeding accepted source %d\n", static_cast<int>(source));
            return 1;
        }
    }
    if (pf::feeding::administer(pf::feeding::Admin::ConfirmHardware) != pf::feeding::Submit::Disabled ||
        pf::feeding::administer(pf::feeding::Admin::AutoOn) != pf::feeding::Submit::Disabled ||
        pf::dispense::request({}) != pf::dispense::Submission::Disabled ||
        pf::servo::request(pf::servo::Command::Arm) != pf::servo::Result::Disabled ||
        pf::servo::request(pf::servo::Command::MoveOpen) != pf::servo::Result::Disabled ||
        pf::servo::request(pf::servo::Command::MovePartial) != pf::servo::Result::Disabled) {
        std::fprintf(stderr, "Actuation entry point did not reject a request\n");
        return 1;
    }
}

static_assert(petfeeder::board::deploy.environment_rx == 38 &&
              petfeeder::board::deploy.hopper_rx == 39 &&
              petfeeder::board::deploy.hopper_dt == 40 &&
              petfeeder::board::deploy.hopper_sck == 21 &&
              petfeeder::board::deploy.bowl_dt == 47 &&
              petfeeder::board::deploy.bowl_sck == 14 &&
              petfeeder::board::ads1115_address != 0x3c);

// Check both offline profiles without granting ownership of reserved GPIO2.
static_assert([] {
    for (bool hx : {false, true}) {
        if (validate_gpio(deploy, {true,false,hx,true}, true,true,true)
            != ResourceError::ReservedPin) return false;
        for (int pin : {deploy.servo_en, deploy.servo_pwm}) {
            for (int other : {CAM_PIN_SIOD,CAM_PIN_SIOC,CAM_PIN_VSYNC,CAM_PIN_HREF,
                 CAM_PIN_XCLK,CAM_PIN_D0,CAM_PIN_D1,CAM_PIN_D2,CAM_PIN_D3,CAM_PIN_D4,
                 CAM_PIN_D5,CAM_PIN_D6,CAM_PIN_D7,CAM_PIN_PCLK,deploy.oled_sda,
                 deploy.oled_scl,deploy.environment_rx,deploy.hopper_rx,deploy.hopper_dt,
                 deploy.hopper_sck,deploy.bowl_dt,deploy.bowl_sck})
                if (pin == other) return false;
        }
    }
    return deploy.servo_en == 1 && deploy.servo_pwm == 2;
}());
