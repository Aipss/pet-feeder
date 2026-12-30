set(sources)
if(CONFIG_PETFEEDER_ONENET)
    list(APPEND sources "protocol.cpp" "controller.cpp" "cloud_task.cpp")
endif()
idf_component_register(SRCS ${sources} INCLUDE_DIRS "." PRIV_REQUIRES
    system_state feeding mqtt esp-tls json mbedtls esp_event esp_timer heap nvs_flash)

if(CONFIG_PETFEEDER_ONENET)
    # OneNET's MQTT 3.1.1 CA from the repository root.
    target_add_binary_data(${COMPONENT_LIB} "${CMAKE_CURRENT_LIST_DIR}/../../../../certificate.pem"
        TEXT RENAME_TO onenet_mqtts_ca)
endif()
