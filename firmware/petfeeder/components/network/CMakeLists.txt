set(sources)
if(CONFIG_PETFEEDER_NETWORK)
    list(APPEND sources "station.cpp" "network_task.cpp")
endif()
idf_component_register(SRCS ${sources} INCLUDE_DIRS "." PRIV_REQUIRES
    system_state esp_wifi esp_event esp_netif esp_timer nvs_flash heap)
