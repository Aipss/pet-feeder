set(sources)
if(CONFIG_PETFEEDER_DISPENSE)
    list(APPEND sources "controller.cpp" "task.cpp")
endif()
idf_component_register(SRCS ${sources} INCLUDE_DIRS "."
    REQUIRES system_state PRIV_REQUIRES servo esp_timer)
