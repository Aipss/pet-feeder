set(debug_sources)
if(CONFIG_PETFEEDER_USB_DEBUG)
    set(debug_sources "debug_transport.cpp")
endif()
idf_component_register(SRCS ${debug_sources} INCLUDE_DIRS "."
    REQUIRES vision_core PRIV_REQUIRES board esp_driver_usb_serial_jtag esp_timer heap mbedtls)
