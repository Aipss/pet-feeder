cmake_minimum_required(VERSION 3.16)
project(petfeeder_host_tests LANGUAGES CXX)

enable_testing()
find_package(Python3 REQUIRED COMPONENTS Interpreter)
set(core ../components/vision_core)
add_library(vision_core STATIC ${core}/roi.cpp ${core}/vision_state.cpp)
target_include_directories(vision_core PUBLIC ${core})
target_compile_features(vision_core PUBLIC cxx_std_17)
target_compile_options(vision_core PRIVATE -Wall -Wextra -Wpedantic -Werror)

add_executable(core_test core_test.cpp)
add_executable(parity_driver parity_driver.cpp)
foreach(test_target core_test parity_driver)
    target_link_libraries(${test_target} PRIVATE vision_core)
    target_compile_options(${test_target} PRIVATE -Wall -Wextra -Wpedantic -Werror)
endforeach()
add_test(NAME native_core COMMAND core_test)
add_test(NAME python_cpp_parity
    COMMAND ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/test_parity.py
            $<TARGET_FILE:parity_driver>)
set_tests_properties(native_core python_cpp_parity PROPERTIES TIMEOUT 15)

add_executable(weight_test weight_test.cpp ../components/hx711/weight_channel.cpp)
target_include_directories(weight_test PRIVATE
    ../components/hx711 ../components/system_state ../components/board)
target_compile_features(weight_test PRIVATE cxx_std_17)
target_compile_options(weight_test PRIVATE -Wall -Wextra -Wpedantic -Werror)
add_test(NAME native_weight COMMAND weight_test)
set_tests_properties(native_weight PROPERTIES TIMEOUT 15)

add_executable(peripheral_test peripheral_test.cpp ../components/peripheral_i2c/screen.cpp)
target_include_directories(peripheral_test PRIVATE
    ../components/peripheral_i2c ../components/system_state ../components/board)
target_link_libraries(peripheral_test PRIVATE vision_core)
target_compile_options(peripheral_test PRIVATE -Wall -Wextra -Wpedantic -Werror)
add_test(NAME native_peripheral COMMAND peripheral_test)
set_tests_properties(native_peripheral PROPERTIES TIMEOUT 15)

add_executable(servo_test servo_test.cpp ../components/servo/gate.cpp)
target_include_directories(servo_test PRIVATE
    ../components/servo ../components/system_state ../components/board)
target_compile_features(servo_test PRIVATE cxx_std_17)
target_compile_options(servo_test PRIVATE -Wall -Wextra -Wpedantic -Werror)
add_test(NAME native_servo COMMAND servo_test)
set_tests_properties(native_servo PROPERTIES TIMEOUT 15)

add_executable(dispense_test dispense_test.cpp ../components/dispense/controller.cpp ../components/servo/gate.cpp)
target_include_directories(dispense_test PRIVATE
    ../components/dispense ../components/servo ../components/system_state)
target_compile_features(dispense_test PRIVATE cxx_std_17)
target_compile_options(dispense_test PRIVATE -Wall -Wextra -Wpedantic -Werror)
add_test(NAME native_dispense COMMAND dispense_test)
set_tests_properties(native_dispense PROPERTIES TIMEOUT 15)

add_executable(feeding_test feeding_test.cpp ../components/feeding/controller.cpp)
target_include_directories(feeding_test PRIVATE ../components/feeding ../components/system_state)
target_link_libraries(feeding_test PRIVATE vision_core)
target_compile_options(feeding_test PRIVATE -Wall -Wextra -Wpedantic -Werror)
add_test(NAME native_feeding COMMAND feeding_test)
set_tests_properties(native_feeding PROPERTIES TIMEOUT 15)

add_executable(network_time_test network_time_test.cpp ../components/network/station.cpp
    ../components/time_service/trust.cpp ../components/feeding/controller.cpp)
target_include_directories(network_time_test PRIVATE ../components/network
    ../components/time_service ../components/feeding ../components/system_state)
target_link_libraries(network_time_test PRIVATE vision_core)
target_compile_options(network_time_test PRIVATE -Wall -Wextra -Wpedantic -Werror)
add_test(NAME native_network_time COMMAND network_time_test)
set_tests_properties(native_network_time PROPERTIES TIMEOUT 15)

enable_language(C)
find_path(PETFEEDER_CJSON_DIR cJSON.c HINTS "$ENV{IDF_PATH}/components/json/cJSON"
    "/home/aipss/esp/esp-idf/components/json/cJSON" REQUIRED)
add_library(onenet_cjson STATIC ${PETFEEDER_CJSON_DIR}/cJSON.c)
target_include_directories(onenet_cjson PUBLIC ${PETFEEDER_CJSON_DIR})
add_executable(onenet_test onenet_test.cpp ../components/onenet/protocol.cpp
    ../components/onenet/controller.cpp)
