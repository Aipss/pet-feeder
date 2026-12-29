idf_component_register(SRCS "capture.cpp" INCLUDE_DIRS "." PRIV_REQUIRES esp_driver_gpio esp_driver_mcpwm esp_timer)
target_link_options(${COMPONENT_LIB} INTERFACE "-Wl,-u,act02_capture_begin" "-Wl,-u,act02_capture_end")
