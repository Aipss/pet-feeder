idf_component_register(SRCS "camera.cpp" INCLUDE_DIRS "."
    REQUIRES esp32-camera esp-dl PRIV_REQUIRES board heap)