target_include_directories(onenet_test PRIVATE ../components/onenet ../components/system_state)
target_link_libraries(onenet_test PRIVATE vision_core onenet_cjson)
target_compile_options(onenet_test PRIVATE -Wall -Wextra -Wpedantic -Werror)
add_test(NAME native_onenet COMMAND onenet_test)
set_tests_properties(native_onenet PROPERTIES TIMEOUT 15)

add_executable(board_test board_test.cpp)
# Exercise the firmware's disabled submission APIs without linking hardware drivers.
file(WRITE "${CMAKE_CURRENT_BINARY_DIR}/h01-test-config/sdkconfig.h"
    "/* H01 host fixture: all peripheral and actuator features disabled. */\n")
target_include_directories(board_test PRIVATE "${CMAKE_CURRENT_BINARY_DIR}/h01-test-config"
    ../components/board ../components/servo ../components/dispense ../components/feeding
    ../components/system_state)
target_compile_features(board_test PRIVATE cxx_std_17)
target_compile_options(board_test PRIVATE -Wall -Wextra -Wpedantic -Werror)
add_test(NAME native_board_safety COMMAND board_test)
set_tests_properties(native_board_safety PROPERTIES TIMEOUT 15)

add_executable(ssd1309_test ssd1309_test.cpp ../components/peripheral_i2c/screen.cpp
    ../components/peripheral_i2c/oled_pages.cpp)
target_include_directories(ssd1309_test PRIVATE ../components/peripheral_i2c
    ../components/system_state ../components/board)
target_link_libraries(ssd1309_test PRIVATE vision_core)
target_compile_options(ssd1309_test PRIVATE -Wall -Wextra -Wpedantic -Werror)
add_test(NAME native_ssd1309 COMMAND ssd1309_test)
set_tests_properties(native_ssd1309 PROPERTIES TIMEOUT 15)

add_test(NAME board_config_guard COMMAND ${Python3_EXECUTABLE} -B
    ${CMAKE_CURRENT_SOURCE_DIR}/test_board_config.py ${CMAKE_CXX_COMPILER}
    ${CMAKE_CURRENT_SOURCE_DIR}/../components/board)
set_tests_properties(board_config_guard PROPERTIES TIMEOUT 15)

add_executable(probe_test probe_test.cpp)
add_test(NAME deploy_probe COMMAND probe_test)

add_executable(uart_environment_test uart_environment_test.cpp
    ../components/environment_uart/parser.cpp)
target_include_directories(uart_environment_test PRIVATE
    ../components/environment_uart ../components/system_state)
target_compile_features(uart_environment_test PRIVATE cxx_std_17)
target_compile_options(uart_environment_test PRIVATE -Wall -Wextra -Wpedantic -Werror)
add_test(NAME native_uart_environment COMMAND uart_environment_test)
set_tests_properties(native_uart_environment PROPERTIES TIMEOUT 15)

target_compile_definitions(ssd1309_test PRIVATE OLED_TEST_BOUNDS)
add_test(NAME deploy_dashboard COMMAND ssd1309_test --dashboard)

add_executable(inhibit_test inhibit_test.cpp)
target_include_directories(inhibit_test PRIVATE ../components/servo)
target_compile_features(inhibit_test PRIVATE cxx_std_17)
target_compile_options(inhibit_test PRIVATE -Wall -Wextra -Wpedantic -Werror)
add_test(NAME servo_inhibit COMMAND inhibit_test)
set_tests_properties(servo_inhibit PROPERTIES TIMEOUT 10)

add_executable(bench_test bench_test.cpp)
target_include_directories(bench_test PRIVATE ../components/servo)
target_compile_features(bench_test PRIVATE cxx_std_17)
target_compile_options(bench_test PRIVATE -Wall -Wextra -Wpedantic -Werror)
add_test(NAME servo_bench COMMAND bench_test)
set_tests_properties(servo_bench PROPERTIES TIMEOUT 10)

add_executable(power_test power_test.cpp)
target_include_directories(power_test PRIVATE ../components/servo)
target_compile_features(power_test PRIVATE cxx_std_17)
target_compile_options(power_test PRIVATE -Wall -Wextra -Wpedantic -Werror)
add_test(NAME power_only COMMAND power_test)
set_tests_properties(power_only PROPERTIES TIMEOUT 10)

# Compile the real R2 dispatcher, tick and TX formatter against host-only IDF doubles.
set(mock_dir ${CMAKE_CURRENT_BINARY_DIR}/r2_stubs)
foreach(header freertos/FreeRTOS.h freertos/queue.h freertos/task.h board.hpp
        driver/gpio.h driver/usb_serial_jtag_select.h esp_freertos_hooks.h esp_heap_caps.h
        esp_log.h esp_random.h esp_system.h esp_timer.h soc/io_mux_reg.h soc/gpio_reg.h)
    file(WRITE "${mock_dir}/${header}" "// Definitions in usb_r2_test.cpp\n")
