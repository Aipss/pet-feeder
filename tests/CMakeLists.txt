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
