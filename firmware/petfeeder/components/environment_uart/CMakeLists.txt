set(sources)
if(CONFIG_PETFEEDER_UART_ENVIRONMENT)
    list(APPEND sources "parser.cpp" "uart_sensor.cpp")
endif()
idf_component_register(SRCS ${sources} INCLUDE_DIRS "."
    PRIV_REQUIRES board system_state esp_driver_uart esp_timer)
