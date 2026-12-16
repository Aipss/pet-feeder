set(sources)
if(CONFIG_PETFEEDER_HX711)
    list(APPEND sources "hx711.cpp" "weight_channel.cpp" "weighing_task.cpp")
endif()
if(CONFIG_PETFEEDER_HX711_CONSOLE)
    list(APPEND sources "weighing_console.cpp")
endif()
idf_component_register(SRCS ${sources} INCLUDE_DIRS "."
    REQUIRES system_state PRIV_REQUIRES board esp_driver_gpio esp_timer nvs_flash console)
