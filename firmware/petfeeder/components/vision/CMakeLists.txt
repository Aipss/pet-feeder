# IDF expands dependencies before sdkconfig is available. The linker removes
# the unused archive in profiles that do not call the observer.
idf_component_register(SRCS "vision_task.cpp" INCLUDE_DIRS "."
    PRIV_REQUIRES board camera vision_core system_state cat_detect dog_detect esp_timer debug_transport esp_hw_support behavior_core)
if(CONFIG_INT01B AND CONFIG_PETFEEDER_SENSE_IOT_FULL)
    set(vis04 "${PROJECT_DIR}/../../tools/vis03")
    target_sources(${COMPONENT_LIB} PRIVATE "${vis04}/device.cpp")
    target_include_directories(${COMPONENT_LIB} PUBLIC "${vis04}")
    target_compile_definitions(${COMPONENT_LIB} PUBLIC VIS04_STANDALONE=1)
endif()
