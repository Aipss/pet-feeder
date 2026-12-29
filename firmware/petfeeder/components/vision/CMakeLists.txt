idf_component_register(SRCS "vision_task.cpp" INCLUDE_DIRS "."
    PRIV_REQUIRES board camera vision_core system_state cat_detect dog_detect esp_timer debug_transport)