endforeach()
foreach(dry 0 1)
    add_executable(r2_${dry} usb_r2_test.cpp)
    target_compile_features(r2_${dry} PRIVATE cxx_std_20)
    target_compile_definitions(r2_${dry} PRIVATE CONFIG_PF_R2_DRY=${dry})
    target_include_directories(r2_${dry} PRIVATE ${mock_dir} ../components/servo)
    target_compile_options(r2_${dry} PRIVATE -UNDEBUG -Wall -Wextra -Werror)
    add_test(NAME r2_dispatch_dry_${dry} COMMAND r2_${dry})
endforeach()
add_test(NAME r2_ownership COMMAND ${Python3_EXECUTABLE} -B
    ${CMAKE_CURRENT_SOURCE_DIR}/test_r2_owner.py)

foreach(header rtc_cntl_reg rtc_io_reg sens_reg gpio_sig_map)
    file(WRITE "${mock_dir}/soc/${header}.h" "// Definitions in usb_r2_test.cpp\n")
endforeach()
foreach(dry 0 1)
    add_executable(r3_${dry} usb_r2_test.cpp)
    target_compile_features(r3_${dry} PRIVATE cxx_std_20)
    target_compile_definitions(r3_${dry} PRIVATE CONFIG_PF_R2_DRY=${dry} CONFIG_PF_R3_DIAG=1)
    target_include_directories(r3_${dry} PRIVATE ${mock_dir} ../components/servo)
    target_compile_options(r3_${dry} PRIVATE -UNDEBUG -Wall -Wextra -Werror)
    foreach(test normal delayed stuck rebound latch config gpio2 hold rtc lease disconnect live interlock)
        add_test(NAME r3_${test}_dry_${dry} COMMAND r3_${dry} ${test})
    endforeach()
endforeach()

add_executable(behavior_test behavior_test.cpp ../components/behavior_core/behavior.cpp)
target_include_directories(behavior_test PRIVATE ../components/behavior_core ../components/system_state)
target_link_libraries(behavior_test PRIVATE vision_core)
target_compile_options(behavior_test PRIVATE -Wall -Wextra -Wpedantic -Werror)
add_test(NAME native_behavior COMMAND behavior_test)
set_tests_properties(native_behavior PROPERTIES TIMEOUT 15)

add_executable(sense_iot_test onenet_test.cpp ../components/onenet/protocol.cpp
    ../components/onenet/controller.cpp)
target_include_directories(sense_iot_test PRIVATE ../components/onenet ../components/system_state)
target_link_libraries(sense_iot_test PRIVATE vision_core onenet_cjson)
target_compile_definitions(sense_iot_test PRIVATE CONFIG_PETFEEDER_SENSE_IOT=1)
target_compile_options(sense_iot_test PRIVATE -Wall -Wextra -Wpedantic -Werror)
add_test(NAME native_sense_iot COMMAND sense_iot_test)
set_tests_properties(native_sense_iot PROPERTIES TIMEOUT 15)

add_executable(int01b_test int01b_test.cpp ../components/hx711/weight_channel.cpp
    ../components/onenet/protocol.cpp ../components/behavior_core/behavior.cpp)
target_include_directories(int01b_test PRIVATE ../components/hx711 ../components/system_state
    ../components/behavior_core ../../../tools/vis03)
target_link_libraries(int01b_test PRIVATE vision_core onenet_cjson)
target_compile_definitions(int01b_test PRIVATE CONFIG_PETFEEDER_SENSE_IOT=1 VIS04_STANDALONE=1)
target_compile_options(int01b_test PRIVATE -UNDEBUG -Wall -Wextra -Wpedantic -Werror)
add_test(NAME native_int01b COMMAND int01b_test)
set_tests_properties(native_int01b PROPERTIES TIMEOUT 15)

add_executable(w2_audit_test w2_audit_test.cpp ../components/onenet/protocol.cpp
    ../components/onenet/controller.cpp)
target_include_directories(w2_audit_test PRIVATE ../components/onenet ../components/system_state)
target_link_libraries(w2_audit_test PRIVATE vision_core onenet_cjson)
target_compile_definitions(w2_audit_test PRIVATE CONFIG_PETFEEDER_SENSE_IOT=1 CONFIG_INT01B=1)
target_compile_options(w2_audit_test PRIVATE -UNDEBUG -Wall -Wextra -Wpedantic -Werror)
add_test(NAME native_w2_audit COMMAND w2_audit_test)
set_tests_properties(native_w2_audit PROPERTIES TIMEOUT 15)
