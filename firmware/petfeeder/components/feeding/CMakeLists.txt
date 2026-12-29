set(sources)
if(CONFIG_PETFEEDER_FEEDING)
    list(APPEND sources "controller.cpp" "feeding_task.cpp")
endif()
idf_component_register(SRCS ${sources} INCLUDE_DIRS "."
    REQUIRES system_state PRIV_REQUIRES dispense esp_timer nvs_flash)
