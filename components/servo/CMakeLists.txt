set(sources)
if(CONFIG_PETFEEDER_SERVO)
    list(APPEND sources "gate.cpp" "servo_task.cpp")
endif()
if(CONFIG_PETFEEDER_SERVO_CONSOLE)
    list(APPEND sources "servo_console.cpp")
endif()
idf_component_register(SRCS ${sources} INCLUDE_DIRS "."
    REQUIRES system_state PRIV_REQUIRES board esp_driver_gpio esp_driver_ledc esp_timer nvs_flash console)
