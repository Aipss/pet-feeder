set(sources)
if(CONFIG_PETFEEDER_TIME_SERVICE)
    list(APPEND sources "trust.cpp" "time_task.cpp")
endif()
idf_component_register(SRCS ${sources} INCLUDE_DIRS "." PRIV_REQUIRES
    system_state esp_netif esp_timer lwip)
